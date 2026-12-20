#!/usr/bin/env python3
"""Add a game's generic-host profile assets (assets/profiles/<id>.profile.bin/.seed).

`GenericProfile.envLines` hands the generic host a `DM_PROFILE_PATH` pointing at
`assets/profiles/<title ID>.profile.bin`, generated at build time by
dm/peanuts/profile/gen_runtime_profile.py from dm/games/<id>/ (grid header()).
Without it the rewrite step stops with

    This app version is missing a file it needs for this game.
    No generic host profile at assets/profiles/<id>.profile.bin

A profile.bin from another build must NOT be copied in: its header carries a
schema hash that this app's host refuses at load (profile_rt.h:

    uint32_t schema;   // a mismatch is refused, never silently defaulted

). fix56's files are schema 0x7fa6219a / 12248 bytes; this tree's are
0x5c4e8b82 / 8672 bytes. Always generate.

This script runs the repo's own generator against a temporary copy of dm/games
whose only edit is three Python 3.12-only f-strings rewritten for 3.11; the
repository itself is not modified.

Usage
  add_profile_assets.py <decoded-apktool-dir> --games ID[,ID...]
                        [--repo .] [--dry-run]

The generated files land in <decoded-apktool-dir>/assets/profiles/.
"""
import ast
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

MAGIC = 0x504E5052


def schema_of(gen_src):
    """The generator's schema: crc32 over the known macro names and the layout list."""
    src = gen_src.replace('f"char[{8}][32]"', "'char[8][32]'")
    tree = ast.parse(src)
    env = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in ('SCALAR', 'PRESENCE', 'ARRAY_NAMES', 'LAYOUT'):
                env[node.targets[0].id] = ast.literal_eval(node.value)
    known = set(env['SCALAR']) | set(env['PRESENCE']) | set(env['ARRAY_NAMES'])
    text = ','.join(sorted(known)) + '|' + '|'.join(f'{n}:{t}' for n, t in env['LAYOUT'])
    return zlib.crc32(text.encode()) & 0xffffffff


def py311_game(repo):
    """dm/games/game.py with its three 3.12-only f-strings rewritten, in a temp tree."""
    tmp = Path(tempfile.mkdtemp(prefix='genprof-'))
    shutil.copytree(repo / 'dm', tmp / 'dm', symlinks=True)
    g = tmp / 'dm' / 'games' / 'game.py'
    lines = g.read_text().split('\n')
    for i, l in enumerate(lines):
        if 'DM_GAME_WINDOW_FN' in l and l.strip().startswith('f'):
            lines[i] = ("         '#define DM_GAME_WINDOW_FN {' + ('{{' + (', '.join(wfn) or "
                        "'{\"\", 0, 0, 0, 0}') + '}}') + '}', f'#define DM_GAME_NWINDOW_FN {len(wfn)}',")
        if 'DM_GAME_DRS_CTL' in l and l.strip().startswith('f'):
            lines[i] = ("         '#define DM_GAME_DRS_CTL {' + ('{{' + (', '.join(drs) or "
                        "'{\"\", 0, 0, 0, 0}') + '}}') + '}', f'#define DM_GAME_NDRS_CTL {len(drs)}',")
    g.write_text('\n'.join(lines))
    p = tmp / 'dm' / 'peanuts' / 'profile' / 'gen_runtime_profile.py'
    p.write_text(p.read_text().replace('f"char[{8}][32]"', "'char[8][32]'"))
    return tmp


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    root = Path(argv[1])
    rest = argv[2:]
    ids, dry, repo = None, False, Path('.')
    while rest:
        a = rest.pop(0)
        if a == '--games':
            ids = [g.strip() for g in rest.pop(0).split(',') if g.strip()]
        elif a == '--dry-run':
            dry = True
        elif a == '--repo':
            repo = Path(rest.pop(0)).resolve()
        else:
            raise SystemExit('unknown option ' + a)
    if not ids:
        raise SystemExit('--games is required')
    for g in ids:
        if not re.fullmatch(r'[0-9A-F]{16}', g):
            raise SystemExit(f'bad title ID: {g!r}')

    gen = repo / 'dm' / 'peanuts' / 'profile' / 'gen_runtime_profile.py'
    want = schema_of(gen.read_text())
    print(f'  this tree\'s schema: 0x{want:08x}')
    # a reference asset from the APK being patched: the schema must agree
    ref = root / 'assets' / 'profiles'
    sample = next((p for p in sorted(ref.glob('*.profile.bin'))), None) if ref.is_dir() else None
    if sample:
        got = struct.unpack_from('<I', sample.read_bytes(), 4)[0]
        print(f'  asset already in the APK ({sample.name}): 0x{got:08x}')
        if got != want:
            raise SystemExit('schema mismatch: generated profiles would be refused at load')
    else:
        print('  (no existing profile.bin in the tree to compare against)')

    tmp = py311_game(repo)
    try:
        out_dir = root / 'assets' / 'profiles'
        out_dir.mkdir(parents=True, exist_ok=True)
        for g in ids:
            for kind, ext in (('profile', 'profile.bin'), ('seed', 'seed')):
                dst = out_dir / f'{g}.{ext}'
                cmd = [sys.executable, str(tmp / 'dm/peanuts/profile/gen_runtime_profile.py'),
                       kind, g, str(dst)]
                r = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
                if r.returncode != 0:
                    raise SystemExit(f'{g} {kind}: {r.stderr.strip()[:400]}')
                print(f'    {g}.{ext}: {dst.stat().st_size if dst.exists() else 0} bytes')
                if ext == 'profile.bin':
                    b = dst.read_bytes()
                    m, s = struct.unpack_from('<II', b, 0)
                    if m != MAGIC or s != want:
                        raise SystemExit(f'{g}: bad header magic=0x{m:08x} schema=0x{s:08x}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('  done')


if __name__ == '__main__':
    main(sys.argv)
