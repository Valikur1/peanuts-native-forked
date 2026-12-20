#!/usr/bin/env python3
"""Add game profiles to a built APK without recompiling it.

Three entries are rewritten; nothing else in the archive is touched, and no native code is
rebuilt (a game profile is data, not code):

  1. assets/kits/index.tsv        APPEND the profile's NX_PROFILES row. This is the game table the
                                  launcher reads: one tab-separated row per game, the same rows
                                  build.gradle compiles into BuildConfig.NX_PROFILES (verified
                                  identical for all 198 shipped games before this tool is used).
                                  Editing this plain asset is what avoids touching classes.dex,
                                  where the same rows live as 198 separate string literals.
  2. assets/pack/tools.zip        each profile's dm/games/<title ID>/ files, added.
  3. assets/pack/version.txt      restamped: the launcher's cache key for the pack.

Usage: apk_profile_repack.py <in.apk> <out.apk> <rows.tsv>
  rows.tsv: one NX_PROFILES row per line (scripts/nx_profile_row.py), one per game to add.
"""
import hashlib
import io
import os
import sys
import zipfile


def read_rows(path):
    return [l.rstrip('\n') for l in open(path, encoding='utf-8') if l.strip()]


def add_index(index: str, rows):
    lines = index.split('\n')
    have = {l.split('\t')[0] for l in lines if l and not l.startswith('#')}
    added = []
    for r in rows:
        tid = r.split('\t')[0]
        if tid in have:
            print(f'  ! {tid} is already in kits/index.tsv: left as it is', file=sys.stderr)
            continue
        added.append(r)
    tail = ''
    if lines and lines[-1] == '':
        tail = '\n'
        lines = lines[:-1]
    return '\n'.join(lines + added) + tail, added


def build_tools(src, ids):
    t = zipfile.ZipFile(io.BytesIO(src.read('assets/pack/tools.zip')))
    out = io.BytesIO()
    seen = set()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for info in t.infolist():
            z.writestr(info, t.read(info.filename))
            seen.add(info.filename)
        added = 0
        for gid in ids:
            d = os.path.join('dm/games', gid)
            for root, _dirs, files in os.walk(d):
                for f in sorted(files):
                    rel = os.path.relpath(os.path.join(root, f), d).replace(os.sep, '/')
                    arc = f'dm/games/{gid}/{rel}'
                    if arc in seen:
                        print(f'  ! {arc} already in tools.zip: original kept', file=sys.stderr)
                        continue
                    z.write(os.path.join(root, f), arc)
                    seen.add(arc)
                    added += 1
    return out.getvalue(), added


def restamp(python_zip: bytes, tools: bytes):
    """assets/pack/version.txt, computed as android/app/build.gradle's nxPackAssets does it.

    The launcher unpacks the packer under this stamp and reuses an existing folder, so the value
    must be the one the phone will compute -- not merely a key that changes. nxPackAssets hashes
    the NAME and then the bytes of python.zip and of tools.zip, in that order:

        md.update(n.bytes); md.update(f.bytes)     for n in ['python.zip', 'tools.zip']

    PEANUTS: this used to hash index.tsv and tools.zip, which is a different formula: a repacked
    APK then carried a stamp that could never match the files beside it, and the phone kept the
    unpack of an older archive (BUILD-21.md, defect 2).
    """
    h = hashlib.sha256()
    for n, data in (('python.zip', python_zip), ('tools.zip', tools)):
        h.update(n.encode())
        h.update(data)
    return h.hexdigest()[:16]


def main():
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    src, dst, rowsfile = sys.argv[1], sys.argv[2], sys.argv[3]
    rows = read_rows(rowsfile)
    ids = [r.split('\t')[0] for r in rows]
    print(f'adding {len(rows)} profile(s): {", ".join(ids)}')

    zin = zipfile.ZipFile(src)
    index_old = zin.read('assets/kits/index.tsv').decode('utf-8')
    index_new, added = add_index(index_old, rows)
    print(f'  kits/index.tsv: +{len(added)} row(s), {len(index_old):,} -> {len(index_new):,} bytes')

    tools, nfiles = build_tools(zin, [r.split('\t')[0] for r in added])
    print(f'  tools.zip: +{nfiles} file(s), {len(tools):,} bytes '
          f'(was {zin.getinfo("assets/pack/tools.zip").file_size:,})')

    ver_old = zin.read('assets/pack/version.txt').decode('utf-8').strip()
    ver_new = restamp(zin.read('assets/pack/python.zip'), tools)
    print(f'  version.txt: {ver_old} -> {ver_new}')

    # Write to a scratch name, then align, because Python's zipfile does not 4-byte align stored
    # entries -- Android rejects an APK whose resources.arsc or .so data is not aligned
    # ("package invalid" at install). See scripts/apk_align.py.
    import subprocess
    tmp = dst + '.unaligned'
    with zipfile.ZipFile(tmp, 'w') as zout:
        for info in zin.infolist():
            if info.filename == 'assets/kits/index.tsv':
                zout.writestr(info, index_new.encode('utf-8'))
            elif info.filename == 'assets/pack/tools.zip':
                zout.writestr(info, tools)
            elif info.filename == 'assets/pack/version.txt':
                zout.writestr(info, (ver_new + '\n').encode('utf-8'))
            else:
                zout.writestr(info, zin.read(info.filename))
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     'apk_align.py'), tmp, dst], check=True)
    os.remove(tmp)
    print(f'  wrote {dst}')


if __name__ == '__main__':
    main()
