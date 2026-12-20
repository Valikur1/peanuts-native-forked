#!/usr/bin/env python3
"""Rewrite an APK so every STORED entry's data starts on a 4-byte boundary.

Android's PackageManager rejects an APK whose uncompressed entries are not 4-byte aligned
(zipalign's job; `resources.arsc` and the .so files are the ones it matters for, but alignment
of every stored entry is what a normal AGP build has). Python's zipfile does not align, so an
archive rebuilt with it -- as scripts/apk_profile_repack.py does -- installs as
"package invalid".

This reads every entry, then writes a fresh archive inserting padding into each stored entry's
EXTRA field so its data begins on a multiple of `align`, keeping each local record contiguous.
Compressed entries are written unchanged (their data offset does not matter).

Usage: apk_align.py <in.apk> <out.apk> [align]   (align defaults to 4; use 4096 for .so pages)
"""
import struct
import sys
import zipfile

ALIGN = 4


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    src, dst = sys.argv[1], sys.argv[2]
    align = int(sys.argv[3]) if len(sys.argv) > 3 else ALIGN

    zin = zipfile.ZipFile(src)
    with zipfile.ZipFile(dst, 'w') as zout:
        zout.comment = zin.comment
        moved = 0
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.compress_type != zipfile.ZIP_STORED:
                zout.writestr(info, data)
                continue
            # what the local header will occupy before the data
            name_len = len(info.filename.encode('utf-8'))
            extra = info.extra or b''
            # .so files are paged (4096) as AGP leaves them; everything else 4 bytes
            step = 4096 if info.filename.endswith('.so') else align
            base = zout.fp.tell() + 30 + name_len + len(extra)
            pad = (-base) % step
            if pad:
                # a well-formed extra field: header id 0xd935, size, then pad-4 filler bytes
                if pad < 4:
                    pad += step           # too small to hold a 4-byte extra header
                field = b'\x35\xd9' + struct.pack('<H', pad - 4) + b'\x00' * (pad - 4)
                info.extra = extra + field
                moved += 1
            zout.writestr(info, data)
    print(f'  aligned {moved} stored entr{"y" if moved == 1 else "ies"} to {align} bytes')


if __name__ == '__main__':
    main()
