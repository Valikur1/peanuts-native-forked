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
