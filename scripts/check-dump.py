#!/usr/bin/env python3
"""check-dump.py — does this dump match the game profile that ships the game?

WHY THIS EXISTS
---------------
A profile pins the build it was written for by the first 16 bytes of each NSO
module's header (`bf_want.tsv` / the `build` row's `main=...`, `subsdk0=...`,
`sdk=...`, computed by build_ipa_from_nsp.py's `build_id()`: seek 0x40, read 16
bytes, hex). A dump of another version, or another region's build, produces a
different hash and the profile's memory rows, shader facts and cuts are for a
different binary. This reads a dump folder and says, per module, whether it
matches, without needing the game, a console, or any network.

USAGE
    scripts/check-dump.py <title ID> <dump folder> [--update <version>]

  <dump folder>   the pack_android.py / build_ipa_from_nsp.py layout:
                    base/exefs/main, base/exefs/subsdk0, ...   (base game)
                    updates/<v>/exefs/...                       (an update)
                  `--update <v>` reads updates/<v>/exefs instead of base/exefs,
                  which is what an update's profile pins (NEO 1.03, DQ 1.0.1).

  The profile is read from dm/games/<title ID>/game.tsv of this repository, so
  the script works from any working directory.

EXIT CODE
    0  every module the profile pins is present and matches
    1  a module differs, is missing, or the title has no profile
    2  the dump folder does not have the expected layout
"""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def build_id(nso):
    """The profile's build ID: bytes 0x40..0x50 of the NSO, hex (build_ipa_from_nsp.py)."""
    with open(nso, 'rb') as f:
        f.seek(0x40)
        return f.read(16).hex()


def profile_build(tsv):
    """{module: id} from the profile's `build` row, or None when it has none.

    The row is: build <version> <name> main=<hex> subsdk0=<hex> sdk=<hex> ...
    A profile may carry several `build` rows (one per supported version); this
    returns the first, and the caller is told when there is more than one.
    """
    rows = []
    for line in tsv.read_text().splitlines():
        if line.startswith('#') or not line.strip():
            continue
        f = line.split('\t')
        if f[0] == 'build':
            ids = {}
            for cell in f[3:]:
                if '=' in cell:
                    k, v = cell.split('=', 1)
                    ids[k] = v
            rows.append((f[1], f[2] if len(f) > 2 else '', ids))
    return rows


def main(argv):
    if len(argv) < 3:
        print(__doc__.strip().split('USAGE')[1].split('EXIT CODE')[0].strip())
        return 2
    title, dump = argv[1], Path(argv[2])
    update = None
    if '--update' in argv:
        i = argv.index('--update')
        if i + 1 >= len(argv):
            print('--update needs a version (e.g. --update 1.03)')
            return 2
        update = argv[i + 1]

    tsv = REPO / 'dm' / 'games' / title / 'game.tsv'
    if not tsv.is_file():
        print(f'no profile: {tsv.relative_to(REPO)} does not exist')
        print('  (a title with no profile cannot be packed or matched)')
        return 1

    rows = profile_build(tsv)
    name = next((l.split('\t')[1] for l in tsv.read_text().splitlines()
                 if l.startswith('name\t')), title)
    print(f'{name}  ({title})')
    print(f'profile: {tsv.relative_to(REPO)}')
    if not rows:
        print('this profile pins no build IDs: nothing to compare '
              '(it is provisional; build_ipa_from_nsp.py writes them on a real pack)')
        return 1
    if len(rows) > 1:
        print(f'note: the profile has {len(rows)} build rows; comparing the first '
              f'({rows[0][0]} {rows[0][1]})')
    ver, ver_name, pinned = rows[0]
    print(f'build:   {ver}' + (f'  ({ver_name})' if ver_name else ''))
    print()

    if update:
        exefs = dump / 'updates' / update / 'exefs'
        where = f'updates/{update}/exefs'
    else:
        exefs = dump / 'base' / 'exefs'
        where = 'base/exefs'
    if not exefs.is_dir():
        print(f'{where} not found under {dump}')
        print('  expected: <dump>/base/exefs/main, or <dump>/updates/<v>/exefs/main')
        return 2

    ok = True
    for mod, want in pinned.items():
        # an update usually carries only some modules; the rest come from base
        for cand, src in ((exefs / mod, where),
                          (dump / 'base' / 'exefs' / mod, 'base/exefs')):
            if cand.is_file():
                break
        else:
            print(f'  {mod:<10} MISSING   (not in {where} or base/exefs)')
            ok = False
            continue
        got = build_id(cand)
        if got == want:
            print(f'  {mod:<10} match     {got}  [{src}]')
        else:
            print(f'  {mod:<10} MISMATCH  got {got}')
            print(f'  {"":<10}           want {want}')
            print(f'  {"":<10}           the profile is for another build of this game')
            ok = False

    print()
    if ok:
        print('OK: this dump is the build the profile was written for')
        print('    (module hashes match; the profile\'s memory, shader and patch rows apply)')
    else:
        print('NO MATCH: do not expect the profile\'s rows to fit this dump')
        print('  A wrong version or another region\'s build lands here. Same game')
        print('  name, different binary. Pinning needs the dump the profile was')
        print('  written from (or a new profile for this one).')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
