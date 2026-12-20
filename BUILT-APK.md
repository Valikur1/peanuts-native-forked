# The 0.2.1 APK CI built — what it is, and how to tell it apart

Written 2026-12-12, after the first green end-to-end run of `.github/workflows/build-apk.yml`
on this branch. Nothing here is downloaded into the workspace: the Actions artifact and the
step logs are served from hosts this build agent cannot reach (`blob.core.windows.net`,
`results-receiver.actions.githubusercontent.com`), so the APK itself was never inspected
locally. What follows is what CI reported about it, through the run's commit comment and its
check run.

## Identity

Two APKs were built from `a452d906`. **Both carry the native packer** — an earlier version of
this note said the push run's was the simulated engine, and that was wrong: `pack_engine`
falls back to `native` on a push, and every APK of both runs ships the same nine native
libraries (the artifacts differ by one byte in size, which no engine swap could do). They are interchangeable; if in doubt check
`unzip -l <apk> 'lib/arm64-v8a/*'` for `libdmsh_xlate.so`, `libpython3.14.so`, `libnxpack.so`,
`libdmsh_spvn.so`, `libdmsh_rwspin.so`, `libunoodle.so`, `libzbicdec.so`, `libcra.so`,
`libSPIRV-Tools-shared.so`.

| | |
|---|---|
| runs | `49042211918` (push), `49043191441` (workflow_dispatch) |
| md5 | `f2b1b4f1ce60e1fce68d1d859451a6f6` / `1b8e9b0d1023a72bd65e5f171fe8c6c8` |
| commit built | `a452d906` (this branch) |
| file in the artifact | `android/app/build/outputs/apk/debug/nxnative-debug.apk` |
| size | 138,465,043 B (132 MB) |
| `classes.dex` md5 | `76ba7b0b26b4b0e4fffe2168f344247e` (b12's is `b457c7867911bdd2c43fdfc24c821467`) |
| `assets/pack/tools.zip` | 96,596,349 B, 2,618 entries, **203** game profiles |
| `assets/pack/python.zip` | 5,655,766 B |
| packer stage | built cold on the runner, then served from the Actions cache |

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

The `native` run also proves the stage **cache** works: its stage step was `skipped` (cache
hit) and `Check the stage` passed on the restored stage, so a rebuild after a source change to
the stage (the cache key hashes those files) costs one cold stage build, not one per run.

Does **not** prove:

* that the native Prepare engine runs on the phone — that needs a build on the device;
* that DQ Monsters builds or plays. It has no `readiness.tsv`; it is listed, not tested
  (RECOVERED-PROFILES.md).

## How to get the APK

From the run page: Actions → `build-apk` → run `49043191441` (or `49042211918`) → **Artifacts**
→ `peanuts-apk`. Both are native-engine APKs of commit `a452d906`; `md5sum` is
`1b8e9b0d1023a72bd65e5f171fe8c6c8` or `f2b1b4f1ce60e1fce68d1d859451a6f6`.

## The 2026-12-13 builds: what the owner confirmed on the phone

Everything in this section was **run on the device** (AYN Odin2, Android 13), not inferred from CI.

| run | commit | md5 | package |
|---|---|---|---|
| `49056599608` | `0529a267` | `34ac0ecf87fef363b698b66ee38906d9` | `dev.nxnative.android.peanutsdev` |
| `49058381187` | `5842e46c` | `9bfa5495c054bc47cf3b9f0b034720c3` | `dev.nxnative.android.peanutsdev` |

Both are 138,431,978 B, 202 profiles, `libnximport.so` present (the real app, `-PnxApp=peanuts`).

Confirmed working on the phone:

* **JUMP FORCE – Deluxe Edition, The Great Ace Attorney Chronicles, Stardew Valley, NEO: The World
  Ends with You** compile and run.
* The **naming convention and pack placement** (`5842e46c`): a game's folder is its title ID, the
  `.nup` inside is the game's name, and `pack` sits beside it —
  `<game folder>/<TITLE ID>/<Name>.nup` + `<game folder>/<TITLE ID>/pack`. "Naming convention is
  proper. Packs are in the folder as well" (owner).

**DRAGON QUEST MONSTERS was dropped** (`2d1de35d`, owner): it builds too slowly on the phone to be
usable. Its container opened (the `uepak.py` key fixes `5627a1ea` and `b77f50d5` work — the 8m26s
stall was a full scan of `main` forced by a list comprehension inside `next()`, not the decryption),
but 26,397 shaders still had to be decoded and translated. The container work stays for the other
IoStore profiles. RECOVERED-PROFILES.md records the drop.

Not yet done: **`main` has none of this.** It is all on `arena/010cba7f-peanuts-native-forked`, and
merging is a separate, deliberate step (owner, 2026-12-13: not yet).
