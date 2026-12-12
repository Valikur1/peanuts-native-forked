#!/usr/bin/env python3
"""Build assets/pack/tools.zip exactly as android/app/build.gradle's nxPackTools task does.

Why this exists: tools.zip is the phone packer's *runtime* — dm/games/game.py, the
shader readers in dm/gfx/tools/, the rewriter tables in dm/tools/, the dmsh sources
in dm/third_party/. An APK built with a tools.zip that carries only per-game tables
installs and launches, then fails the moment a game is packed. That is not a
cosmetic omission; it is the whole engine.

The include/exclude rules are read from build.gradle by peanuts/scripts/kits.py,
never copied here, so the two cannot drift apart. If build.gradle changes, this
follows it or raises.

Usage:
    python3 scripts/make_tools_zip.py OUT.zip [--games ID,ID,...]

Without --games, every profile directory named in NX_PROFILES is included.
"""
import argparse
import glob as globmod
import os
import re
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'peanuts' / 'scripts'))
import kits  # noqa: E402


def nx_profile_ids():
    """The games this APK runs: gradle.properties' nxGames, which build.gradle feeds
    to both nxProfiles (NX_PROFILES) and nxPackTools' nxGames.each."""
    t = (REPO / 'android/app/gradle.properties').read_text(encoding='utf-8')
    m = re.search(r'^nxGames=(.*)$', t, re.MULTILINE)
    if not m:
        raise SystemExit('android/app/gradle.properties has no nxGames line')
    ids = [x.strip() for x in m.group(1).split(',') if x.strip()]
    seen, out = set(), []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out


def build_rules():
    """nxPackTools' literal include patterns, with kits.py's excludes applied."""
    g = (REPO / 'android/app/build.gradle').read_text(encoding='utf-8')
    tools = kits.block(g, "tasks.register('nxPackTools', Zip)")
    pats = []
    for line in tools.splitlines():
        code = line.split('//')[0].strip()
        m = re.fullmatch(r"include ('[^']+'(?:, '[^']+')*)", code)
        if m:
            pats += re.findall(r"'([^']+)'", m[1])
    # per-game patterns are handled by walking the game directories below
    per_game = {'dm/games/*/patches.py', 'dm/games/*/patches.tsv'}
    return [p for p in pats if p not in per_game], per_game


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('--games', help='comma-separated title IDs (default: NX_PROFILES)')
    ap.add_argument('--no-maps', action='store_true',
                    help='leave out every shader_map.tsv (see the README: a map arms the '
                         'comparison that fails on this device)')
    a = ap.parse_args()

    ids = a.games.split(',') if a.games else nx_profile_ids()
    r = kits.rules(REPO)
    excl = [re.compile(x.pattern) for x in r['exclude']]

    def excluded(rel):
        return any(x.match(rel) for x in excl)

    pats, per_game = build_rules()
    files = {}

    for p in pats:
        for f in globmod.glob(p, root_dir=REPO, recursive=True):
            fp = REPO / f
            if not fp.is_file():
                continue
            rel = Path(f).as_posix()
            if not excluded(rel):
                files[rel] = fp

    # what nxGames.each adds: each shipped profile's folder (bundled mode)
    missing = []
    for t in ids:
        d = REPO / 'dm/games' / t
        if not d.is_dir():
            missing.append(t)
            continue
        for f in sorted(d.rglob('*')):
            if not f.is_file():
                continue
            rel = f.relative_to(REPO).as_posix()
            if not excluded(rel):
                files[rel] = f

    # code is in no kit: every profile's patches.py (and its table, bundled only)
    for f in globmod.glob('dm/games/*/patches.py', root_dir=REPO):
        files[Path(f).as_posix()] = REPO / f
    for f in globmod.glob('dm/games/*/patches.tsv', root_dir=REPO):
        rel = Path(f).as_posix()
        if rel.split('/')[2] in ids and not excluded(rel):
            files[rel] = REPO / f

    if missing:
        print(f'[RED] {len(missing)} title IDs have no dm/games/<id> folder: '
              + ', '.join(missing), file=sys.stderr)

    n = 0
    with zipfile.ZipFile(a.out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in sorted(files):
            if a.no_maps and rel.endswith(('shader_map.tsv', 'shader_map.tsv.conflicts.tsv')):
                continue
            data = files[rel].read_bytes()
            if not data:
                continue
            info = zipfile.ZipInfo(rel, (2026, 12, 12, 12, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
            n += 1

    size = os.path.getsize(a.out)
    z = zipfile.ZipFile(a.out)
    maps = len([x for x in z.namelist() if x.endswith('shader_map.tsv')])
    print(f'{a.out}: {n} entries, {size:,} B ({size / 1048576:.1f} MiB), '
          f'{maps}/{len(ids)} games with shader_map.tsv')
    # The stamp PackNative keys its unpack on: assets/pack/version.txt is a SHA-256
    # over "python.zip" + its bytes + "tools.zip" + its bytes (build.gradle nxPackAssets).
    # An APK built by hand (swapping tools.zip into an existing APK) keeps the OLD stamp,
    # so the phone reuses its cached unpack and never sees the new archive. Print it so a
    # repack cannot ship stale.
    try:
        print(f'assets/pack/version.txt must be: {stamp(a.out)}')
    except FileNotFoundError:
        pass
    bad = z.testzip()
    if bad:
        print(f'[RED] corrupt entry: {bad}', file=sys.stderr)
        return 1
    for need in ('dm/games/game.py', 'dm/gfx/tools/shader_split.py'):
        if need not in z.namelist():
            print(f'[RED] missing runtime file: {need}', file=sys.stderr)
            return 1
    return 0


def stamp(tools_zip):
    """The version.txt nxPackAssets writes: SHA-256 over both zips' names and bytes."""
    import hashlib
    apk = Path(tools_zip).with_name('python.zip')
    if not apk.is_file():
        raise FileNotFoundError(apk)
    md = hashlib.sha256()
    for name, path in (('python.zip', apk), ('tools.zip', Path(tools_zip))):
        md.update(name.encode())
        md.update(path.read_bytes())
    return md.hexdigest()[:16]


if __name__ == '__main__':
    sys.exit(main())
