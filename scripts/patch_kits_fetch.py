#!/usr/bin/env python3
"""Make a remote-kit build fall back to its bundled tools.zip.

A `-PnxKits=remote` build (fork v1.2/v1.3) insists on a downloaded build kit:

    Kit k = manifest(c).get(titleId);
    if (k == null) throw new Failure("This app version has no build kit for ...");

It carries `assets/pack/tools.zip` anyway, and `PackCheck.tools()` reads it
unconditionally, so the tables are present -- the build just refuses to look.
Games with a full set of tables in that archive (game.tsv + shader_map.tsv and
friends) run fine without a downloaded kit, exactly as a `-PnxKits=bundled`
build does.

This patch keeps the app `remote` (so the other 198 games, which do need
downloaded kits, are untouched) and only removes the throw in `Kits.fetch`:

    :cond_5
    if-eqz v8, :cond_12       ->   goto :cond_5_skipped  (straight to cached())

so a game with no manifest entry falls through to `cached(c, k)` with `v8` null
(a File whose `isFile()` is false), then to the download path, which already
handles "no internet / downloads not allowed" and only throws at the very end
if a kit really is needed and unobtainable.

WARNING: this makes games whose bundled tables are incomplete (the other 198
have game.tsv only) reach the packer with no shader tables instead of failing
early with a clear message. Only use it on builds where every game the user
will launch has a full table set.

Usage
  patch_kits_fetch.py <decoded-apktool-dir> [--dry-run] [--revert]
"""
import re
import sys

KITS = 'smali/dev/peanuts/build/Kits.smali'
GUARD = '    if-eqz v8, :cond_12\n'
BYPASS = '    # PEANUTS: no downloaded kit required; read the bundled tables (see patch_kits_fetch.py)\n    goto :cond_5_bypass\n'
LABEL = '    :cond_5\n'


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    root = argv[1]
    dry = '--dry-run' in argv
    revert = '--revert' in argv
    path = f'{root}/{KITS}'

    src = open(path, encoding='utf-8').read()
    start = src.find('.method public static fetch(')
    if start < 0:
        raise SystemExit('Kits.smali: no fetch method')
    end = src.find('.end method', start)
    body = src[start:end]

    patched = 'PEANUTS: no downloaded kit required' in body
    if revert:
        if not patched:
            print('  not patched; nothing to revert')
            return
        new = body.replace(BYPASS, '')
        new = new.replace('    if-eqz v8, :cond_12\n', GUARD) if 'if-eqz v8' not in new else new
        # insert the guard back if it was removed
        if 'if-eqz v8, :cond_12' not in new:
            new = new.replace(LABEL, LABEL + '\n' + GUARD, 1)
        src = src[:start] + new + src[end:]
        open(path, 'w', encoding='utf-8').write(src)
        print('  reverted')
        return

    if patched:
        print('  already patched; nothing to do')
        return

    occurrences = body.count(GUARD)
    if occurrences != 1:
        raise SystemExit(f'expected exactly one {GUARD!r}, found {occurrences}')

    # add the label target just before cached(), and swap the conditional for a jump
    new = body.replace(GUARD, BYPASS, 1)
    if new.count(LABEL) != 1:
        raise SystemExit(f'expected exactly one {LABEL!r}, found {new.count(LABEL)}')
    new = new.replace(LABEL, LABEL + '    :cond_5_bypass\n', 1)

    print(f'  patching {path}')
    print('    - if-eqz v8, :cond_12   (throw "no build kit")')
    print('    + goto :cond_5_bypass   (fall through to bundled tables)')
    if dry:
        print('  --dry-run: nothing written')
        return
    src = src[:start] + new + src[end:]
    open(path, 'w', encoding='utf-8').write(src)
    print('  written')


if __name__ == '__main__':
    main(sys.argv)
