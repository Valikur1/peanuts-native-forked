#!/usr/bin/env python3
"""Make a co-installable build: repackage an APK under a different package id.

The Android launcher distinguishes apps by package id, so two builds can sit side by side only
if their ids differ. This retargets v1.2 (dev.nxnative.android.peanuts) at ...pforked so it
installs BESIDE the original app instead of replacing it.

Why in-place byte patches instead of apktool: an apktool rebuild recompiles resources and renames
~300 resource entries on this APK (see V1.2-BUILD.md), which is a large, unnecessary risk. Every
change here is byte-length preserving, so no offsets, chunk sizes or the AXML string pool move:

  AndroidManifest.xml  'dev.nxnative.android.peanuts' -> 'dev.nxnative.android.pforked'
                       This also fixes every derived authority/permission, which contain it.
  classes.dex          same string, 3x in the string pool (BuildConfig.APPLICATION_ID and the
                       LogProvider authority).
  resources.arsc       the RES_TABLE_PACKAGE name field, same string.
  resources.arsc       string[322] 'Peanuts Native' (14 chars) -> 'Peanuts Forked' (also 14)
                       so the two icons are told apart in the launcher.

Usage: package_second_app.py <in.apk> <out.apk>
Then align + sign (see the toolbox README): align_apk.py, then apksigner with the toolbox key.
"""
import struct, sys, zipfile

OLD = b'dev.nxnative.android.peanuts'
NEW = b'dev.nxnative.android.pforked'      # 'pforked': the -PnxApp suffix convention; 28 chars, same as OLD
LABEL_OLD = 'Peanuts Native'
LABEL_NEW = 'Peanuts Forked'
assert len(NEW) == len(OLD)
assert len(LABEL_NEW) == len(LABEL_OLD)


def retarget_blob(d, label):
    """Replace every OLD with NEW. Both are the same length, so nothing moves and no padding is
    touched -- the string pool offsets, chunk sizes and every downstream offset stay valid.
    AndroidManifest.xml keeps its pool UTF-16, classes.dex and resources.arsc UTF-8: do both."""
    n = 0
    for enc in ('utf-8', 'utf-16-le'):
        a, b = OLD.decode().encode(enc), NEW.decode().encode(enc)
        n += d.count(a)
        d = d.replace(a, b)
    if not n:
        raise SystemExit(f'{label}: {OLD.decode()} not found in either encoding')
    return d, n


def patch_arsc_label(d):
    """string[322] of the value pool: 'Peanuts Native' -> 'Peanuts Forked'."""
    p, hs = 0x0C, 28
    scount, _, _, sstart, _ = struct.unpack_from('<IIIII', d, p + 8)
    offs = struct.unpack_from(f'<{scount}I', d, p + hs)
    base = p + sstart
    d = bytearray(d)
    for i in range(scount):
        o = base + offs[i]
        n16 = d[o]
        q = o + 1 + (1 if n16 & 0x80 else 0)
        nb = d[q]
        q += 1
        if nb & 0x80:
            nb = ((nb & 0x7F) << 8) | d[q]
            q += 1
        if d[q:q + nb].decode('utf-8', 'replace') == LABEL_OLD:
            enc = LABEL_NEW.encode('utf-8')
            assert len(enc) == nb and n16 == len(LABEL_NEW), (len(enc), nb, n16)
            d[q:q + nb] = enc
            return bytes(d), i
    raise SystemExit('app_name string not found in resources.arsc')


def main(src, dst):
    zin = zipfile.ZipFile(src)
    out = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
    patched = {}
    for i in zin.infolist():
        data = zin.read(i.filename)
        if i.filename == 'AndroidManifest.xml':
            data, n = retarget_blob(data, 'AndroidManifest.xml')
            print(f'  AndroidManifest.xml: {n} occurrence(s) retargeted')
        elif i.filename == 'classes.dex':
            data, n = retarget_blob(data, 'classes.dex')
            print(f'  classes.dex        : {n} occurrence(s) retargeted')
        elif i.filename == 'resources.arsc':
            data, n = retarget_blob(data, 'resources.arsc')
            data, idx = patch_arsc_label(data)
            print(f'  resources.arsc     : {n} occurrence(s) retargeted, label string[{idx}] patched')
        zi = zipfile.ZipInfo(i.filename, date_time=i.date_time)
        zi.compress_type = i.compress_type
        zi.external_attr = i.external_attr
        zi.internal_attr = i.internal_attr
        zi.create_system = i.create_system
        out.writestr(zi, data)
        patched[i.filename] = data
    out.close()
    print(f'wrote {dst}')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
