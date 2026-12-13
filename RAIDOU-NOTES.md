# Raidou Remastered — bring-up notes

Notes for adding **Raidou Remastered: The Mystery of the Soulless Army**
(title ID `01002D601ADBA000`) to this fork. Written 2026-12-13. Nothing here
has been run yet; this is a plan, not a record.

## Where it stands

Searched 2026-12-13, before any work started:

| Where | Result |
|---|---|
| This fork's tree | not present |
| `up/main` (`a5ff1590`) | not present |
| `up/dev` (`c149a92a`) | not present |
| `peanuts/release-titles.txt`, both branches | not listed |
| Upstream PRs — title, body, comments | **0** |
| Upstream issues — title, body, comments | **0** |
| Fork's own PRs and issues | **0** |
| Any profile in the `01002D60…` block | **0** on both branches |

There is no upstream work to take and nothing to wait for, unlike GOD EATER 3
(`01001C700873E000`, PR #1236) where at least a draft profile exists. This one
starts from nothing.

The owner does not own the game but can pull it. Deferred by the owner
2026-12-13 to be tackled later.

## The decisive fact: it is Unity

**This is the good case.** 113 of this fork's 271 profiles mention Unity — the
most-trodden path in the codebase. Shipped Unity games here span 2017.4
through 6000.3, including recent, parallel titles:

| Game | Unity |
|---|---|
| Hollow Knight: Silksong | 6000.0.50f1 |
| Tales of Eternia Remastered | 6000.0.66f2 |
| Cult of the Lamb | 2022.3.62f3 |
| FANTASIAN Neo Dimension | 2022.3.30f1 |
| FINAL FANTASY (Pixel Remaster) | 2022.3.30f1 |
| Ace Attorney Investigations Collection | 2022.3.17f1 |
| Melatonin | 2021.3.8f1 |

`dm/gfx/tools/unityfs.py` is a real UnityFS bundle reader, and its
`KNOWN_TREES` (line ~463) already carries Shader and ComputeShader type trees
for 2017.4, 2018.3, 2019.4, 2020.3, 2021.2, 2021.3, 2022.3 and 6000.0.

What that means concretely: the `shaders: 0` dead end described in
`peanuts-docs/development/NEW-GAME.md` (a container format with no reader,
needing a device capture before a table can even be written) **probably does
not apply**. The profile should mostly fall out of the automatic pipeline.

### The one failure mode to expect

`NEW-GAME.md` names exactly one Unity stop:

> `no bundle has a Shader type tree of the same hash to borrow`

That is a Unity release whose stripped files need a layout `KNOWN_TREES` does
not have. The fix is documented and mechanical: take that release's type tree
from AssetRipper's TypeTreeDumps (`StructsDump/release/<version>.dump`), check
it node for node, then check on the game that every Shader object reads to its
exact end and that each blob's entries are all code or parameter entries.

**The version must match precisely**: `KNOWN_TREES` is keyed by a hash of the
type layout, so 6000.0.66f2 working does not mean another 6000.0.x build does.
Budget an afternoon for this case, not a research project.

## What the work needs

None of this can be done from this sandbox: it needs the game's files, a PC
toolchain, and a phone on `adb`. The game's files never enter the repository.

### Tools (once)

- Python 3.14 with `lz4`, `capstone`, `fonttools` (and `backports.zstd` before
  3.14); .NET 10; `spirv-val`; `xcodegen` only if a Mac is involved.
- JDK 17 or 21 (the Gradle wrapper 8.14 does not run on JDK 27), Android SDK
  with `platforms;android-36`, NDK 28.2.13676358, `adb`.
- Put the packer's Python **first on `PATH`**, also for Gradle: a system
  `python3` too old to import `dm/games/game.py` makes `:nxGenericProfiles`
  fail with `SyntaxError: f-string expression part cannot include a backslash`.
- Your own `prod.keys` and firmware.

### The pipeline

1. **The `.nup`** — `nximport_cli` with `probe` first: `probe <base .nsp>`
   prints a `programs` line when the title has more than one program, in which
   case each program is its own game with its own profile.
2. **Survey** — `nup-extract.py`, then
   `build_ipa_from_nsp.py "<dump>" --survey-only`. Read
   `<TITLE ID>_survey/survey.md`: modules and build IDs, SDK, **the Unity
   version**, shader containers, `[RED]` lines. A 32-bit game stops here and
   cannot run. **The Unity version is the single most useful datum** — see the
   table above for whether it is already covered.
3. **Provisional profile + shader split** — on Linux leave `--platform mac`
   out (with it the script stops before the survey). This writes
   `<TITLE ID>_build/profile/<TITLE ID>/game.tsv` with header-only shader
   tables, then stops at a removed iPhone stage, which is expected. Then run
   the split by hand (the script stops before it); the exact command is in
   `NEW-GAME.md` step 3. Its last line counts shaders — the first real
   signal. Zero means a container the split cannot read.
4. **Pack** — `pack_android.py "<Name>.nup" --shader-pkg "<split/pkg>"`, from
   the `.nup` and not the extracted folder. Check the end of the log: every
   shader valid for `spirv-val`, no `[RED]`, and `copying the shader library
   into the pack: <n> of <n> MB` with `n` above 0.
5. **Test app** — `./gradlew apk -PnxApp=peanuts -PnxAppId=peanutstest
   -PnxLabel="Peanuts test" -PnxGames=<TITLE ID> -PnxPackEngine=fake`. It
   installs beside the release app and leaves the release's saves alone.
   **Never install a local build over the release app.**
6. **Device** — push the pack with `push-pack.py`, set Keys, Firmware and the
   game folder in the test app, start the game **from the library** (not an
   `am start` intent: the library's Play writes `PN_BUILD_ID`, without which a
   companion's native module refuses the build). Play ~20 s past the title on
   the system driver and again on Turnip.
7. **Evidence** — the log and its `.digest.txt`, `[vk] driver:`, `PN_BUILD_ID`,
   `[nvn] frame` lines, `CRASH`/`[RED]`; screenshots of both screens; the
   pipeline keys per driver (`vk_pipelines.keys`); the session report.

## What needs the owner's hands

The profile is the easy part. These cannot be delegated, and they are exactly
what is blocking GOD EATER 3 upstream:

- `vk_prewarm.bin` — pipeline keys from **your** phone's runs, one per driver.
- `smoke.tsv` — the save it starts from, the presses that reach play, and the
  frame presented by a given second.
- Frame-rate caps measured per offered cap: median and slowest frame times and
  game speed (`FPS-METHODS.md`).
- The session report, screenshots and both-driver runs.

## For this fork specifically

Upstream would want a pull request against `igawa6/peanuts-native`. **We are
not opening one** — game PRs to upstream are deferred by the owner, the same
standing decision that made `DEFERRED.md`. The profile would live in this fork
only.

That means the checks in `NEW-GAME.md` step 8 (`pr_ready.py`,
`check-publish.sh origin/dev`, the issue form) do not apply. What still
applies:

- `python dm/tools/tests/test_docs.py` — every profile has a note and a row.
- `bash peanuts/scripts/check-profiles.sh`.
- `python dm/tools/tests/test_android_games.py` and the neighbouring
  `test_android_*` files.
- Bump `FORKED-VERSION` and add the profile in the same build, so the CI
  contents check (nine game IDs, ≥200 profiles) covers it.
- The shader tables and `game.tsv` must not be hand-edited after the split:
  their bytes are in the shader library's stamp.

## Two risks worth stating plainly

1. **The Unity version is not in `KNOWN_TREES`.** Well-understood, mechanical
   fix. An afternoon.
2. **It boots but draws wrong, or crashes.** `NEW-GAME.md` says a bring-up
   "can take days". A provisional profile is a guess. This is the scenario
   with no upper bound, and it is why the engine survey comes first.
