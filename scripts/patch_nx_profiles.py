#!/usr/bin/env python3
"""Add games to BuildConfig.<clinit> in a decoded apktool tree.

The game list is compiled into classes.dex as an array of string literals:

    const/16 v0, 0xc6                      # 198 rows
    new-array v0, v0, [Ljava/lang/String;
    const/4  v1, 0x0
    const-string v2, "<row 0>"
    aput-object v2, v0, v1
    ... one triple per row ...
    const-string v1, "\\n"
    invoke-static {v1, v0}, Ljava/lang/String;->join(...)
    sput-object v0, ...->NX_PROFILES:Ljava/lang/String;

Appending rows is: bump the count, and insert three instructions before the join.
No string-pool surgery -- apktool's assembler rebuilds the dex, pool included.

Row indices are written 0x0..0x9 then 0xa..0xf.  A row count over 15 needs
const/16 v1; the writer uses `const` which the assembler sizes automatically,
so any count works.

Usage
  patch_nx_profiles.py <decoded-apktool-dir> <rows.tsv> [--dry-run]

<rows.tsv> is nx_profile_row.py output: one 57-column row per line, in the order
they should be appended.  Rows whose title ID is already in NX_PROFILES are
skipped, so re-running is safe.
"""
import re
import sys

BUILD_CONFIG = 'smali/dev/nxnative/android/BuildConfig.smali'
ARRAY_TYPE = '[Ljava/lang/String;'


def smali_escape(s):
    """Escape a value for a smali string literal."""
    out = []
    for ch in s:
        if ch == '\\':
            out.append('\\\\')
        elif ch == '"':
            out.append('\\"')
        elif ch == '\t':
            out.append('\\t')
        elif ch == '\n':
            out.append('\\n')
        elif ch == '\r':
            out.append('\\r')
        elif ord(ch) < 0x20:
            out.append('\\u%04x' % ord(ch))
        else:
            out.append(ch)
    return ''.join(out)


def find_clinit(src):
    i = src.find('.method static constructor <clinit>()V')
    if i < 0:
        raise SystemExit('BuildConfig.smali: no <clinit>')
    j = src.find('\n.end method', i)
    if j < 0:
        raise SystemExit('BuildConfig.smali: <clinit> has no .end method')
    return i, j


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    root, rows_path = argv[1], argv[2]
    dry = '--dry-run' in argv[3:]
    path = f'{root}/{BUILD_CONFIG}'

    src = open(path, encoding='utf-8').read()
    i, j = find_clinit(src)
    body = src[i:j]

    # the row count: const/16 v0, N immediately before new-array
    m = re.search(
        r'(?P<pre>const(?:/16|/4|/high16)?\s+v0,\s+)(?P<n>0x[0-9a-fA-F]+|\d+)'
        r'(?P<post>(?:(?!new-array).)*?new-array\s+v0,\s*v0,\s*'
        + re.escape(ARRAY_TYPE) + r')', body, re.S)
    if not m:
        raise SystemExit('BuildConfig.smali: could not find the NX_PROFILES row count')
    count = int(m.group('n'), 0)

    # existing title IDs
    have = set(re.findall(r'const-string\s+v2,\s+"([0-9A-F]{16})\\t', body))
    print(f'{path}')
    print(f'  row count in dex : {count} ({count:#x})')
    print(f'  title IDs present: {len(have)}')

    rows = []
    for line in open(rows_path, encoding='utf-8'):
        line = line.rstrip('\n')
        if not line or line.startswith('#'):
            continue
        c = line.split('\t')
        if len(c) != 57:
            raise SystemExit(f'{c[0] if c else "?"}: {len(c)} columns, need 57')
        if not re.fullmatch(r'[0-9A-F]{16}', c[0]):
            raise SystemExit(f'bad title ID: {c[0]!r}')
        rows.append(c)

    add = [c for c in rows if c[0] not in have]
    if not add:
        print('  nothing to add')
        return
    print(f'  to add           : {len(add)}')
    for c in add:
        print(f'    {c[0]}  {c[1][:44]}')

    if dry:
        print('\n--dry-run: nothing written')
        return

    # new count, and the triples to insert before the join
    new_count = count + len(add)
    triple = []
    for k, c in enumerate(add, start=count):
        row = '\t'.join(c)
        triple.append(f'\n    const v1, {k:#x}\n\n')
        triple.append(f'    const-string v2, "{smali_escape(row)}"\n\n')
        triple.append('    aput-object v2, v0, v1\n')
    insert = ''.join(triple)

    # splice: new count, and the triples just before the join
    new_body = body[:m.start('n')] + f'{new_count:#x}' + body[m.end('n'):]
    join_at = new_body.find('Ljava/lang/String;->join(Ljava/lang/CharSequence;')
    if join_at < 0:
        raise SystemExit('BuildConfig.smali: could not find the String.join call')
    join_at = new_body.rfind('const-string v1,', 0, join_at)
    # keep the blank line that precedes it
    line_start = new_body.rfind('\n\n', 0, join_at)
    if line_start < 0:
        line_start = join_at
    new_body = new_body[:line_start] + insert + new_body[line_start:]

    open(path, 'w', encoding='utf-8').write(src[:i] + new_body + src[j:])
    print(f'\n  wrote {path}')
    print(f'  row count {count} -> {new_count}')


if __name__ == '__main__':
    main(sys.argv)
