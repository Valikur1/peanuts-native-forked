#!/usr/bin/env python3
"""Bundled-tables fallback for a fixed list of title IDs, in both kit gates.

A `-PnxKits=remote` build (fork v1.2/v1.3) has two places that refuse to run
without a downloaded build kit, and both are reached by a normal build:

  1. Kits.fetch  -- before the build starts
         Kit k = manifest(c).get(titleId);
         if (k == null) throw new Failure("This app version has no build kit for ...");

  2. Kits.place  -- in the packer process, before the job's first tool
         File kit = kit(c, titleId);
         if (kit == null) throw new IOException("The build kit for this game is not on this phone. ...");

Both methods already carry the correct "no kit needed" exit for a
`-PnxKits=bundled` build (`if (!remote()) return null;` / `return;`). This patch
routes a listed title straight to that exit, so the build proceeds with the
tables in `assets/pack/tools.zip` -- which `PackCheck.tools()` reads
unconditionally. Every other title keeps the original error and still downloads
its kit.

fetch(): the guard `if-eqz v8, :cond_12` sits at :cond_5.
    :cond_5
    move-object/from16 v14, p1     # titleId (p1 is v18 here: .locals 17)
    const-string v15, "<id>"
    invoke-virtual {v14, v15}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v15
    if-eqz v15, :cond_5_bypass    # listed -> return null
    ...
    if-eqz v8, :cond_12            # original guard, untouched
    ...
    :cond_5_bypass
    const/4 v15, 0x0
    return-object v15

place(): the guard is `if-eqz p0, :cond_c` and :cond_c throws. Both are
redirected to the method's own `:goto_5` (plain `return-void`) for a listed
title; p2 is the titleId parameter (`.locals 10`, so p2 = v12, addressable).
    :cond_0
    const-string v9, "<id>"
    invoke-virtual {p2, v9}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v9
    if-eqz v9, :goto_5             # listed -> return, no kit needed
    ...
    if-eqz p0, :goto_5             # was :cond_c (throw)

Usage
  patch_kits_bundled.py <decoded-apktool-dir> --games ID[,ID...]
                        [--dry-run] [--revert]
"""
import re
import sys

KITS = 'smali/dev/peanuts/build/Kits.smali'

# --- fetch -----------------------------------------------------------------
F_GUARD = '    if-eqz v8, :cond_12\n'
F_LABEL = '    :cond_5\n'
F_MARK = 'PEANUTS: bundled tables for this title (fetch)'
F_EPILOGUE = '    :cond_5_bypass\n    const/4 v15, 0x0\n\n    return-object v15\n'

# --- place -----------------------------------------------------------------
P_GUARD = '    if-eqz p0, :cond_c\n'
P_LABEL = '    :cond_0\n'
P_MARK = 'PEANUTS: bundled tables for this title (place)'
P_TAIL = '    :goto_5\n    return-void\n'
P_THROW = '    :cond_c\n'


def check_id(g):
    if not re.fullmatch(r'[0-9A-F]{16}', g):
        raise SystemExit(f'bad title ID: {g!r}')
    return g


def fetch_block(ids):
    out = ['    # ' + F_MARK + '\n', '    move-object/from16 v14, p1\n\n']
    for g in ids:
        out.append(f'    const-string v15, "{g}"\n\n')
        out.append('    invoke-virtual {v14, v15}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n')
        out.append('    move-result v15\n\n')
        out.append('    if-eqz v15, :cond_5_bypass\n\n')
    return ''.join(out)


def place_block(ids):
    out = ['    # ' + P_MARK + '\n']
    for g in ids:
        out.append(f'    const-string v9, "{g}"\n\n')
        out.append('    invoke-virtual {p2, v9}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z\n\n')
        out.append('    move-result v9\n\n')
        out.append('    if-eqz v9, :goto_5\n\n')
    return ''.join(out)


def method(src, sig):
    start = src.find(f'.method {sig}')
    if start < 0:
        raise SystemExit(f'Kits.smali: no {sig.split("(")[0]}')
    end = src.find('.end method', start)
    return start, end, src[start:end]


def patch_fetch(body, ids):
    if body.count(F_GUARD) != 1:
        raise SystemExit(f'fetch: expected one {F_GUARD!r}, found {body.count(F_GUARD)}')
    new = body.replace(F_GUARD, fetch_block(ids) + F_GUARD, 1)
    new = new.rstrip('\n') + '\n\n' + F_EPILOGUE
    return new


def patch_place(body, ids):
    if body.count(P_GUARD) != 1:
        raise SystemExit(f'place: expected one {P_GUARD!r}, found {body.count(P_GUARD)}')
    new = body.replace(P_LABEL, P_LABEL + place_block(ids), 1)
    new = new.replace(P_GUARD, '    if-eqz p0, :goto_5\n', 1)
    # the throw at :cond_c is now unreachable; keep it (harmless) so the label exists
    return new


def revert(body, mark, guard_old, label_extra, epilogue=None):
    """Strip a previously inserted block. Returns (body, changed)."""
    if mark not in body:
        return body, False
    a = body.find('    # ' + mark)
    # the inserted run ends at the first instruction that was already there
    b = body.find(guard_old, a)
    if b < 0:
        raise SystemExit(f'cannot locate the end of the {mark} block; re-decode instead')
    body = body[:a] + body[b:]
    if epilogue:
        body = body.replace(epilogue, '')
        body = body.replace(label_extra + '    :cond_5_bypass\n', label_extra)
    return body, True


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    root = argv[1]
    rest = argv[2:]
    ids, dry, do_revert = None, False, False
    while rest:
        a = rest.pop(0)
        if a == '--games':
            ids = [check_id(g.strip()) for g in rest.pop(0).split(',') if g.strip()]
        elif a == '--dry-run':
            dry = True
        elif a == '--revert':
            do_revert = True
        else:
            raise SystemExit('unknown option ' + a)

    path = f'{root}/{KITS}'
    src = open(path, encoding='utf-8').read()

    fs, fe, fbody = method(src, 'public static fetch(Landroid/content/Context;Ljava/lang/String;'
                                 'Ljava/lang/String;Ldev/peanuts/build/Kits$Progress;'
                                 'Ldev/peanuts/build/Kits$Log;)Ljava/io/File;')
    ps, pe, pbody = method(src, 'public static place(Landroid/content/Context;Ljava/io/File;'
                                 'Ljava/lang/String;)V')

    if do_revert:
        nf, c1 = revert(fbody, F_MARK, F_GUARD, F_LABEL, F_EPILOGUE)
        np_, c2 = revert(pbody, P_MARK, P_GUARD, P_LABEL)
        if not (c1 or c2):
            print('  not patched; nothing to revert')
            return
        np_ = np_.replace('    if-eqz p0, :goto_5\n', P_GUARD, 1)
        if dry:
            print('  --dry-run: nothing written')
            return
        # place comes after fetch in the file, so splice the later one first
        src = src[:ps] + np_ + src[pe:]
        src = src[:fs] + nf + src[fe:]
        open(path, 'w', encoding='utf-8').write(src)
        print('  reverted both gates')
        return

    if not ids:
        raise SystemExit('--games is required')
    if F_MARK in fbody or P_MARK in pbody:
        print('  already patched; --revert first')
        return

    nf = patch_fetch(fbody, ids)
    np_ = patch_place(pbody, ids)

    print(f'  patching {path}')
    for g in ids:
        print(f'    {g}')
    print('  fetch: listed titles return null (bundled tables)')
    print('  place: listed titles skip the packer kit throw')
    if dry:
        print('  --dry-run: nothing written')
        return
    src = src[:ps] + np_ + src[pe:]
    src = src[:fs] + nf + src[fe:]
    open(path, 'w', encoding='utf-8').write(src)
    print('  written')


if __name__ == '__main__':
    main(sys.argv)
