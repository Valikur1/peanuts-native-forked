#!/usr/bin/env python3
"""Rebuild the fork's kit index + pack tables in one pass, then leave signing to the caller.

Three things have to be true at once for a game added only through assets/kits/index.tsv
to appear in the launcher:

  1. the index header must say `app <this APK's versionName>`  (Kits.overlay's guard)
  2. the row must have as many columns as the APK's own rows, with the code column empty
     (Kits.addProblem)
  3. the game's tables must be in assets/pack/tools.zip  (PackCheck.tools / GenericProfile)

This script applies all three and restamps assets/pack/version.txt, which is the
launcher's cache key over the index and tools.zip.  Output is unsigned and unaligned;
run scripts/apk_align.py then scripts/fix_dex_and_sign.py afterwards.

Usage
  rebuild_kits.py <in.apk> <out.apk> [--rows rows.tsv] [--tables-from other.apk] [--dry-run]

  --rows         57-column NX_PROFILES rows to add (scripts/nx_row47to57.py)
  --tables-from  an APK to copy dm/games/<id>/ tables from, for each id in --rows that
                 tools.zip does not already carry
"""
import hashlib
import io
import re
import struct
import sys
import zipfile

INDEX = 'assets/kits/index.tsv'
TOOLS = 'assets/pack/tools.zip'
VERSION = 'assets/pack/version.txt'
MANIFEST = 'AndroidManifest.xml'
CODE_COLUMN = 48
WIDTH = 57


def version_name(src, data):
    """versionName as BuildConfig.VERSION_NAME carries it (androguard, not hand-rolled)."""
    import logging
    logging.disable(logging.CRITICAL)
    from androguard.core.axml import AXMLPrinter
    xml = AXMLPrinter(data).get_xml().decode('utf-8', 'replace')
    m = re.search(r'android:versionName="([^"]*)"', xml)
    if not m:
        raise SystemExit(f'{src}: no versionName in AndroidManifest.xml')
    return m.group(1)


def read_rows(path):
    out = []
    for line in open(path, encoding='utf-8'):
        line = line.rstrip('\n')
        if not line.strip() or line.startswith('#'):
            continue
        c = line.split('\t')
        if not re.fullmatch(r'[0-9A-F]{16}', c[0]):
            raise SystemExit(f'{path}: {c[0]!r} is not a title ID')
        if len(c) != WIDTH:
            raise SystemExit(f'{path}: {c[0]} has {len(c)} columns, need {WIDTH}')
        if c[CODE_COLUMN].strip():
            raise SystemExit(f'{path}: {c[0]} sets code column {CODE_COLUMN}; '
                             f'Kits.addProblem refuses such a row in a build kit')
        out.append(line)
    return out


def merge_index(index, vn, rows):
    lines = index.split('\n')
    head = lines[0].split('\t')
    if '# build kit index' not in head or 'format 1' not in head:
        raise SystemExit(f'unexpected index header: {lines[0]!r}')
    head = [h for h in head if not h.startswith('app ')] + ['app ' + vn]
    lines[0] = '\t'.join(head)
    body = [l for l in lines[1:] if l.strip()]
    have = {l.split('\t')[0]: i for i, l in enumerate(body)}
    added, replaced = [], []
    for r in rows:
        tid = r.split('\t')[0]
        if tid in have:
            body[have[tid]] = r
            replaced.append(tid)
        else:
            have[tid] = len(body)
            body.append(r)
            added.append(tid)
    return '\n'.join([lines[0]] + body) + '\n', added, replaced


def merge_tools(src_zip, tools_bytes, ids):
    """Add dm/games/<id>/ from src_zip's tools.zip for each id, skipping what is present."""
    cur = zipfile.ZipFile(io.BytesIO(tools_bytes))
    have = set(cur.namelist())
    src = zipfile.ZipFile(io.BytesIO(src_zip.read(TOOLS))) if src_zip else None
    added = []
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zo:
        for info in cur.infolist():
            zo.writestr(info, cur.read(info.filename))
    if src is None:
        return tools_bytes, added
    with zipfile.ZipFile(out, 'a', zipfile.ZIP_DEFLATED) as zo:
        for tid in ids:
            for n in src.namelist():
                if n.startswith(f'dm/games/{tid}/') and n not in have and not n.endswith('/'):
                    zo.writestr(n, src.read(n))
                    added.append(n)
    return out.getvalue(), added


def restamp(index, tools):
    h = hashlib.sha256()
    h.update(index.encode())
    h.update(tools)
    return h.hexdigest()[:16]


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    src, dst = argv[1], argv[2]
    rows_file = tables_from = None
    dry = False
    rest = argv[3:]
    while rest:
        a = rest.pop(0)
        if a == '--rows':
            rows_file = rest.pop(0)
        elif a == '--tables-from':
            tables_from = rest.pop(0)
        elif a == '--dry-run':
            dry = True
        else:
            raise SystemExit('unknown option ' + a)

    zin = zipfile.ZipFile(src)
    vn = version_name(src, zin.read(MANIFEST))
    rows = read_rows(rows_file) if rows_file else []
    ids = [r.split('\t')[0] for r in rows]

    index_old = zin.read(INDEX).decode('utf-8')
    index_new, added, replaced = merge_index(index_old, vn, rows)
    tools_old = zin.read(TOOLS)
    donor = zipfile.ZipFile(tables_from) if tables_from else None
    tools_new, tables = merge_tools(donor, tools_old, ids)
    ver_old = zin.read(VERSION).decode().strip()
    ver_new = restamp(index_new, tools_new)

    n_old = len([l for l in index_old.splitlines() if l.strip() and not l.startswith('#')])
    n_new = len([l for l in index_new.splitlines() if l.strip() and not l.startswith('#')])
    print(f'source       : {src}')
    print(f'versionName  : {vn!r}')
    print(f'header       : {index_old.splitlines()[0]!r}')
    print(f'            -> {index_new.splitlines()[0]!r}')
    print(f'index rows   : {n_old} -> {n_new}')
    print(f'added        : {", ".join(added) if added else "-"}')
    print(f'replaced     : {", ".join(replaced) if replaced else "-"}')
    print(f'tools.zip    : {len(tools_old):,} -> {len(tools_new):,} bytes, +{len(tables)} file(s)')
    for t in tables:
        print(f'   + {t}')
    print(f'version.txt  : {ver_old} -> {ver_new}')
    if dry:
        print('\n--dry-run: nothing written')
        return

    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as zo:
        for info in zin.infolist():
            if info.filename == INDEX:
                data = index_new.encode()
            elif info.filename == TOOLS:
                data = tools_new
            elif info.filename == VERSION:
                data = (ver_new + '\n').encode()
            else:
                data = zin.read(info.filename)
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zo.writestr(zi, data)
    open(dst, 'wb').write(out.getvalue())
    print(f'\nwrote {dst} ({len(out.getvalue()):,} bytes)')


if __name__ == '__main__':
    main(sys.argv)
