# Deferred to a later batch

Not built. Reasons here, so the next recon does not re-derive them.

## Base-game (v0) profile PRs — opened 2026-12-13 16:30

All three are the same kind of change: the profile has only the *update* build
rows, and these add the **base game** rows so a cartridge/dump at 1.0 with no
update applied also builds.

| PR | Game | Title ID | We have | PR adds |
|---|---|---|---|---|
| #3089 | Metroid Dread | `010093801237C000` | `v327680` (2.1.0) only, **shipped** | `v0` (1.0.0) |
| #3088 | Bayonetta | `010076F0049A2000` | `v65536` (1.1) only, **shipped** | `v0` (1.0) |
| #3090 | Atelier Ryza DX | `0100199023B2E000` | `v65536` (1.2.0), **not shipped** | `v0` (1.0.0) |

Why #3088 and #3089 matter: both games are in the APK already, but only for the
updated build. A player whose copy is the base game with no update gets no match
and cannot build. #3090 only matters if Atelier Ryza DX is shipped at all.

Size: +22 to +27 lines each, pure profile data (`game.tsv` build rows, README,
`peanuts/kits/games/<id>.tsv`). No engine code.

**Watch for more of these.** This looks like upstream starting to fill in v0 rows
for shipped titles systematically; other games on our list may get the same PR.
A later batch should sweep for all of them at once rather than taking three.

## Perf: nothing to take

As of 2026-12-13 16:40, all 25 tracked perf PRs are still open — `#2886`,
`#2951`-`#2982`, `#2957`-`#2967`, `#3010`, `#3016`, `#3017`, `#3048`, `#3085`.
`#3085` (Unreal 40/45) is already in v2.3. `up/main` has not moved from
`8d8214e7` since 2026-12-12, three recons running.

Re-check when `up/main` moves off `8d8214e7`, or a new perf PR opens.

## GOD EATER 3 (`01001C700873E000`) — PR #1236

Searched 2026-12-13: the title ID appears in **exactly one place upstream** —
PR #1236. Not on `peanuts/release-titles.txt`, not in `dm/games/` on main or
dev, not in this fork's tree.

`01001C700873E000`. Update `v720896`. Bandai Namco's own engine, CRIWARE
movies, NVN, SDK 6.4.2. Modules `main`, `subsdk0`, `sdk`. 5,547 shaders
(4,735 in `main`, 812 in `BNSH` archives inside zlib streams of the `.pk`
files), 4 compute / 5,048 pixel / 495 vertex, all `spirv-val` clean.
Carries `mem_used 0x6000000`: without it the first `SetHeapSize` fails
(`main` + modules + bss are 190 MB against a 64 MB pool) and
`nninitStartup` aborts — the game does not boot at all.

### State: OPEN, **draft**, **CONFLICTING**, untouched since 2026-12-11

Stacked on two open PRs, both also `CONFLICTING`:

| PR | What | Size | State |
|---|---|---|---|
| #1589 | `ssr_pk.py` — a reader for Bandai Namco `.pk`/`.pkh` archives | +140/-6 | open, conflicting |
| #1233 | `ikb_finished` — the game's finished-keyboard profile key | +22/-1 | open, conflicting |

#1234 (name entry) was closed; **#2411 replaced and merged it** 2026-12-09,
so that dependency is satisfied but #1236's body does not say so.

### Why upstream is holding it

Under the 0.2 rules a game PR carries only the game's data. #1236 also
changes shared code: `dm/host/hle_swkbd.c`, `dm/gfx/tools/shader_split.py`,
`dm/games/game.py`, `dm/peanuts/profile/*`. Reviewers (igawa6 11-30,
tapionallanaire 12-07, davdxpx 12-13) all ask for a rebase onto `dev` once
#1589 and #1233 land, so the branch carries only the profile.

Still owed by the author, and only they can supply: **`smoke.tsv`** and a
**mission run with the final 5,547-shader library**. igawa6 asked for a
Share-log run because "the enemy and weapon parts were not checked with it".

### Cost to port into this fork, measured

Neither #1589 nor #1233 applies to our tree (both built on newer dev code):

    #1589: shader_readers.py, shader_split.py, docs/ — does not apply
    #1233: game.py, hle_swkbd.c, profile headers — does not apply

Scope if we did it by hand:
- `ssr_pk.py` is **10 lines**; the real work is `pk_members()` + `is_pk()` +
  `pk_jobs()` = **35 added lines** in `shader_split.py` plus a 2-line registry
  change in `shader_readers.py`. A contained, portable change.
- #1233 threads `ikb_finished` through the profile schema, the runtime
  profile, the const/runtime dump tests and `hle_swkbd.c` — 11 files, ~22
  lines, but touching the generated-profile plumbing we build differently.
- The profile itself is +6,044 lines (mostly `shader_map.tsv`).

### Verdict: not now

Not because the code is hard — the `.pk` reader is genuinely small — but
because nothing here has been run end-to-end by anyone: no smoke route, no
mission log, and the branch is a draft that its own author has not rebased.
Shipping it would be handing over a game nobody has booted past the title
screen.

**Re-check when**: #1589 and #1233 merge, #1236 is rebased to carry only the
profile, and the author supplies `smoke.tsv` + the mission log.

## Raidou Remastered (`01002D601ADBA000`) — from scratch, Unity

No upstream work exists: searched main, dev, every PR (title, body, comments),
every issue, both release lists, and the whole `01002D60…` profile block on
2026-12-13 — **zero hits**. Nothing to take, nothing to wait for. The owner
does not own the game but can pull it; deferred 2026-12-13.

**Engine: Unity** — the good case. 113 of 271 profiles here mention Unity,
shipped versions span 2017.4 through 6000.3, and `unityfs.py` `KNOWN_TREES`
already carries Shader/ComputeShader layouts for 2017.4, 2018.3, 2019.4,
2020.3, 2021.2, 2021.3, 2022.3 and 6000.0. The `shaders: 0` dead end (an
unreadable container needing a device capture first) probably does not apply.

The one likely stop is `no bundle has a Shader type tree of the same hash to
borrow`; the fix is adding the release's tree to `KNOWN_TREES` from
AssetRipper's TreeTypeDumps. Versions must match exactly — the table is keyed
by a hash of the layout.

Plan, toolchain, pipeline and the parts that need the owner's phone are in
**`RAIDOU-NOTES.md`**. Not opening an upstream PR; this would be a fork-only
profile.
