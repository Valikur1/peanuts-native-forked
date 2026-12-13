#!/usr/bin/env python3
"""Refuse to sign a fork APK with a key that is not the fork's.

WHY THIS EXISTS
---------------
fix_dex_and_sign.py falls back to *generating* a key when the one it was given is missing
(load_or_create_key). In CI that fallback is dangerous: a run whose secret failed to arrive
would still produce a signed APK, and Android would refuse it with the same "package conflicts
with an existing package" the whole signing step exists to prevent. A wrong-key APK is worse
than no APK, because it looks like a finished build.

So the private key the workflow holds is compared with the certificate checked in at
peanuts/fork-signing/peanuts-forked.crt before anything is signed. The certificate is not a
secret -- it ships inside every APK it signs -- and it names the key the installed fork builds
already use, so this also catches a secret pasted from the wrong file.

Usage: check_fork_key.py <private key PEM> <certificate PEM>
Exit 0 when they are a pair, 1 with the reason when they are not.
"""
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization

FINGERPRINT = 'E55CE541325CB620946543426E452A30222C94BAADBC344F6EDE58C9DB4B0CFC'
# google_drive/key/README.txt: the fork keystore's password. Not a secret in any meaningful
# sense -- it protects a key that repository secrets already hold -- and it lets the p12 work.
P12_PASSWORD = b'peanutsforked'


def public_der(key):
    return key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def load_key(raw, path):
    """The private key, from a PEM key (BEGIN PRIVATE KEY) or a base64 PKCS#12.

    Both forms were handed out for this key -- google_drive/key/README.txt says "use
    peanuts-forked.p12", while fix_dex_and_sign.py reads a PEM pair -- so a secret holding
    either must work.

    The PEM body is rebuilt rather than trusted. A key pasted out of a chat window, a terminal or
    a README carries whatever surrounded it: a fence, a caption, a stray full stop, CRLF endings,
    line numbers. The first real attempt failed with "Invalid symbol 46, offset 84" -- a '.'
    inside the base64 -- and the only useful answer is to take the characters that belong to the
    key and ignore the rest. base64 has a 64-symbol alphabet, so dropping everything else cannot
    corrupt a body that is otherwise intact, and the public key is compared with the certificate
    afterwards, so a body that was damaged rather than decorated is still refused.
    """
    import base64
    import binascii
    from cryptography.hazmat.primitives.serialization import pkcs12

    text = raw.decode('utf-8', 'replace')
    if '-----BEGIN' in text:
        begin = text.index('-----BEGIN')
        header_end = text.index('-----', begin + 11) + 5
        kind = text[begin + 11:header_end - 5].strip()
        body_end = text.find('-----END', header_end)
        body = text[header_end:body_end if body_end != -1 else len(text)]
        keep = set('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=')
        clean = ''.join(ch for ch in body if ch in keep)
        dropped = sorted({ch for ch in body if ch not in keep and not ch.isspace()})
        if dropped:
            print('  dropped from the PEM body: %r' % ''.join(dropped)[:60])
        # Padding is put back before decoding, and each attempt is caught: b64decode RAISES on an
        # unpadded body rather than returning a short read, so a tuple of candidates loses the
        # good one the moment the first raises (CI: "binascii.Error: Incorrect padding"). A body
        # copied out of a window often arrives without its trailing '='.
        candidates = [clean] + ([clean + '=' * (-len(clean) % 4)] if len(clean) % 4 else [])
        blob = None
        for candidate in candidates:
            try:
                blob = base64.b64decode(candidate)
                break
            except Exception:
                continue
        if blob is not None:
            for attempt in ('pkcs8', 'traditional'):
                try:
                    if attempt == 'pkcs8':
                        return serialization.load_der_private_key(blob, None)
                    return serialization.load_pem_private_key(
                        b'-----BEGIN ' + kind.encode() + b'-----\n'
                        + base64.encodebytes(blob) + b'-----END ' + kind.encode() + b'-----\n', None)
                except Exception:
                    continue
        raise SystemExit('%s: a PEM %s whose body is not a loadable key even after removing '
                         'everything that is not base64 (%d base64 characters kept)'
                         % (path, kind, len(clean)))
    # not PEM: try base64 PKCS#12, which is what a .p12 file base64'd looks like
    try:
        blob = base64.b64decode(text.strip(), validate=True)
    except (binascii.Error, ValueError):
        head = text.strip()[:40]
        raise SystemExit('%s: neither a PEM key nor base64 PKCS#12 (starts %r)' % (path, head))
    for password in (P12_PASSWORD, None):
        try:
            key, _cert, _extra = pkcs12.load_key_and_certificates(blob, password)
        except Exception:
            continue
        if key is not None:
            return key
    raise SystemExit('%s: base64 PKCS#12 that does not load with the fork keystore password' % path)


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    key_path, cert_path = argv[1], argv[2]
    raw = open(key_path, 'rb').read()
    key = load_key(raw, key_path)
    cert = x509.load_pem_x509_certificate(open(cert_path, 'rb').read())
    fp = cert.fingerprint(hashes.SHA256()).hex().upper()
    print(f'  fork key : {fp}')
    if fp != FINGERPRINT:
        raise SystemExit(f'{cert_path} is not the fork certificate ({fp}, expected {FINGERPRINT})')
    if public_der(key) != public_der(cert):
        raise SystemExit(f'{key_path} is not the private key of {fp}: refusing to sign')
    print('  secret   : matches the certificate')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
