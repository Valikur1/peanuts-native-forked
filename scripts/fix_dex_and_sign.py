#!/usr/bin/env python3
"""Repair a byte-patched APK, strip stale JAR signatures, sign with APK Signature Scheme v2,
and verify the result.

WHY THIS EXISTS
---------------
`package_second_app.py` rewrites bytes inside classes.dex (the embedded package id). Those
bytes are covered by two fields in the 20-byte DEX header:

    offset  8..12   adler32 checksum  of bytes[12:]
    offset 12..32   SHA-1 signature   of bytes[32:]

A DEX whose header does not match its body is rejected at class-load, so the app dies before
the first Activity is drawn -- a force-close with no window. The zip entry's CRC-32 is stale
for the same reason. This script recomputes all three.

ORDER MATTERS: the adler32 covers bytes[12:], which *includes* the signature field, so the
SHA-1 must be written before the checksum is computed.

STRIP
-----
The source APK carries a v1 (JAR) signature in META-INF/MANIFEST.MF, *.SF and *.RSA. Those
digests were computed before we edited classes.dex, so MANIFEST.MF now lists a digest that
does not match its entry. Android 12+ reads only the v2 block and ignores them, so they are
inert -- but they make the archive internally inconsistent and can trip third-party tooling.
They are removed here.

The strip is only attempted when those entries form a contiguous run at the very end of the
archive (true for AGP-built APKs and for this one: entries 745-747 sit after resources.arsc
and immediately before the signature block). Removing a tail run cannot move any other
entry's offset, so alignment and every local header stay valid. If they are NOT a tail run the
script refuses rather than silently rewriting offsets -- re-zipping 17 native libraries back
to 4096-byte alignment without zipalign is not something to attempt implicitly.

SIGNING
-------
APK Signature Scheme v2 only. v2 is mandatory: minSdk here is 31 (Android 12), and Android 11+
refuses an APK carrying only a v1 signature. v1 is deliberately not added -- on Android 12+ the
v2 block is authoritative and PackageManager compares certificates from it, so a v2-signed
build updates normally as long as the same key signs both. v1 would only matter below Android
7.0, which cannot run this app anyway.

Implemented in pure Python + `cryptography` because the sandbox could not reach apksigner
(GitHub release assets are blocked; only PyPI resolves). The v2 algorithm was validated by
reproducing apksigner's own content digest byte for byte on an unmodified APK (4865e4d1...).

USAGE
-----
    PYTHONPATH=<cryptography> python3 fix_dex_and_sign.py <in.apk> <out.apk> [keydir]
    PYTHONPATH=<cryptography> python3 fix_dex_and_sign.py --verify <apk>

`--verify` runs the full gate on any APK and exits non-zero on failure.
"""
import datetime
import hashlib
import os
import struct
import sys
import zlib

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

EOCD_SIG = b'PK\x05\x06'
CD_SIG = b'PK\x01\x02'
SIG_BLOCK_MAGIC = b'APK Sig Block 42'
V2_BLOCK_ID = 0x7109871a
ALG_RSA_SHA256 = 0x0103
CHUNK = 1048576

# META-INF members that belong to a v1 (JAR) signature
JAR_SIG_NAMES = ('META-INF/MANIFEST.MF',)
JAR_SIG_SUFFIXES = ('.SF', '.RSA', '.DSA', '.EC')


def lp(b):
    """u32 length prefix, as every field inside the v2 block uses."""
    return struct.pack('<I', len(b)) + b


def read_lp(buf, off):
    n = struct.unpack_from('<I', buf, off)[0]
    return buf[off + 4:off + 4 + n], off + 4 + n


class Apk:
    """The three regions of a signed APK: entries, signature block, central directory."""

    def __init__(self, path):
        self.path = path
        self.data = bytearray(open(path, 'rb').read())
        d = self.data

        self.eocd = d.rfind(EOCD_SIG)
        if self.eocd < 0:
            raise SystemExit(f'{path}: no end-of-central-directory record')
        (self.eocd_entries_disk, self.eocd_entries_total,
         self.cd_size, self.cd_off) = struct.unpack_from('<HHII', d, self.eocd + 8)

        m = d.rfind(SIG_BLOCK_MAGIC)
        if m < 0:
            self.blk_start = self.blk_end = None
        else:
            self.blk_end = m + 16
            size = struct.unpack_from('<Q', d, self.blk_end - 24)[0]
            self.blk_start = self.blk_end - size - 8

        if self.cd_off + self.cd_size != self.eocd:
            raise SystemExit(f'{path}: central directory does not end at the EOCD')
        # the v2 block sits immediately BEFORE the central directory: entries, block, CD
        if self.blk_start is not None and self.blk_end != self.cd_off:
            raise SystemExit(
                f'{path}: signature block ends at {self.blk_end:#x} but the central '
                f'directory starts at {self.cd_off:#x}  (not adjacent)')

        self.entries = self.read_cd()

    def read_cd(self):
        cd = self.data[self.cd_off:self.cd_off + self.cd_size]
        out, p = [], 0
        while p < len(cd):
            if cd[p:p + 4] != CD_SIG:
                raise SystemExit(f'bad central-directory record at {p}')
            # sig, verMade, verNeed, flags, method, time, date, crc, csize, usize,
            # fnl, efl, fcl, disk, iattr, eattr, localHeaderOffset  (17 fields, 46 bytes)
            (_, _, _, flags, comp, _, _, crc, csize, usize, fnl, efl, fcl,
             _, _, _, lho) = struct.unpack_from('<IHHHHHHIIIHHHHHII', cd, p)
            name = cd[p + 46:p + 46 + fnl].decode('utf-8', 'replace')
            out.append(dict(name=name, flags=flags, comp=comp, crc=crc, csize=csize,
                            usize=usize, local=lho, rec=cd[p:p + 46 + fnl + efl + fcl]))
            p += 46 + fnl + efl + fcl
        return out

    def entry_end(self, e):
        """Byte offset just past this entry's data, using the *local* header's extra length."""
        d = self.data
        fnl, efl = struct.unpack_from('<HH', d, e['local'] + 26)
        return e['local'] + 30 + fnl + efl + e['csize']

    def data_off(self, e):
        fnl, efl = struct.unpack_from('<HH', self.data, e['local'] + 26)
        return e['local'] + 30 + fnl + efl


# ---------------------------------------------------------------------------
# strip
# ---------------------------------------------------------------------------

def strip_jar_signature(apk):
    """Remove the v1 signature members, which are stale after the DEX edit.

    Only permitted when they form a contiguous run at the end of the archive, so that
    removing them is a tail truncation and no other entry's offset moves.
    """
    names = [e['name'] for e in apk.entries]

    def is_sig(n):
        return n in JAR_SIG_NAMES or (n.startswith('META-INF/') and n.endswith(JAR_SIG_SUFFIXES)
                                      and '/' not in n[len('META-INF/'):])

    to_drop = [e for e in apk.entries if is_sig(e['name'])]
    if not to_drop:
        print('  strip: no JAR signature members present')
        # PEANUTS: an APK with no v2 block yet (an unsigned repack) has blk_start None, so the
        # entries end where the central directory starts. blk_start was passed here and became
        # new_end, which then failed with None + int further down.
        end = apk.blk_start if apk.blk_start is not None else apk.cd_off
        return apk.entries, end, end

    # they must be the LAST entries, in archive order
    dropped_names = {e['name'] for e in to_drop}
    tail = names[len(names) - len(to_drop):]
    if set(tail) != dropped_names:
        raise SystemExit(
            'refusing to strip: JAR signature members are not the last entries '
            f'(last {len(to_drop)} are {tail}); removing them would move offsets')

    keep = apk.entries[:len(apk.entries) - len(to_drop)]
    new_end = max(apk.entry_end(e) for e in keep)
    for e in to_drop:
        if e['local'] < new_end:
            raise SystemExit(f'refusing to strip: {e["name"]} starts before {new_end:#x}')

    print('  strip: removing %d JAR signature member(s): %s'
          % (len(to_drop), ', '.join(sorted(dropped_names))))
    print('  strip: entries now end at %#x (was %#x), %d bytes freed'
          % (new_end, apk.blk_start, apk.blk_start - new_end))
    return keep, new_end, apk.blk_start


# ---------------------------------------------------------------------------
# DEX header
# ---------------------------------------------------------------------------

def fix_dex_header(apk, out, entries):
    """Recompute adler32 + SHA-1 for every stored .dex, and refresh its zip CRC-32.

    Returns the number of DEX files repaired.
    """
    n = 0
    for e in entries:
        if not e['name'].endswith('.dex'):
            continue
        if e['comp'] != 0:
            raise SystemExit(f'{e["name"]}: is compressed; cannot patch in place')
        off = apk.data_off(e)
        end = off + e['csize']
        blob = bytes(out[off:end])
        if not blob.startswith(b'dex\n'):
            raise SystemExit(f'{e["name"]}: not a DEX file')
        declared = struct.unpack_from('<I', blob, 32)[0]
        if declared != len(blob):
            raise SystemExit(f'{e["name"]}: header size {declared} != actual {len(blob)}')

        # SHA-1 first: the adler32 covers the signature field
        out[off + 12:off + 32] = hashlib.sha1(blob[32:]).digest()
        chk = zlib.adler32(bytes(out[off + 12:end])) & 0xffffffff
        struct.pack_into('<I', out, off + 8, chk)

        blob = bytes(out[off:end])
        assert zlib.adler32(blob[12:]) & 0xffffffff == chk
        assert hashlib.sha1(blob[32:]).digest() == blob[12:32]

        crc = zlib.crc32(blob) & 0xffffffff
        if crc != e['crc']:
            print('  dex: %s  checksum %#010x  crc %#08x -> %#08x' % (e['name'], chk, e['crc'], crc))
            e['crc'] = crc
            e['_crc_patched'] = True
        n += 1
    if n == 0:
        raise SystemExit('no .dex entry found')
    print('  dex: %d file(s) repaired' % n)
    return n


def write_cd(entries):
    """Re-serialise central-directory records, applying any refreshed CRC-32."""
    out = bytearray()
    for e in entries:
        rec = bytearray(e['rec'])
        struct.pack_into('<I', rec, 16, e['crc'])
        out += rec
    return bytes(out)


def write_local_crc(apk, out, entries):
    """Mirror the refreshed CRC-32 into each entry's local header."""
    for e in entries:
        if e.get('_crc_patched'):
            struct.pack_into('<I', out, e['local'] + 14, e['crc'])


# ---------------------------------------------------------------------------
# v2 signing
# ---------------------------------------------------------------------------

def content_digest(*sections):
    """SHA-256 over the 1 MiB chunks of the three APK sections, per the v2 spec."""
    digs = []
    for sec in sections:
        for o in range(0, len(sec), CHUNK):
            c = sec[o:o + CHUNK]
            h = hashlib.sha256()
            h.update(b'\xa5')
            h.update(struct.pack('<I', len(c)))
            h.update(c)
            digs.append(h.digest())
    top = hashlib.sha256()
    top.update(b'\x5a')
    top.update(struct.pack('<I', len(digs)))
    for x in digs:
        top.update(x)
    return top.digest()


def load_or_create_key(keydir):
    os.makedirs(keydir, exist_ok=True)
    kp = os.path.join(keydir, 'peanuts-forked.key')
    cp = os.path.join(keydir, 'peanuts-forked.crt')
    if os.path.exists(kp) and os.path.exists(cp):
        key = serialization.load_pem_private_key(open(kp, 'rb').read(), None)
        cert = x509.load_pem_x509_certificate(open(cp, 'rb').read())
        print('  key: reusing %s' % kp)
    else:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subj = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, 'Peanuts Forked'),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, 'Peanuts Native Forked'),
        ])
        nb = datetime.datetime(2025, 1, 1)
        cert = (x509.CertificateBuilder()
                .subject_name(subj).issuer_name(subj)
                .public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(nb)
                .not_valid_after(nb + datetime.timedelta(days=365 * 30))
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                .sign(key, hashes.SHA256()))
        open(kp, 'wb').write(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        open(cp, 'wb').write(cert.public_bytes(serialization.Encoding.PEM))
        # No .p12 is written: nothing in this script reads one back, and writing it
        # meant hardcoding a password into a file that goes into the repository.  If a
        # .p12 is ever needed for another tool, derive its password from the environment
        # rather than embedding it here.
        print('  key: generated new RSA-2048 in %s' % keydir)

    pub = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return key, cert, pub, cert.public_bytes(serialization.Encoding.DER)


def build_v2(key, pub_der, cert_der, sec1, cd_bytes, eocd_bytes):
    dg = content_digest(sec1, cd_bytes, eocd_bytes)
    # Spec layout: digests = sequence of length-prefixed digest entries, and that
    # sequence is itself a length-prefixed field.  So the encoding is
    #   lp( lp( algo || lp(digest) ) )
    # The inner lp is the *entry* length; omitting it makes the entry length read
    # back as the algorithm id (0x103 = 259 > field length 40), which Android
    # rejects at install time as "package appears to be invalid".
    digests = lp(struct.pack('<I', ALG_RSA_SHA256) + lp(dg))
    signed_data = lp(digests) + lp(lp(cert_der)) + lp(b'')
    sig = key.sign(signed_data, padding.PKCS1v15(), hashes.SHA256())
    # Same nesting as the digests field: signatures is a length-prefixed
    # sequence of length-prefixed entries, each being algo || lp(signature).
    signatures = lp(struct.pack('<I', ALG_RSA_SHA256) + lp(sig))
    signer = lp(signed_data) + lp(signatures) + lp(pub_der)
    return lp(lp(signer)), dg


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------

def build(src, dst, keydir):
    apk = Apk(src)
    print('source: %s (%d bytes, %d entries)' % (src, len(apk.data), len(apk.entries)))

    entries, new_end, _ = strip_jar_signature(apk)

    # entries region, truncated when a tail strip happened
    out = bytearray(apk.data[:new_end])
    fix_dex_header(apk, out, entries)
    write_local_crc(apk, out, entries)

    cd_bytes = write_cd(entries)
    sec1 = bytes(out)
    key, cert, pub_der, cert_der = load_or_create_key(keydir)

    # EOCD with the new entry count; its CD-offset field depends on the block size, so
    # iterate: block size -> cd offset -> signature -> block size.
    eocd = bytearray(apk.data[apk.eocd:])
    # entry counts AND cd_size must follow the strip; cd_offset is set per iteration below
    struct.pack_into('<HH', eocd, 8, len(entries), len(entries))
    struct.pack_into('<I', eocd, 12, len(cd_bytes))

    blocksize, v2, dg = 0, None, None
    for _ in range(8):
        # The digest is computed over the EOCD with its CD-offset field replaced by
        # the offset of the *APK Signing Block* -- i.e. new_end, NOT new_end+blocksize.
        # Using the CD start here shifts the EOCD offset field by the block size and
        # produces a digest Android cannot reproduce, even though the written EOCD is
        # correct.  In the final file that field does hold the block offset, because
        # ZipData/SignerInfo derive it from where the block actually starts.
        eocd_now = bytearray(eocd)
        struct.pack_into('<I', eocd_now, 16, new_end)
        v2, dg = build_v2(key, pub_der, cert_der, sec1, cd_bytes, bytes(eocd_now))
        pair = struct.pack('<I', V2_BLOCK_ID) + v2
        body = struct.pack('<Q', len(pair)) + pair
        total = 8 + len(body) + 8 + 16
        if total == blocksize:
            break
        blocksize = total

    inner = blocksize - 8
    sigblock = (struct.pack('<Q', inner) + body + struct.pack('<Q', inner) + SIG_BLOCK_MAGIC)
    assert len(sigblock) == blocksize

    eocd_final = bytearray(eocd)
    struct.pack_into('<I', eocd_final, 16, new_end + blocksize)

    out = sec1 + sigblock + cd_bytes + bytes(eocd_final)
    open(dst, 'wb').write(out)
    print('  sign: v2 block %d bytes, digest %s' % (blocksize, dg.hex()[:32] + '...'))
    print('wrote %s (%d bytes, %d entries)' % (dst, len(out), len(entries)))
    return dst


# ---------------------------------------------------------------------------
# verification gate
# ---------------------------------------------------------------------------

def verify(path):
    """Every check that would have caught the crash. Raises SystemExit on any failure."""
    fails, warns = [], []
    apk = Apk(path)
    d = apk.data

    def check(cond, msg, warn=False):
        if not cond:
            (warns if warn else fails).append(msg)
        return cond

    # --- structure ---
    check(apk.blk_start is not None, 'no APK signature block')
    check(apk.cd_off + apk.cd_size == apk.eocd, 'central directory does not end at EOCD')
    check(apk.eocd_entries_total == len(apk.entries),
          f'EOCD claims {apk.eocd_entries_total} entries, CD has {len(apk.entries)}')

    # --- entries reachable, CRCs good, offsets sane ---
    stored = 0
    for e in apk.entries:
        end = apk.entry_end(e)
        check(end <= (apk.blk_start or apk.cd_off),
              f'{e["name"]}: data extends past the entries region')
        if e['comp'] == 0:
            stored += 1
            blob = bytes(d[apk.data_off(e):apk.data_off(e) + e['csize']])
            check(zlib.crc32(blob) & 0xffffffff == e['crc'],
                  f'{e["name"]}: stored CRC-32 mismatch')

    # --- native libs aligned (required when extractNativeLibs=false) ---
    for e in apk.entries:
        if e['name'].endswith('.so') and e['comp'] == 0:
            check(apk.data_off(e) % 4096 == 0,
                  f'{e["name"]}: not 4096-aligned at {apk.data_off(e):#x}')

    # --- DEX header self-consistency (the crash we shipped) ---
    ndex = 0
    for e in apk.entries:
        if not e['name'].endswith('.dex'):
            continue
        ndex += 1
        blob = bytes(d[apk.data_off(e):apk.data_off(e) + e['csize']])
        stored_chk = struct.unpack_from('<I', blob, 8)[0]
        check(stored_chk == zlib.adler32(blob[12:]) & 0xffffffff,
              f'{e["name"]}: header checksum {stored_chk:#010x} != '
              f'{zlib.adler32(blob[12:]) & 0xffffffff:#010x}  <-- would crash at class-load')
        check(blob[12:32] == hashlib.sha1(blob[32:]).digest(),
              f'{e["name"]}: header SHA-1 signature mismatch  <-- would crash at class-load')
        check(struct.unpack_from('<I', blob, 32)[0] == len(blob),
              f'{e["name"]}: declared size mismatch')
        check(zlib.crc32(blob) & 0xffffffff == e['crc'], f'{e["name"]}: zip CRC-32 mismatch')
    check(ndex > 0, 'no .dex entry')

    # --- stale JAR signatures must be gone ---
    for e in apk.entries:
        n = e['name']
        check(not (n == 'META-INF/MANIFEST.MF' or
                   (n.startswith('META-INF/') and n.endswith(('.SF', '.RSA', '.DSA', '.EC')))),
              f'{n}: stale v1 signature member still present', warn=True)

    # --- v2 block: digest + RSA ---
    blk = bytes(d[apk.blk_start:apk.blk_end])
    p, pairs = 8, {}
    while p < len(blk) - 24:
        ln = struct.unpack_from('<Q', blk, p)[0]
        iid = struct.unpack_from('<I', blk, p + 8)[0]
        pairs[iid] = blk[p + 12:p + 8 + ln]
        p += 8 + ln
    if check(V2_BLOCK_ID in pairs, 'no v2 signature block'):
        v2 = pairs[V2_BLOCK_ID]
        signers, _ = read_lp(v2, 0)
        signer, _ = read_lp(signers, 0)
        signed_data, o = read_lp(signer, 0)
        sigs, o = read_lp(signer, o)
        pub, o = read_lp(signer, o)
        sigentry, _ = read_lp(sigs, 0)
        digests, o2 = read_lp(signed_data, 0)
        certs, o3 = read_lp(signed_data, o2)

        # digests is a sequence of length-prefixed entries: read the entry, then
        # algo || lp(digest) inside it.  (Reading algo at offset 0 of the whole
        # field silently accepted the previous malformed encoding.)
        entry, _ = read_lp(digests, 0)
        alg_d = struct.unpack_from('<I', entry, 0)[0]
        stored_dg, _ = read_lp(entry, 4)

        # Structural guard: every digest/signature entry must be a fully consumed
        # lp(algo || lp(value)).  A missing inner length prefix shifts the algorithm
        # id into the length slot and still "parses", so assert the exact layout.
        def well_formed(field, label):
            off = 0
            while off < len(field):
                ent, off = read_lp(field, off)
                let = struct.unpack_from('<I', ent, 0)[0]
                if not 0x0100 <= let <= 0x0500:
                    fails.append(f'{label}: entry algorithm id {let:#x} out of range '
                                 f'(missing inner length prefix?)')
                    return
                if len(ent) < 8:
                    fails.append(f'{label}: entry too short')
                    return
                val, end = read_lp(ent, 4)
                if end != len(ent):
                    fails.append(f'{label}: entry has {len(ent) - end} trailing bytes')
                    return
            if not field:
                fails.append(f'{label}: empty')
        well_formed(digests, 'digests')
        well_formed(sigs, 'signatures')
        # Per spec the digest is taken over an EOCD whose CD-offset field is replaced
        # by the APK Signing Block offset.  Digesting the raw EOCD instead compares
        # against a different value and rejects correctly signed APKs.
        eocd_for_digest = bytearray(d[apk.eocd:])
        struct.pack_into('<I', eocd_for_digest, 16, apk.blk_start)
        calc = content_digest(bytes(d[:apk.blk_start]),
                              bytes(d[apk.cd_off:apk.cd_off + apk.cd_size]),
                              bytes(eocd_for_digest))
        check(alg_d == ALG_RSA_SHA256, f'unexpected digest algorithm {alg_d:#06x}')
        check(stored_dg == calc,
              f'content digest mismatch: stored {stored_dg.hex()[:32]}... calc {calc.hex()[:32]}...')

        alg_s = struct.unpack_from('<I', sigentry, 0)[0]
        sigv, _ = read_lp(sigentry, 4)
        c0, _ = read_lp(certs, 0)
        try:
            cert = x509.load_der_x509_certificate(c0)
            cert.public_key().verify(sigv, signed_data, padding.PKCS1v15(), hashes.SHA256())
            ok = True
        except Exception as exc:                      # noqa: BLE001 - report, don't raise
            ok = False
            fails.append(f'RSA signature does not verify: {exc}')
        if ok:
            check(cert.public_key().public_bytes(
                      serialization.Encoding.DER,
                      serialization.PublicFormat.SubjectPublicKeyInfo) == pub,
                  'signer public key does not match the certificate')
            check(signed_data.count(b'') >= 0, '')   # no-op, keeps structure clear

    # --- report ---
    print('\n=== verification: %s ===' % path)
    print('  entries        : %d (%d stored)' % (len(apk.entries), stored))
    print('  size           : %d bytes' % len(d))
    if V2_BLOCK_ID in pairs:
        print('  v2 signature   : present')
    if fails:
        print('\n  FAILED (%d):' % len(fails))
        for f in fails:
            print('    x ' + f)
    if warns:
        print('\n  warnings (%d):' % len(warns))
        for w in warns:
            print('    ! ' + w)
    if fails:
        raise SystemExit(1)
    print('\n  PASS')


if __name__ == '__main__':
    args = [a for a in sys.argv[1:]]
    if not args:
        raise SystemExit(__doc__)
    if args[0] == '--verify':
        if len(args) != 2:
            raise SystemExit('usage: --verify <apk>')
        verify(args[1])
    else:
        src = args[0]
        dst = args[1] if len(args) > 1 else src.replace('.apk', '-fixed.apk')
        keydir = args[2] if len(args) > 2 else '/tmp/build/key'
        build(src, dst, keydir)
        verify(dst)
