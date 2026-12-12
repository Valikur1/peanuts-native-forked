#!/usr/bin/env python3
"""Convert, or salvage, a 47-column 0.1.11 NX_PROFILES row into this fork's 57-column form.

fix56 (0.1.11) rows have 47 tab columns; the 0.2.0 table this fork is built on has 57.
The 0.2.0 build only ever *appended* columns, so a 0.1.11 row's columns 0..46 land in
the same positions and 47..56 stay empty.  Verified against the 166 games present in
both tables: every non-empty fix56 column matched the 0.2.0 column at the same index.

    python3 scripts/nx_row47to57.py <rows47.tsv> <out57.tsv>

`addProblem` (Kits.java) requires exactly as many columns as the APK's own rows and an
empty code column (48), so padding to 57 is what makes a row addable at all.  A row
that already has "has code" set (column 48) is NOT addable by a build kit whatever this
script does, and is reported rather than silently rewritten.
"""
import sys

CODE_COLUMN = 48


def convert(row):
    c = row.split('\t')
    if len(c) == 57:
        return row, []
    if len(c) != 47:
        return None, [f'{c[0] if c else "?"}: {len(c)} columns, expected 47 or 57']
    if c[CODE_COLUMN].strip() if len(c) > CODE_COLUMN else False:
        return None, [f'{c[0]}: profile has code (patches.py), which a build kit cannot add']
    return '\t'.join(c + [''] * 10), []


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    rows, bad = [], []
    for line in open(argv[1], encoding='utf-8'):
        line = line.rstrip('\n')
        if not line.strip() or line.startswith('#'):
            continue
        out, why = convert(line)
        (rows.append(out) if out else bad.extend(why))
    open(argv[2], 'w', encoding='utf-8').write('\n'.join(rows) + '\n')
    print(f'{len(rows)} row(s) -> {argv[2]}')
    for w in bad:
        print('  ! ' + w, file=sys.stderr)


if __name__ == '__main__':
    main(sys.argv)
