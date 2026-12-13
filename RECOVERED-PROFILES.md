# Recovered local-only game profiles

Two profiles recovered from the `0.1.11-g3o-fix56` APK. They were never committed to `main`,
`dev` or `upstream/main`, so until now that APK was their only copy. They were lost from the
fork when v1.2 was built.

Both are **bring-up only**: neither has a `readiness.tsv`, so neither was ever brought up
against a test. Do not describe them as working, and do not add them to `nxGames` /
`peanuts/release-titles.txt` without doing that work first.

> **2026-12-12, the owner's decision (supersedes the rule above for DQ Monsters only):**
> `01000F1021FB0000` is in `nxGames` and `peanuts/release-titles.txt` as of 0.2.1, at the owner's
> instruction, so that the Android packer's `tools.zip` carries its profile. The packer reads a
> game's tables from `dm/games/<title ID>/` inside `tools.zip` and from nowhere else
> (`shader_split.py` loads one profile by `DM_GAME`), so a game outside `nxGames` cannot be built on
> the phone whatever else the app has — the DQ build failed at "Finding the shaders" for exactly
> that reason, after the `uepak.py` container fix landed. It ships listed but untested: no
> `readiness.tsv`, no bring-up run. `01008EE0177A8000` is still out (a typo'd duplicate, see below),
> and so are Puyo Puyo Tetris 2 `010038E011940000` and Suikoden I&II `01004BD017080000`.

## Source

| | |
|---|---|
| APK | `PeanutsNative-Forked-0.1.11-g3o-fix56-signed.apk` |
| Size | 117,898,496 B |
| Built | 2026-12-11 09:20 |
| Payload | `assets/pack/tools.zip` → `dm/games/<title ID>/` |
| Split parts | `fix56-signed.zip.001` (`e168e2a92793b8afe7dba84d00af0511`, 52,428,800 B) + `.002` (`5d7685410c825934f39d24dc7c08e0f0`, 48,427,448 B) |
| Joined zip | 100,856,248 B, md5 `f1e14438200bcb99773598d52c72c566` |

Extracted byte-for-byte; nothing was edited. 13 files, 7,062,833 B.

## What was recovered

| Title ID | Game | Files | Bytes |
|---|---|---|---|
| `01000A10041EA000` | The Elder Scrolls V: Skyrim | 5 | 2,577,255 |
| `01000F1021FB0000` | DRAGON QUEST MONSTERS: The Withered World | 8 | 4,485,578 |

### Per-game files

- `01000A10041EA000` — `game.tsv`, `shader_facts.tsv`, `shader_files.tsv`, `shader_map.tsv`, `shader_pairs.tsv`
- `01000F1021FB0000` — `bf_want.tsv`, `game.tsv`, `pso_manifest.tsv`, `pso_pairs.tsv`, `shader_facts.tsv`, `shader_map.tsv`, `shader_map.tsv.conflicts.tsv`, `shader_pairs.tsv`

Both are **data-only**: no `patches.py`, so neither patches the game's code. That matters for
[the build-kit route](#the-build-kit-route) below.

## Why this file exists

A cross-check of every source (`main`, `dev`, `release-titles.txt`, the v1.2 APK and the fix56
APK) gave a union of **271 title IDs** across five presence signatures:

| Signature | Count | Meaning |
|---|---|---|
| main + dev + nxGames + v1.2 + fix56 | 166 | shipped everywhere |
| main + dev only | 61 | in the repo, never shipped |
| main + dev + nxGames + v1.2 | 32 | 0.2.0-era additions |
| **fix56 only** | **10** | 2 kept here, 8 dropped (see below) |
| v1.2 + fix56 | 1 | Diablo II Resurrected |
| dev only | 1 | NEO: The World Ends with You (`010043B013C5C000`) |

Nothing in git could rebuild the lost profiles: the pipeline only packs what `dm/games/` holds,
and they were never there.

## The eight that were dropped

They were recovered and then deliberately removed (owner's decision) — only Skyrim and
DRAGON QUEST MONSTERS were kept. Recorded here so the decision is not mistaken for data loss:

| Title ID | Game |
|---|---|
| `010009400DD38000` | Rune Factory 4 Special (EU/Asia) |
| `01000ED00E39A000` | Rune Factory 4 Special (EU) |
| `010051D00E3A4000` | Rune Factory 4 Special |
| `01002C000B552000` | Taiko no Tatsujin: Drum 'n' Fun! |
| `010038900DFE0000` | What Remains of Edith Finch |
| `010073C01AF34000` | LEGO Horizon Adventures |
| `010093E01CEFE000` | GUNDAM BREAKER 4 |
| `0100726014352000` | Diablo II Resurrected |

All except Diablo II Resurrected are data-only. D2R has a `patches.py` (it patches code) and was
already present in v1.2, so dropping it here loses nothing that ships.

**The fix56 APK remains the only copy of these eight.** It is on Drive as the two split parts
named above. Do not delete them without deciding whether those games are ever wanted back.

## DRAGON QUEST MONSTERS dropped again (owner, 2026-12-13)

`01000F1021FB0000` was added to `nxGames` and `release-titles.txt` at the owner's instruction
in `a452d906`, and removed again at the owner's instruction on 2026-12-13: **it builds too
slowly on the phone to be usable** ("DQ taking too much time on building").

It is not a bug that was left unfixed. The container is password-protected in a way that had
to be worked through first (`uepak.py`'s `find_toc_key`, `5627a1ea` and `b77f50d5`), and once
past that its shaders still had to be decoded with the game's own decoder and then translated —
26,397 of them, the heaviest shader set of any profile here. A build that takes this long is not
one a player will run, whatever its shaders do afterwards.

The profile directory was deleted (8 files, 4,485,578 B); it was data-only, so the build-kit
route below can restore it if it is ever wanted back. Its entry in `peanuts/games.tsv`,
`peanuts/games.json`, `peanuts/release-titles.txt`, `android/app/gradle.properties`' `nxGames`,
the two README game tables and `build-apk.yml`'s game check went with it.

The Unreal container work stays: it is what makes FINAL FANTASY RESONANCE, Hogwarts Legacy,
Pikmin 4, Captain Tsubasa 2 and the other IoStore profiles work.

## The build-kit route

`Kits.java` allows a **data-only** game to be added to an already-built APK with no rebuild
(`addProblem`, line 271: *"its profile has code (patches.py), which comes only with an app update,
never with a build kit"*).

Both recovered profiles qualify. But adding them to v1.2 needs a `kits-index-<version>.tsv`
**signed with the release key**. `keys/` holds only `peanuts-forked.crt`; the private key is not
in this repository. Until it is available, these two profiles are source files only — they are
**not in any APK**.

## Known defect: broken duplicate profile

The fix56 APK also carries `dm/games/01008EE0177A8000/` — a **second** profile for
Doraemon Story of Seasons - Friends of the Great Kingdom. It is not recovered:

- its title ID differs from the real one, `01009B50139A8000`, which is in `main`, `nxGames` and v1.2;
- its `game.tsv` has **no `main=` module hash** in the `build` row, so it could not load a `main` module;
- it therefore could never launch.

Treat `01008EE0177A8000` as a typo'd duplicate of `01009B50139A8000`, not as a missing game.

## What is still not done

- No `readiness.tsv` for either profile — no bring-up, no test run.
- No `README.md` — the repo convention is one per profile. The APK carries none for any game.
- **Neither is in an APK.** Needs either the release signing key (build kit) or an Android NDK
  rebuild (not available in the environment where these were recovered).
- `nxGames` and `peanuts/release-titles.txt` are unchanged: both remain unshipped.
