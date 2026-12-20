#!/usr/bin/env python3
"""Let a remote-kit build read the bundled tables for specific games only.

A `-PnxKits=remote` build (fork v1.2/v1.3) insists on a downloaded build kit:

    Kit k = manifest(c).get(titleId);
    if (k == null) throw new Failure("This app version has no build kit for ...");

It carries `assets/pack/tools.zip` anyway, and `PackCheck.tools()` reads it
unconditionally, so for a game whose full table set is in that archive the tables
are already on the phone -- the build just refuses to look.

Everything after that throw dereferences `k` (cached(c, k), k.sha256, k.size), so
skipping only the throw would NullPointerException. The safe cut is to return null
early, which is exactly what a `-PnxKits=bundled` build does:

    public static File fetch(...) {
        if (!remote()) return null;
        ...
        if (!remote || app == null) ...        <- bundled: null

    BuildService.stepKit ignores the return value; Profile.java carries the
    game's tables and patches.py, and PackCheck.tools() opens
    assets/pack/tools.zip itself.

So for an allowed title the patched method returns null before touching the
manifest, and for every other title it falls through unchanged.

Compiled form of the guard in `Kits.fetch`:

    :cond_5
    if-eqz v8, :cond_12        # v8 = manifest Kit; null -> throw "no build kit"

Patched:

    :cond_5
    const-string v15, "<id>"    # one per allowed id
    invoke-virtual {p1, v15}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v15
    if-eqz v15, :cond_5_bypass  # this title -> return null (bundled behaviour)
    ... next id ...
    if-eqz v8, :cond_12         # original guard, untouched
    ...
    :cond_5_bypass
    const/4 v15, 0x0
    return-object v15

`p1` (the titleId) lives above v15 because of `.locals 17`, so it is copied to v14
before the comparisons; `v14` and `v15` are dead at the guard (first written at
line 418 of the method), and no branch targets the region between the label and
the guard, so the copied value cannot be clobbered.

Usage
  patch_kits_fetch_scoped.py <decoded-apktool-dir> --games ID[,ID...] [--dry-run]
                             [--revert]
"""
import re
import sys

KITS = 'smali/dev/peanuts/build/Kits.smali'
GUARD = '    if-eqz v8, :cond_12\n'
LABEL = '    :cond_5\n'
MARKER = 'PEANUTS: bundled tables for this title'
EPILOGUE = '    :cond_5_bypass\n    const/4 v15, 0x0\n\n    return-object v15\n'


def check_id(g):
    if not re.fullmatch(r'[0-9A-F]{16}', g):
        raise SystemExit(f'bad title ID: {g!r}')
    return g


def build_block(ids):
    # p1 sits above v15 (.locals 17), and invoke-virtual's 16-bit register form cannot
    # reach it, so copy the titleId down once. v14 is dead here (first written at line 418).
    out = ['    # ' + MARKER + ' (see patch_kits_fetch_scoped.py)\n',
           '    move-object/from16 v14, p1\n\n']
    for g in ids:
        out.append(f'    const-string v15, "{g}"\n\n')
        out.append('    invoke-virtual {v14, v15}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n')
        out.append('    move-result v15\n\n')
        out.append('    if-eqz v15, :cond_5_bypass\n\n')
    return ''.join(out)


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    root = argv[1]
    rest = argv[2:]
    ids, dry, revert = None, False, False
    while rest:
        a = rest.pop(0)
        if a == '--games':
            ids = [check_id(g.strip()) for g in rest.pop(0).split(',') if g.strip()]
        elif a == '--dry-run':
            dry = True
        elif a == '--revert':
            revert = True
        else:
            raise SystemExit('unknown option ' + a)

    path = f'{root}/{KITS}'
    src = open(path, encoding='utf-8').read()
    start = src.find('.method public static fetch(')
    if start < 0:
        raise SystemExit('Kits.smali: no fetch method')
    end = src.find('.end method', start)
    body = src[start:end]

    if revert:
        if MARKER not in body:
            print('  not patched; nothing to revert')
            return
        # cut from the marker comment through the epilogue we appended, then restore the guard
        a = body.find('    # ' + MARKER)
        b = body.find(EPILOGUE)
        if a < 0 or b < 0:
            raise SystemExit('cannot locate the patch region; restore Kits.smali by re-decoding')
        # between the block and the epilogue sit our tests + the original guard; drop ours only
        mid = body[a:b]
        if GUARD in mid:
            mid = mid[mid.index(GUARD):]      # keep the original guard and everything after it
        else:
            mid = GUARD + mid
        tail = body[b + len(EPILOGUE):]
        new = (body[:a] + mid).rstrip('\n') + '\n' + tail
        if new.count(GUARD) != 1:
            raise SystemExit(f'after revert expected one guard, found {new.count(GUARD)}')
        open(path, 'w', encoding='utf-8').write(src[:start] + new + src[end:])
        print('  reverted')
        return

    if not ids:
        raise SystemExit('--games is required')
    if MARKER in body:
        print('  already patched; --revert first')
        return
    if body.count(GUARD) != 1:
        raise SystemExit(f'expected one {GUARD!r}, found {body.count(GUARD)}')

    # 1. put the ID tests immediately before the guard
    new = body.replace(GUARD, build_block(ids) + GUARD, 1)
    # 2. append the early-return epilogue at the end of the method
    new = new.rstrip('\n') + '\n\n' + EPILOGUE

    print(f'  patching {path}')
    print(f'  titles that use the bundled tables ({len(ids)}):')
    for g in ids:
        print(f'    {g}')
    print('  other games keep the original "no build kit" error')
    if dry:
        print('  --dry-run: nothing written')
        return
    open(path, 'w', encoding='utf-8').write(src[:start] + new + src[end:])
    print('  written')


if __name__ == '__main__':
    main(sys.argv)
