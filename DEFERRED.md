# Deferred to a later batch

Not built. Reasons here, so the next recon does not re-derive them.

## Base-game (v0) profile PRs — opened 2026-12-13 16:30

All three are the same kind of change: the profile has only the *update* build
rows, and these add the **base game** rows so a cartridge/dump at 1.0 with no
update applied also builds.

| PR | Game | Title ID | We have | PR adds |
|---|---|---|---|---|
| #3089 | Metroid Dread | `010093801237C000` | `v0` (1.0.0) + `v327680` (2.1.0), **done in v2.4** | already in |
| #3088 | Bayonetta | `010076F0049A2000` | `v0` (1.0) + `v65536` (1.1), **done in v2.4** | already in |
| #3090 | Atelier Ryza DX | `0100199023B2E000` | `v65536` (1.2.0), **not shipped** | `v0` (1.0.0) |

**#3088 and #3089 were taken in v2.4 (`62cc7d64`); only #3090 is still open and it
matters only if Atelier Ryza DX ships.**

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

## Performance / correctness PRs — seen 2026-12-13, parked by the owner

Read in full, not taken. Logged so a later recon does not re-read them.
None is a game profile: all four change shared host or replay code, so each
one lands in every game at once and none can be scoped to a single title.

### #3091 — Turnip leaks a zero-byte block per queue submission

`ZahakJ`, +98/-2, open, **zero reviews**. Scope: **every game on Turnip**
(Qualcomm's driver is untouched).

Turnip T30 returns a real heap block from `malloc(0)` in `kgsl_queue_submit`
when there is no u_trace data, and never frees it. The replay submits each
frame in parts, so one block is kept per `vkQueueSubmit`:

| Game | subs/frame | fps | blocks/min | heap/min |
|---|---|---|---|---|
| BotW 1.9.0 | 28.1 | 31-43 | ~52,000-72,000 | 1.7-2.4 MiB |
| TotK 1.4.3 | 8.3 | ~54 | ~27,000 | 0.9 MiB |

Measured: ~103,000 extra blocks a minute on dev (+3.4 MiB/min); with the fix
the count stayed at 8 and the live heap was flat. BotW leaks ~100-150 MiB an
hour.

Fix: the replay creates Turnip's device with host allocation callbacks
(`vka_devalloc.h`); zero-size requests get one shared static address whose
free does nothing. Auto-enabled for `driver_id=18` (`[auto] DM_VK_DEV_ALLOC=1`),
`=0` opts out. The author offers to gate it (`dev`'s epoch is 3, #3016/#3017
take 4, so it would be 5) if reviewers prefer.

**Why it is the interesting one.** It is the only open PR that plausibly
relates to the RE5 crash recorded below: a wild-pointer read inside Turnip
after ~703 s / 42,710 frames at ~7.7 submissions a frame is roughly 330,000
leaked blocks, in a heap fragmented by ~10,000 short-lived allocations that
never came back. Not causation, but this is the environment a driver pointer
bug surfaces in.

**The caveat that keeps it parked:** the author says outright that no long
session was run — *"Not checked: a BotW / TotK run with this change (fps and
memory), long sessions, the Qualcomm driver, other Turnip builds, the
standard multi-game set."* The unit test is strong (LeakSanitizer reports
999,999 leaks without the fix), but nobody has played for hours on it. Taking
it means being the long-session tester.

### #3108 — the audio renderer event that stays set

`mintysheep`, +73/-1, open, **zero reviews**.

When a game opens its audio renderer **with effects**, an update that arrives
before the next render is held until that render finishes (a wait added to
fix crackle in Fire Emblem: Three Houses). The event is signalled at the end
of that render, so a sound thread that updates on the event finds it already
set, updates again at once, and is held again — a self-perpetuating loop of
~5 ms updates. Kirby's Dream Buffet: 1,759-2,000 of every 2,000 updates over
1 ms, with the game's `nn::atk2` SoundThread holding a lock the main thread
blocks on. Stalls of 70-500 ms while the **median frame time stays at 33.3 ms**
— invisible to an average.

Fix: `h_ars_Update` clears the renderer event when exactly one render finished
during the wait. `DM_AUDREN_WAIT=0` disables the wait entirely.

Affected games named in the PR: **Fire Emblem: Three Houses** and **Mario Kart
8 Deluxe** (tested); Tomodachi Life, **Super Mario Bros. Wonder** and **Animal
Crossing: New Horizons** (not tested). Mario Kart 8 Deluxe and Wonder are both
in this fork.

Evidence is unusually good — alternating builds, three games, with crackle
listened for: Kirby 2 of 3 runs looped without it and none with it; Three
Houses both runs looped from ~10 s without, neither with; Mario Kart both runs
looped without (2,000 of 2,000 updates), at most 5 with. No crackle returned.

### #3016, #3017 — reporting accuracy only (owner's standing skip)

Both change what the replay *reports*, not what it does; neither moves a frame.
Skipped deliberately. Kept here because #3017 is a real measurement defect on
this owner's exact GPU: on the **Adreno 740**, Turnip T30 reports a 33.11 ns
timestamp period while its timestamps count the 19.2 MHz counter (52.08 ns),
so **every GPU time the replay logs is understated by ~36 %**. Any GPU-time
number quoted from a pre-#3017 log on this hardware is low by about a third.

### Related: "TurnipZ" resolved

A driver named in #3108's testing as `TurnipZ v0.5.0 (Mesa git-052b2a04bc)` is
**`AlexSanz0902/turnip-sd865-z`** — the repo whose Adreno 740 support is
labelled untested upstream. It is what a Peanuts contributor develops against,
so "untested for the 740" undersells it.

## Seen 2026-12-14 (recon after v2.6) — parked, to consider in a future batch

From `RECON-2026-12-14b.md`: `up/dev` `5acca05b` (189 commits past 0.2.1), `up/main`
`a5ff1590` still 0.2.1, 457 open PRs. Nothing taken.

### Performance / correctness — new, all shared runtime, all unreviewed

| PR | author | size | what it does | note |
|---|---|---|---|---|
| #3155 | Filip722 | +154/−105 | 2-D compute dispatch for oversized B2T mirror groups (fixes LEGO Star Wars white/rainbow flood) | off by default, `DM_VK_B2T_GRID=1` to test; on AYN Thor/Adreno 740 it fixes the bug |
| #3134 | TristanAdams03 | +5/−2 | reset push-descriptor cache at pass begin, fixes Qualcomm 512.840 (Adreno 840) | tiny; bisected on AYN Thor with 512.840 |
| #3139 | steinpdh | +260/−14 | resolution scale: blur chains kept at 1x, read through 1x copies (replaces #1093) | mergeable:dirty (conflict) |
| #3126 | g0giberry | +350/−55 | O(log R) virtual-pool run table + replay-thread lookup cache | split from #2454 per review; mergeable clean |
| #3154 (+ #995) | stiben7 | +1711/−20 ; #995 big | Android GL: desktop OpenGL titles on GLES (Digimon Story Cyber Sleuth); window/presenter for EGL/GL titles (Demon Throttle, Balatro) | #3154 depends on #995; both open, #995 has 8 comments |
| #3132 | EctoInkDev | +177/−3 | shadercache.nx NVN shaders read across zlib block boundaries | 46 tests, separate from BioShock profile #3120 |

Best candidates if a perf batch is ever wanted: **#3108** (already logged above —
audio stalls, strong evidence, all 5 named games in our set), **#3134**, **#3155**,
**#3126**. All unreviewed upstream, so "taking it means being the tester" applies.

### Game build rows — open PRs that would upgrade profiles we ship

Our profile lacks the build/feature these add:

| PR | game | what it adds | we have |
|---|---|---|---|
| #3021 | Hollow Knight: Silksong `010013C00E930000` | 1.0.30000b (v720896) | 1.0.30000 only |
| #3019 | Super Mario 3D World + Bowser's Fury `010028600EBDA000` | 1.1.0 (v65536) | 1.2.2 only |
| #3018 | NieR:Automata (ASIA) `0100B8E016F76000` | 1.0.2 (v65536) | 1.0.3 only |
| #2212 | Batman: Arkham Knight `0100ACD0163D0000` | 60 fps frame-limit row (30 or 60 from the limit) | profile yes, fps row no |
| #1948 | Red Dead Redemption `01007820196A6000` | 60 fps through sm_FrameLock + audio_clock own | no fps rows |
| #1171 / #2969 | Pokémon Mystery Dungeon RTDX `01003D200BAA2000` | abort-after-38-min fix (thread stack allocator) + 1.0.2 row | 1.0.0 only |

In-tree but unshipped profiles with open PRs (only matter if the game is ever
shipped): Atelier Ryza DX (#3090), Suikoden I&II (#3070/#1540), Pikmin 4 (#3069),
Celeste 1.3.0.0 (#3020), Skyrim (#1760), Mario + Rabbids Sparks of Hope (#723).

### dev-only changes worth a look if we ever rebase onto dev

`3d9fa91c` (Qualcomm subgroup size), `d6c53de0` (texture cache under pressure),
`9ca398ca` (shaderInt64), `f4c568bc` (DM_VK_BAR_SPLIT), the Running-display series
(`d1048c20`, `16bd84a4`, `47b10e6c`, `9bc12a70`), `509aa453` (Opus audio),
`feb1e091` (hle_uemalloc lockspin). A dev rebase is its own project, not a
release PR.

### Benefit check for OUR fork (asked 2026-12-14)

Which of the deferred items would actually change something for the games this fork
ships, read against the owner's hardware (AYN Odin 2 / Snapdragon 8 Gen 2 / Adreno 740,
Turnip) and the 211-game catalogue.

**Clear benefit — touches games we ship:**

| item | why it benefits us |
|---|---|
| #3108 audio renderer event | 5 named games are all shipped here: MK8 Deluxe, FE: Three Houses, SMB Wonder, Tomodachi Life, ACNH. Strong evidence (alternating runs, Three Houses 2/2 looped without, 0/2 with; MK8D 2000/2000 updates >1 ms without, ≤5 with). General to every game with audio renderer effects. |
| #3091 Turnip zero-byte block leak | Every game on Turnip — the owner's driver. BotW (shipped) leaks ~100–150 MiB/hour, TotK ~0.9 MiB/min. No long session tested by the author; taking it = being the tester. |
| #3021 / #3019 / #3018 / #2969 build rows | Direct matches to shipped games whose profiles lack the build the player may have: Silksong 1.0.30000b, SM3DW+BF 1.1.0, NieR:Automata ASIA 1.0.2, PMD RTDX 1.0.2 (plus #1171's abort-after-38-min fix). Pure profile data; #2969 depends on #3128. |
| #2212 / #1948 | 60 fps rows for Arkham Knight and Red Dead Redemption — both shipped with no fps row today. **But these are per-game profiles, and the owner's handpicked rule says additions only if named.** |

**Conditional / weak for us:**

| item | why not (yet) |
|---|---|
| #3155 B2T mirror 2-D dispatch | Fixes LEGO Star Wars (not ours); the skip is "large texture mirrors", possible for any NVN game with a >4096 texture, but no shipped title is named. Only stage the switch `DM_VK_B2T_GRID=1`? — PR says opt-in, off by default. |
| #3134 Qualcomm 512.840 push-descriptor | Fixes Qualcomm's 512.840 driver (Adreno 840); our device is the Adreno 740 on Turnip (Qualcomm's driver does not even run the app). Only matters if the owner moves to an Adreno 840 phone. |
| #3126 virtual-pool O(log R) | Performance only, no fps claim; one test on BotW (shipped); sparse virtual pools exist in a handful of profiles (4 mention sparse; 3 shipped). Low risk, low expected gain. |
| #3132 shadercache.nx reader | Reader for Blind Squirrel games; none of ours uses shadercache.nx (BioShock Infinite has no shader_files.tsv entry). |
| #3139 blur chains at 1x | Resolution scale > 1x; no shipped profile sets a res scale. |
| #3154 + #995 GL/EGL presenter | Balatro and Digimon Story Cyber Sleuth are in the tree, **unshipped**; only matters if those ship. |
| #3090 Atelier Ryza DX v0 | not shipped. |
| GOD EATER 3 (#1236), Raidou | not in the tree; a new game each, not a benefit to what we ship. |
