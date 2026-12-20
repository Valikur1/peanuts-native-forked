#!/usr/bin/env python3
"""Apply the source-only Vesperia profile to an isolated, exact v2.7 tree."""
from pathlib import Path
import shutil
import subprocess
import sys

TITLE = '01002C0008E52000'
HERE = Path(__file__).resolve().parent


def main(root):
    root = Path(root).resolve()
    if (root / 'FORKED-VERSION').read_text().strip() != 'v2.7':
        raise SystemExit('Expected the fork v2.7 source tree')
    target = root / 'dm/games' / TITLE
    if target.exists():
        raise SystemExit('Refusing to overwrite an existing Vesperia profile')
    release = root / 'peanuts/release-titles.txt'
    entries = release.read_text().splitlines()
    if TITLE in entries:
        raise SystemExit('Title is already in release-titles.txt')
    props = root / 'android/app/gradle.properties'
    lines = props.read_text().splitlines()
    indices = [i for i, line in enumerate(lines) if line.startswith('nxGames=')]
    if len(indices) != 1:
        raise SystemExit('Expected exactly one nxGames row')
    index = indices[0]
    titles = lines[index][len('nxGames='):].split(',')
    if TITLE in titles or set(titles) != set(entries):
        raise SystemExit('Existing nxGames and release titles do not match')
    catalog = root / 'peanuts/games.tsv'
    if any(line.split('\t', 1)[0] == TITLE for line in catalog.read_text().splitlines()):
        raise SystemExit('Title is already in the game catalog')
    address_test = root / 'peanuts/tests/test_address_space.py'
    test_text = address_test.read_text()
    set_end = "'010043B013C5C000')}   # title ID:"
    runtime_loop = "for title in sorted(SET)[:1] + ['01007EF00011E000']:"
    if test_text.count(set_end) != 1 or test_text.count(runtime_loop) != 1:
        raise SystemExit('Unexpected address-space test layout')
    # Two existing v2.7 profiles also declare 39 bits but were missing from this test's list.
    test_text = test_text.replace(set_end, "'010043B013C5C000', '010060700AC50000', '01006DC010326000', '" + TITLE + "')}   # title ID:")
    test_text = test_text.replace(runtime_loop, "for title in ['" + TITLE + "'] + sorted(SET)[:1] + ['01007EF00011E000']:")
    shutil.copytree(HERE / 'profile', target)
    address_test.write_text(test_text)
    release.write_text('\n'.join(entries + [TITLE]) + '\n')
    lines[index] += ',' + TITLE
    props.write_text('\n'.join(lines) + '\n')
    with catalog.open('a') as f:
        f.write(TITLE + '\tTales of Vesperia: Definitive Edition\t\tno\t\thvc823\n')
    subprocess.run([sys.executable, str(root / 'peanuts/scripts/games_catalog.py')], cwd=root, check=True)
    print('Applied experimental Vesperia profile; FORKED-VERSION remains v2.7')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: apply.py <isolated v2.7 source directory>')
    main(sys.argv[1])
