# The 0.2.1 APK CI built — what it is, and how to tell it apart

Written 2026-12-12, after the first green end-to-end run of `.github/workflows/build-apk.yml`
on this branch. Nothing here is downloaded into the workspace: the Actions artifact and the
step logs are served from hosts this build agent cannot reach (`blob.core.windows.net`,
`results-receiver.actions.githubusercontent.com`), so the APK itself was never inspected
locally. What follows is what CI reported about it, through the run's commit comment and its
check run.

## Identity

| | |
|---|---|
| workflow run | `49042211918` |
| commit built | `a452d906` (this branch) |
| file | `android/app/build/outputs/apk/debug/nxnative-debug.apk` |
| size | **138,465,043 B** (132 MB) |
| md5 | **`f2b1b4f1ce60e1fce68d1d859451a6f6`** |
| `classes.dex` md5 | `76ba7b0b26b4b0e4fffe2168f344247e` (b12's is `b457c7867911bdd2c43fdfc24c821467`) |
| `assets/pack/tools.zip` | 96,596,349 B, 2,618 entries, **203** game profiles |
| `assets/pack/python.zip` | 5,655,766 B |
| engine | **`fake`** — the APK carries a *simulated* packer, not the native one, because this was a push run (see below) |

The size is not a regression: b12 was 40 MB with 833 `tools.zip` entries, this branch's 203
profiles carry far larger shader tables (b12 carried the same sort of thing for 203 games, but
from an older tree). A GitHub *release asset* would reject it at 100 MB; the Actions artifact
and a Drive upload take it as it is.

## What it proves, and what it does not

Proves:

* the on-device packer **stage builds on a Linux runner** (`peanuts/scripts/ondevice-stage.sh`):
  all nine `lib/*.so` present, and `libdmsh_xlate.so` reports tree `e273373f470b9989`, the same
  digest the checked-in sources give here (`xlate_tree.py --check-lib`);
* the Java source of this branch compiles into a new `classes.dex` — i.e. the `Kits.tables()`
  bundled-tables fallback shipped;
* `tools.zip` carries the **fixed `uepak.py`** (1,069 lines, `class TocKeyless`, five
  `break_ok` uses — b12's is 968 lines with neither), so the DQ Monsters container error
  (`the container is encrypted and no key was given`) can no longer end a build;
* it carries the profiles of the games asked for: NEO `010043B013C5C000` (12 files), GAA
  `010036E00FB20000` (8), Stardew `0100E65002BB8000` (8), JUMP FORCE `0100183010F12000` (11)
  and — added at the owner's instruction in `a452d906` — DQ `01000F1021FB0000` (9).

Does **not** prove:

* that the native Prepare engine runs on the phone. This run used `PACK_ENGINE=fake`. A real
  native APK needs a `workflow_dispatch` run with `pack_engine=native`: the stage is already
  in the Actions cache, so that run is ~10 minutes of gradle, not 30 + 10;
* that DQ Monsters builds or plays. It has no `readiness.tsv`; it is listed, not tested
  (RECOVERED-PROFILES.md).

## How to get the APK

From the run page: Actions → `build-apk` → run `49042211918` → **Artifacts** → `peanuts-apk`.
For a native-engine build, start a new run with *Run workflow*, `mode=all`,
`generic_host=true`, `pack_engine=native`, and take the artifact from that run; its
`Check the APK's contents` comment says which engine it used only indirectly (through the
run's inputs), so read the run's input row too.
