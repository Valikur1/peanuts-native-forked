#!/usr/bin/env python3
"""Generate an NX_PROFILES row (as android/app/build.gradle's nxProfiles builds it) from a
dm/games/<title ID>/ profile, for the local-only profiles that never had a row compiled.

A faithful port of build.gradle's field order and each helper. Portable back to Python 3.11:
the Gradle source needs 3.12+, which this environment does not have.

  python3 scripts/nx_profile_row.py <title ID> [<title ID> ...]
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GAMES = REPO / 'dm/games'


def tsv_rows(game, key):
    f = GAMES / game / 'game.tsv'
    if not f.is_file():
        return []
    return [l.split('\t') for l in f.read_text(encoding='utf-8').splitlines() if l.startswith(key + '\t')]


def col(row, i, default=''):
    return row[i].strip() if len(row) > i else default


def clean(s):                       # reqText / the option and preset cleaners
    return re.sub(r'[;|]', ',', re.sub(r'[\t\n\\"]', ' ', s)).strip()


def build_clean(s):
    return re.sub(r'[\t\n\\"]', ' ', s)


def name_of(g):
    r = tsv_rows(g, 'name')
    return r[0][1] if r and len(r[0]) > 1 else g


def shader_keys(g):
    f = GAMES / g / 'shader_map.tsv'
    if not f.is_file():
        return set()
    m = {c[3] for c in (l.split('\t') for l in f.read_text(encoding='utf-8',
         errors='replace').splitlines()
         if l and not l.startswith('#') and not l.startswith('package\t'))
         if len(c) > 3}
    seen = GAMES / g / 'shader_seen.tsv'
    if not seen.is_file():
        return m
    sel = {l[:16] for l in seen.read_text(encoding='utf-8', errors='replace').splitlines()
           if re.fullmatch(r'[0-9a-f]{16}.*', l, re.S)} & m
    keys = set(sel)
    for t in ('shader_pairs.tsv', 'pso_pairs.tsv'):
        pf = GAMES / g / t
        if pf.is_file():
            for l in pf.read_text(encoding='utf-8', errors='replace').splitlines():
                if l.strip() and not l.startswith('#'):
                    c = l.strip().split()
                    if len(c) == 2 and c[0] in sel and c[1] in m:
                        keys.add(c[1])
    return keys


def android_builds(g):
    only = [w for r in tsv_rows(g, 'android_builds') for v in r[1:]
            for w in v.strip().split() if w]
    return only


def builds_of(g):
    only = android_builds(g)
    out = []
    for c in tsv_rows(g, 'build'):
        v = col(c, 1)
        if only and v not in only:
            continue
        m = re.search(r'\d+', v)
        s = m.group() if m else v
        if len(c) > 2 and re.fullmatch(r'\d+(\.\d+)+', c[2]):
            s += ' @' + c[2]
        out.append(s + ' ' + ' '.join(c[3:]))
    return ';'.join(out)


def read_rows(g):
    f = GAMES / g / 'readiness.tsv'
    if not f.is_file():
        return []
    # Gradle splits the whole file on '\n\t', not line by line: each row must carry that
    # separator except the first. Reproduced exactly.
    # Already-split lines (as Gradle's splitLines gives them), so a record keeps whatever
    # trailing newline the file has before its '\t' rows: status<<newline>>playable, degraded<<tab>>...
    # Gradle: readLines() (no terminators), drop comments and blanks, then split EACH line on
    # '\n\t' -- which no single line contains, so each surviving line is one record.
    lines = [l for l in f.read_text(encoding='utf-8').splitlines()
             if l.strip() and not l.startswith('#')]
    return [[p for l in lines for p in l.split('\n\t')][i].split('\t')
            for i in range(len([p for l in lines for p in l.split('\n\t')]))]



def reqs_of(g):
    return ';'.join('|'.join(clean(x) for x in (c[:3] + [' '.join(c[3:])]))
                    for c in read_rows(g)
                    if len(c) >= 4 and c[0] in ('required', 'degraded'))


def status_of(g):
    for c in read_rows(g):
        if len(c) >= 2 and c[0] == 'status':
            return c[1].strip()
    return ''


def resolution_of(g):
    if tsv_rows(g, 'window_fn'):
        return 'window'
    rs = tsv_rows(g, 'graphics_scale')
    if not rs:
        return ''
    return 'scale:' + ','.join(f'{col(c,1)}={col(c,2)}/{col(c,3)}' for c in rs)


def romfs_checks_of(g):
    return ';'.join('|'.join([col(c, 1), col(c, 2),
                              re.sub(r'[\\"]', ' ', col(c, 3))])
                    for c in tsv_rows(g, 'romfs_check') if len(c) >= 4)


def gpu_ts_of(g):
    rs = tsv_rows(g, 'gpu_timestamps')
    return 'segment' if not rs or len(rs[0]) < 2 else rs[0][1].strip()


def window_of(g):
    rs = tsv_rows(g, 'android_window')
    return '' if not rs or len(rs[0]) < 2 else rs[0][1].strip()


def flag(g, key):
    return '1' if tsv_rows(g, key) else ''


def fps_limit_of(g):
    rs = tsv_rows(g, 'fps_limit')
    return '' if not rs or len(rs[0]) < 2 or rs[0][1].strip() == '0' else rs[0][1].strip()


def steps_of(g):
    ft = tsv_rows(g, 'fps_target')
    stub = False
    pp = GAMES / g / 'patches.py'
    pt = GAMES / g / 'patches.tsv'
    if pp.is_file() and re.search(r'(?m)^\s*FRAME_STEP\s*=', pp.read_text(encoding='utf-8', errors='replace')):
        stub = True
    if pt.is_file() and re.search(r'(?m)^step_(put|reloc_site)\t', pt.read_text(encoding='utf-8', errors='replace')):
        stub = True
    ok = bool(tsv_rows(g, 'fps_steps')) or (bool(ft) and len(ft[0]) > 1
                                           and ft[0][1].strip() != '0' and stub)
    return '1' if ok else ''


def options_of(g):
    out = []
    for c in tsv_rows(g, 'option'):
        env, label, desc = col(c, 1), col(c, 2), col(c, 3)
        mode, implies, needs, group = 'restart', '', '', ''
        patches = '~'.join(','.join([p[2], 'm' + p[3], p[4], p[5]])
                           for p in tsv_rows(g, 'option_patch')
                           if len(p) > 1 and p[1] == env and p[2:3])
        if p := [p for p in tsv_rows(g, 'option_patch') if len(p) > 1 and p[1] == env]:
            patches = '~'.join(','.join([x[2], 'm' + x[3], x[4], x[5]]) for x in p if len(x) == 6)
        if len(c) > 4:
            for tok in [w for v in c[4:] for w in v.strip().split()]:
                if tok in ('restart', 'live'):
                    mode = tok
                elif tok.startswith('implies='):
                    implies = tok[8:].strip()
                elif tok.startswith('needs='):
                    needs = tok[6:].strip()
                elif tok.startswith('group='):
                    group = tok[6:].strip()
        f = [env, label, desc, mode, implies, needs, patches] + (['group=' + group] if group else [])
        out.append('|'.join(clean(x) for x in f))
    return ';'.join(out)


def scene_of(g):
    if not tsv_rows(g, 'scene_scale_palette'):
        overlays = []
    else:
        overlays = []
        for c in tsv_rows(g, 'scene_scale'):
            if len(c) >= 4:
                lab = ' '.join(c[4:]).strip() if len(c) > 4 else c[1].strip()
                overlays.append('|'.join(clean(x) for x in
                    [c[1].strip(), lab or c[1].strip(), c[2].strip(), c[3].strip()]))
    args = []
    for c in tsv_rows(g, 'scene_arg'):
        if len(c) >= 5:
            lab = ' '.join(c[4:]).strip() if len(c) > 4 else c[1].strip()
            argv = ' '.join(w.replace('{s}', c[2].strip()) for w in c[3].strip().split())
            args.append('|'.join(clean(x) for x in
                [c[1].strip(), lab or c[1].strip(), c[2].strip(), 'arg', argv]))
    return ';'.join(overlays + args)


def presets_of(g):
    outs = {c[1].strip(): [c[2].strip().split('x'), c[3].strip()]
            for c in tsv_rows(g, 'scene_output')
            if len(c) >= 4 and re.fullmatch(r'\d+x\d+', c[2].strip())}
    pal = bool(tsv_rows(g, 'scene_scale_palette'))
    out = []
    for c in tsv_rows(g, 'res_preset'):
        if len(c) < 4:
            continue
        pid, win, t = c[1].strip(), c[2].strip(), c[3].strip()
        label = ' '.join(c[4:]).strip() if len(c) > 4 else pid
        m = ['default', '0'] if t == 'default' else (re.fullmatch(r'(floor|fixed):(\d+)', t))
        if m is None:
            continue
        m = list(m) if isinstance(m, (list, tuple)) else [m.group(1), m.group(2)]
        o = outs.get(win)
        if m[0] != 'default' and (not pal or o is None):
            continue
        row = [pid, label or pid, win, m[0], m[1],
               o[0][0] if o else '0', o[0][1] if o else '0', o[1] if o else 'open']
        out.append('|'.join(clean(x) for x in row))
    return ';'.join(out)


def preset_from_of(g):
    ids = [x.split('|')[0] for x in presets_of(g).split(';') if x]
    return ';'.join(f'{col(c,1)}={col(c,2)}' for c in tsv_rows(g, 'res_preset_from')
                    if len(c) >= 3 and re.fullmatch(r'[A-Za-z0-9_-]+', col(c, 1))
                    and col(c, 2) in ids and col(c, 1) not in ids)


def skip_layers_of(g):
    rs = tsv_rows(g, 'skip_layers')
    return '' if not rs or len(rs[0]) < 2 else re.sub(r'[^0-9a-fA-F,]', '', rs[0][1].strip())


def variants_of(g):
    return ','.join(col(c, 1) + '=' + (col(c, 3) or col(c, 1))
                    for c in tsv_rows(g, 'variant') if len(c) > 1 and col(c, 1))


def link_play_of(g):
    return '1' if any(len(c) > 1 and c[1].strip() == '1' for c in tsv_rows(g, 'link_play')) else ''


def aspects_of(g):
    return ','.join(c[1].strip() for c in tsv_rows(g, 'aspect') if len(c) > 1 and c[1].strip())


def cheats_of(g):
    return '1' if tsv_rows(g, 'cheats') else ''


def fps_limit_max_of(g):
    rs = tsv_rows(g, 'fps_limit_max')
    return '' if not rs else col(rs[0], 1)


def fps_limit_min_of(g):
    rs = tsv_rows(g, 'fps_limit_min')
    return '' if not rs else col(rs[0], 1)


def fps_modes_of(g):
    rs = tsv_rows(g, 'fps_modes')
    return '' if not rs else col(rs[0], 1)


def fps_lock_of(g):
    kinds = ['fps_f32', 'vsyncs_i32', 'ms_f32', 'fps_i32', 'ticks_u32', 'secs_f32', 'mode_u32',
             'fps_f64', 'min_vsyncs_i32', 'extra_vsyncs_u8', 'interval_i32', 'interval_mode_u32']
    out = []
    for c in tsv_rows(g, 'fps_lock'):
        if len(c) == 7 and re.fullmatch(r'[0-9a-f]{32}', c[1]) and c[2] in kinds:
            out.append(','.join(c[1:7]))
    return ';'.join(out)


def fps_locker_of(g):
    kinds = ['zero_i32', 'target_f32', 'frame_ms_f32', 'frame_ms2_f32', 'vsync_u32',
             'inverse_f32', 'frame_scaled_f32', 'target_scaled_f32', 'time_ratio_f32',
             'flag_cap_u8', 'target_i32', 'zero_u16', 'time_step_pair_f32', 'constant_i32',
             'elapsed_fps_f32', 'flag_cap_u32_gt', 'step_ticks_u32', 'target_offset_f32',
             'frame_offset_ms_f32', 'vsync_index_u32', 'vsync_floor_u32', 'zero_u8']
    out = []
    for c in tsv_rows(g, 'fpslocker') + tsv_rows(g, 'fps_memory'):
        if len(c) == 6 and re.fullmatch(r'[0-9a-f]{32}', c[1]) and c[2] in kinds:
            out.append(','.join(c[1:6]))
    return ';'.join(out)


def plan_of(key):
    def f(g):
        out = []
        for c in tsv_rows(g, key):
            if len(c) == 5 and re.fullmatch(r'[0-9a-f]{32}', c[1]):
                out.append(','.join(c[1:5]))
        return ';'.join(out)
    return f


def fps_target_of(g):
    rs = tsv_rows(g, 'fps_target')
    if not rs or len(rs[0]) < 2 or not re.fullmatch(r'[1-9][0-9]*', rs[0][1].strip()):
        return ''
    return rs[0][1].strip()


VSYNC_KINDS = ['vsyncs_i32', 'min_vsyncs_i32', 'extra_vsyncs_u8', 'mode_u32', 'ticks_u32',
               'interval_i32', 'interval_mode_u32']


def fps_rates_of(g):
    only = android_builds(g)
    kinds = {}
    for c in tsv_rows(g, 'fps_lock'):
        if len(c) > 2:
            kinds.setdefault(c[1].strip(), []).append(c[2].strip())
    mains = []
    for c in tsv_rows(g, 'build'):
        if only and c[1].strip() not in only:
            continue
        b = next((x[5:] for x in c[3:] if x.startswith('main=')), None)
        if b:
            mains.append(b)
    if mains and all(any(k not in VSYNC_KINDS for k in kinds.get(b, [])) for b in mains):
        return '40,45'
    return ''


def aspect_untested_of(g):
    if not tsv_rows(g, 'aspect_plan'):
        return ''
    tested = REPO / 'peanuts/aspect-tested.tsv'
    ok = set()
    if tested.is_file():
        ok = {l.split('\t')[0].strip() for l in tested.read_text(encoding='utf-8').splitlines()
              if l.strip() and not l.startswith('#')}
    return '' if g in ok else '1'


def req_rows(g, key):
    return '1' if tsv_rows(g, key) else ''


def aspect_plan_of(g):
    out = []
    for c in tsv_rows(g, 'aspect_plan'):
        if len(c) == 5 and re.fullmatch(r'[0-9a-f]{32}', c[1]):
            out.append(','.join(c[1:5]))
    return ';'.join(out)


def option_groups_of(g):
    return ';'.join('|'.join(clean(col(c, i)) for i in (1, 2, 3))
                    for c in tsv_rows(g, 'option_group') if len(c) > 3)


def local_play_of(g):
    rs = tsv_rows(g, 'local_play')
    if not rs or len(rs[0]) < 2:
        return ''
    return build_clean(' '.join(x.strip() for x in rs[0][1:] if x.strip()))


def thread_tuning_of(g):
    out = []
    for c in tsv_rows(g, 'android_thread_tuning'):
        if len(c) == 3 and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._ -]*', c[1]):
            out.append(c[1] + '|' + c[2])
    return ';'.join(out)


def op_mode_of(g):
    return 'handheld' if any(len(c) > 1 and c[1].strip() == 'handheld'
                             for c in tsv_rows(g, 'op_mode')) else ''


def code_of(g):
    return '1' if (GAMES / g / 'patches.py').is_file() else ''


def ue_malloc_of(g):
    out = []
    for c in tsv_rows(g, 'ue_malloc'):
        c = [x.strip() for x in c]
        if len(c) == 7 and re.fullmatch(r'[0-9a-f]{32}', c[1]):
            out.append(','.join(c[1:7]))
    return ';'.join(out)


def screen_mode_free_of(g):
    rs = tsv_rows(g, 'screen_mode')
    if rs and len(rs[0]) > 1:
        return '1' if rs[0][1].strip() == 'free' else ''
    return '1' if any(len(c) > 1 and c[1].strip() == '1'
                      for c in tsv_rows(g, 'screen_mode_free')) else ''


def screen_mode_handheld_of(g):
    rs = tsv_rows(g, 'screen_mode')
    if rs and len(rs[0]) > 1:
        v = rs[0][1].strip()
        return v if v in ('always', 'low_ram') else ''
    rs = tsv_rows(g, 'screen_mode_handheld')
    return '' if not rs or len(rs[0]) < 2 else rs[0][1].strip()


def screen_mode_note_of(g):
    rs = tsv_rows(g, 'screen_mode')
    rows = [rs[0][1:]] if rs and len(rs[0]) > 1 else tsv_rows(g, 'screen_mode_note')
    if not rows or len(rows[0]) < 2:
        return ''
    return build_clean(' '.join(x.strip() for x in rows[0][1:] if x.strip()))


def firmware_fonts_of(g):
    return '1' if any(len(c) > 1 and c[1].strip() == '1'
                      for c in tsv_rows(g, 'needs_firmware_fonts')) else ''


def drs_floor_of(g):
    out = []
    for c in tsv_rows(g, 'drs_floor'):
        if len(c) == 6:
            out.append(','.join(c[1:6]))
    return ';'.join(out)


def online_play_of(g):
    rs = tsv_rows(g, 'online_play')
    if not rs or len(rs[0]) < 2:
        return ''
    return build_clean(' '.join(x.strip() for x in rs[0][1:] if x.strip()))


def recommend_of(g):
    """Only the rows that pass the build's own validation, joined as build.gradle joins them."""
    out = []
    for c in tsv_rows(g, 'recommend'):
        words = [w for v in c[1:] for w in v.strip().split() if w]
        if len(words) < 2:
            continue
        out.append('|'.join(build_clean(w) for w in words))
    return ';'.join(out)


INPUT_TABLES = ['shader_facts.tsv', 'shader_map.tsv', 'shader_map.tsv.conflicts.tsv',
                'shader_pairs.tsv', 'pso_pairs.tsv', 'bf_want.tsv', 'geo_mesh.tsv', 'dual_want.tsv']


def shader_inputs_of(g):
    """dmsh_chain.py inputs(): the shader tables (a missing one as 'missing') and the nvn_* /
    shader_* rows, SHA-256's first 12 hex. Reproduced here because dmsh_chain.py needs Python 3.12."""
    banks = tsv_rows(g, 'guest_spirv')
    if banks:
        c = banks[0][1:]
        if len(banks) == 1 and len(c) == 4:
            return 'spirv:' + ':'.join(c)
    vk = tsv_rows(g, 'guest_vulkan')
    if vk and len(vk) == 1 and len(vk[0]) == 2:
        return 'vulkan:' + vk[0][1]
    import hashlib
    d = GAMES / g
    h = hashlib.sha256()
    for f in INPUT_TABLES:
        p = d / f
        h.update(f'game/{f}'.encode() + b'\0' + (p.read_bytes() if p.exists() else b'missing') + b'\0')
    rows = []
    gt = d / 'game.tsv'
    if gt.is_file():
        for line in gt.read_text(encoding='utf-8', errors='replace').splitlines():
            if '\t' not in line:
                continue
            k, rest = line.split('\t', 1)
            if k.startswith(('nvn_', 'shader_')):
                rows.append(f'{k}\t{rest}\n')
    h.update(''.join(rows).encode())
    return h.hexdigest()[:12]


FIELDS = [
    ('title', lambda g: g),
    ('name', lambda g: build_clean(name_of(g))),
    ('shaders', lambda g: str(len(shader_keys(g)))),
    ('shader_inputs', shader_inputs_of),
    ('builds', builds_of),
    ('reqs', reqs_of),
    ('status', status_of),
    ('delta', lambda g: ''), ('stamp', lambda g: ''),
    ('resolution', resolution_of),
    ('romfs_checks', romfs_checks_of),
    ('gpu_ts', gpu_ts_of),
    ('window', window_of),
    ('decouple', lambda g: flag(g, 'fps_decouple')),
    ('drs', lambda g: flag(g, 'drs_ctl')),
    ('fps_limit', fps_limit_of),
    ('dlss', lambda g: flag(g, 'dlss_standin')),
    ('present_only', lambda g: flag(g, 'fps_limit_present')),
    ('steps', steps_of),
    ('mesh_veg_cut', lambda g: flag(g, 'mesh_vegetation_cut')),
    ('options', options_of),
    ('scene', scene_of),
    ('presets', presets_of),
    ('skip_layers', skip_layers_of),
    ('recommend', recommend_of),
    ('variants', variants_of),
    ('preset_from', preset_from_of),
    ('link_play', link_play_of),
    ('aspects', aspects_of),
    ('_reserved', lambda g: ''),
    ('cheats', cheats_of),
    ('fps_limit_max', fps_limit_max_of),
    ('fps_locker', fps_locker_of),
    ('fps_locker_plan', plan_of('fpslocker_plan')),
    ('fps_limit_min', fps_limit_min_of),
    ('fps_modes', fps_modes_of),
    ('fps_plan_120', plan_of('fps_plan_120')),
    ('fps_step_elapsed', lambda g: flag(g, 'fps_step_elapsed')),
    ('fps_owned_default', lambda g: flag(g, 'fps_owned_default')),
    ('aspect_plan', aspect_plan_of),
    ('aspect_untested', aspect_untested_of),
    ('fps_target', fps_target_of),
    ('fps_rates', fps_rates_of),
    ('thermal_cap', lambda g: flag(g, 'thermal_cap')),
    ('option_groups', option_groups_of),
    ('local_play', local_play_of),
    ('thread_tuning', thread_tuning_of),
    ('op_mode', op_mode_of),
    ('code', code_of),
    ('ue_malloc', ue_malloc_of),
    ('screen_mode_free', screen_mode_free_of),
    ('screen_mode_handheld', screen_mode_handheld_of),
    ('screen_mode_note', screen_mode_note_of),
    ('firmware_fonts', firmware_fonts_of),
    ('fps_lock', fps_lock_of),
    ('drs_floor', drs_floor_of),
    ('online_play', online_play_of),
]


def row(g):
    return '\t'.join(fn(g) for _, fn in FIELDS)


if __name__ == '__main__':
    for g in sys.argv[1:]:
        r = row(g)
        print(f'# {g}: {len(r.split(chr(9)))} columns, {len(r)} bytes', file=sys.stderr)
        print(r)
