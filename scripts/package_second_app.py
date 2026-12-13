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
# PEANUTS: a -PnxForked build already carries "Peanuts Forked" as its own label, so this patch has
# nothing to do there and must not invent a suffix: it looks for the old name and leaves it alone
# when it is absent. A "-PnxForked=false" CI build ("Peanuts Native dev") still needs the patch, and
# its ' dev' is dropped: the fork is called "Peanuts Forked", the version in App Info says which build.
LABEL_OLD_DEV = 'Peanuts Native dev'
assert len(NEW) == len(OLD)
assert len(LABEL_NEW) == len(LABEL_OLD)


def retarget_blob(d, label, required=True):
    """Replace every OLD with NEW. Both are the same length, so nothing moves and no padding is
    touched -- the string pool offsets, chunk sizes and every downstream offset stay valid.
    AndroidManifest.xml keeps its pool UTF-16, the dex files and resources.arsc UTF-8: do both.

    required=False: the caller tolerates the string being absent (a multidex build puts it in
    whichever dex the class landed in, not necessarily classes.dex)."""
    n = 0
    for enc in ('utf-8', 'utf-16-le'):
        a, b = OLD.decode().encode(enc), NEW.decode().encode(enc)
        n += d.count(a)
        d = d.replace(a, b)
    if not n and required:
        raise SystemExit(f'{label}: {OLD.decode()} not found in either encoding')
    return d, n


def patch_arsc_label(d):
    """The app_name string of the value pool: 'Peanuts Native' -> 'Peanuts Forked'.

    A CI build without -PnxForked is called 'Peanuts Native dev' (the debug key is not the release
    key). Its ' dev' is dropped: the fork is 'Peanuts Forked' and App Info's version says which
    build it is. A -PnxForked build already says 'Peanuts Forked' and has nothing to patch here.
    Either way the lengths differ, so this cannot be the byte patch the rest of the file is: the
    string is rewritten in place when it fits and the entry is left alone when it already says the
    name. Keeping every length identical is what lets this stay a patch instead of a rebuild."""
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
        cur = d[q:q + nb].decode('utf-8', 'replace')
        if cur.startswith(LABEL_NEW):
            return bytes(d), i          # -PnxForked: already the fork's name, nothing to do
        if cur in (LABEL_OLD, LABEL_OLD_DEV):
            new = LABEL_NEW             # 'Peanuts Forked', never '... dev'
            enc = new.encode('utf-8')
            if len(enc) != nb:
                # 'Peanuts Native dev' is 18 bytes and 'Peanuts Forked' is 14. Shortening the pool
                # entry in place would move every offset after it, which is exactly the rebuild this
                # file exists to avoid. A build that is meant to be a fork is made with -PnxForked,
                # which sets the label as a real resource; this path is for one that was not, so it
                # says so instead of writing a name with trailing spaces into the launcher.
                raise SystemExit(
                    f"app_name is {cur!r} ({nb} bytes) and {LABEL_NEW!r} is 14: this APK's label cannot be "
                    f"patched to the fork's name without a resource rebuild. Build it with -PnxForked=true, "
                    f"which sets 'Peanuts Forked' as a real resource.")
            assert len(enc) == nb, (cur, len(enc), nb)
            d[q:q + nb] = enc
            return bytes(d), i
    return bytes(d), -1                 # no label to patch (a -PnxForked build): not an error


def is_dex(name):
    """classes.dex, classes2.dex ... classes13.dex: a multidex build spreads its classes over
    several, and BuildConfig.APPLICATION_ID may be in any of them."""
    if name == 'classes.dex':
        return True
    if not (name.startswith('classes') and name.endswith('.dex')):
        return False
    return name[len('classes'):-len('.dex')].isdigit()


def main(src, dst):
    zin = zipfile.ZipFile(src)
    # Everything is read and patched BEFORE anything is written. AndroidManifest.xml is not the
    # first entry in an AGP archive (it sat 451st in a 762-entry build), so patching as the loop
    # went left a partial file behind when a patch failed: a 450-entry APK with no manifest at
    # all, which is not a valid APK and looked like a finished one. Nothing is written now until
    # every entry has been read and patched, so a failure leaves no file to mistake for a build.
    entries = []
    dex_total = 0
    for i in zin.infolist():
        data = zin.read(i.filename)
        if i.filename == 'AndroidManifest.xml':
            data, n = retarget_blob(data, 'AndroidManifest.xml')
            print(f'  AndroidManifest.xml: {n} occurrence(s) retargeted')
        elif is_dex(i.filename):
            data, n = retarget_blob(data, i.filename, required=False)
            if n:
                dex_total += n
                print(f'  {i.filename:19s}: {n} occurrence(s) retargeted')
        elif i.filename == 'resources.arsc':
            data, n = retarget_blob(data, 'resources.arsc')
            data, idx = patch_arsc_label(data)
            print(f'  resources.arsc     : {n} occurrence(s) retargeted, label string[{idx}] patched')
        entries.append((i, data))
    print(f'  dex total          : {dex_total} occurrence(s) across the dex files')
    if not dex_total:
        raise SystemExit(f'{OLD.decode()} was in no dex file: BuildConfig.APPLICATION_ID not retargeted')
    assert len(entries) == len(zin.infolist()), 'an entry was lost while reading'
    with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as out:
        for i, data in entries:
            zi = zipfile.ZipInfo(i.filename, date_time=i.date_time)
            zi.compress_type = i.compress_type
            zi.external_attr = i.external_attr
            zi.internal_attr = i.internal_attr
            zi.create_system = i.create_system
            out.writestr(zi, data)
    print(f'wrote {dst} ({len(entries)} entries)')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
