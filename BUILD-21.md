# Build 21 — what actually broke, and why it took so long

Build 21 is the first fork build where a game packs on device. This file records the
two defects that made every earlier build fail, because both are invisible from the
outside and both were introduced or inherited by the repacking process.

## Defect 1 — the tools.zip was truncated to tables only

`assets/pack/tools.zip` is not a table bundle. It is the phone-side packer's entire
runtime: `dm/games/game.py`, `dm/gfx/tools/shader_split.py` and the ~100 shader
readers, `dm/tools/`, `dm/peanuts/`, `dm/third_party/ryujinx/`. `PackEngine` unpacks
it to `filesDir/pack/<stamp>/repo` and runs Python from there.

Build 13 rebuilt it from a hand-written loop that gathered only `dm/games/<id>/*.tsv`.
That produced 1,663 entries where build 12 had 833 — more files, but 593 runtime files
deleted. The APK installed, launched, and could not pack anything.

`scripts/make_tools_zip.py` now builds it from `android/app/build.gradle`'s own
`nxPackTools` include/exclude rules, read through `peanuts/scripts/kits.py`, so the
two cannot drift. It refuses to emit an archive without `dm/games/game.py`.

## Defect 2 — assets/pack/version.txt went stale (the expensive one)

`PackEngine.start()`:

```java
version = read("assets/pack/version.txt");
dir = new File(filesDir/pack, version);
if (!dir.isDirectory()) { unzip("pack/tools.zip", ...); }
```

The unpack is cached under that stamp, not the app version. `nxPackAssets` writes it
as SHA-256 over `"python.zip"` + bytes + `"tools.zip"` + bytes, truncated to 16 hex.

Repacking an APK by swapping `assets/pack/tools.zip` and leaving `version.txt` alone
makes the phone keep its old unpack and never read the new archive. **Upstream build 12
already shipped a stale stamp** (had `1e4ec1063921fcf3`, should have been
`36216abf26a09bc2`), so the failure predates this fork. Every later build inherited it.

It presents as a shader error, because the packer running is an old one:

```
cannot compare the dump's shaders with the app's list:
/data/user/0/dev.nxnative.android.pforked/files/pack/<STAMP>/repo/dm/games/<ID>/shader_map.tsv
```

The stamp in that path is the fingerprint of which archive actually ran. Read it first:
if it is not the stamp you computed for the APK you installed, nothing else in the log
means anything.

`scripts/make_tools_zip.py` now prints the stamp a repack must write.

## Why the error text misleads

`splitMatchesProfile` catches every exception into one message:

```java
} catch (IOException | RuntimeException | UnsatisfiedLinkError e) {
    String why = "cannot compare the dump's shaders with the app's list: " + e.getMessage();
```

`NoSuchFileException.getMessage()` is only the path — no "No such file". So a *missing*
`shader_map.tsv` and a *mismatched* one produce the same sentence. A path with no
suffix after it means the file was absent, not different.

## Why 0.2.0 "worked" with zero shader maps

It carries no `dm/games/` directory, so the engine is simulated for it and
`splitMatchesProfile` returns before comparing. It is not evidence that maps are
optional for a real build. Chasing that cost four builds.

## Build 21

- `version.txt` `e80c56aea71780fb`, recomputed and verified against the archive's own bytes
- `tools.zip` 2,231 entries: full runtime + `shader_map.tsv` for 173 of 201 games
- 99,900,899 bytes, one file, original signing key `e55ce541…`

173 is a size limit, not a correctness limit: Google Drive uploads cap at 100 MB and the
28 heaviest maps are 8–25 MB each. All 201 tables are in `dm/games/` in this repository.
