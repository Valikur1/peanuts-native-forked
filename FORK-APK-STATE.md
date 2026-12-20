# Making a Peanuts Forked APK — the recipe, as it stands

Written 2026-12-13, at the owner's request, after an attempt to hand over a "fork build" that
was actually a `peanutsdev` CI build. This file is the state of the process so it does not have
to be rediscovered.

## The two kinds of build, and how to tell them apart

There are two different APKs, and confusing them has already cost a round trip.

| | CI build | Fork build |
|---|---|---|
| comes from | `.github/workflows/build-apk.yml` | repacking an already-built APK |
| package | `dev.nxnative.android.peanutsdev` (`app_id=dev`) or `...peanuts` (empty) | `dev.nxnative.android.pforked` |
| label | "Peanuts Native" | "Peanuts Forked" |
| signed with | the CI debug key | `google_drive/key/peanuts-forked.p12` |
| installs over | only its own package | only its own package, but it is *the* app |

**The CI build is not the fork build.** A `peanutsdev` APK installs beside the real app; it is
the thing used to test that a change compiles and runs. The fork build is the app the owner
uses, under `dev.nxnative.android.pforked`, signed with the fork key.

Neither installs over the other. `peanutsdev` and `pforked` are separate packages with separate
files folders.

## Why CI cannot make the fork build

The workflow builds one APK with `-PnxApp=peanuts`, optionally `-PnxAppId=<word>`. The word
becomes `dev.nxnative.android.<word>`. It cannot produce `pforked`, because that name is a fork
concept: it is applied *after* the build by byte-patching an existing APK, together with the
label "Peanuts Native" → "Peanuts Forked". So the fork build is always a second, local step.

## The recipe

```
# 1. get the input: a CI APK built with -PnxApp=peanuts (app_id EMPTY)
gh run download <run-id> -n peanuts-apk          # -> nxnative-debug.apk, package ...peanuts

# 2. repackage under the fork package (byte-length-preserving, no apktool)
python3 scripts/package_second_app.py <in.apk> pforked.apk

# 3. align every STORED entry (4 bytes; 4096 for .so)
python3 scripts/apk_align.py pforked.apk pforked-aligned.apk

# 4. strip stale JAR signatures, fix the dex header, sign APK Signature Scheme v2, verify
PYTHONPATH=<cryptography> python3 scripts/fix_dex_and_sign.py \
    pforked-aligned.apk Peanuts-Forked-<ver>.apk google_drive/key

# 5. confirm the certificate is ours
PYTHONPATH=<cryptography> python3 scripts/fix_dex_and_sign.py --verify Peanuts-Forked-<ver>.apk
#   SHA-256 must be E5:5C:E5:41:32:5C:B6:20:94:65:43:42:6E:45:2A:30
#                     22:2C:94:BA:AD:BC:34:4F:6E:DE:58:C9:DB:4B:0C:FC
```

`package_second_app.py` calls `apk_align.py` itself, so step 3 is a belt-and-braces check; if
step 2 already aligned, step 3 is a no-op.

**No Android SDK is needed.** `fix_dex_and_sign.py` is pure Python plus `cryptography`, written
because `apksigner` was never reachable from the build sandbox. It implements the v2 block by
hand, validated once by reproducing `apksigner`'s own content digest byte for byte.

## What breaks, and how it shows

Three separate failure modes have already been hit, all of them in `fix_dex_and_sign.py`'s
territory. They are recorded in `V1.3-BUILD.md` in detail; the short version:

- **"package invalid"** — a STORED entry not 4-byte aligned. Python's `zipfile` does not align.
  The v2 signature still verifies, so this is only caught by the installer.
- **"App not installed as package appears to be invalid"** — a malformed `signed_data`, from a
  missing inner length prefix (the nesting is `lp(lp(algo || lp(digest)))`, not `lp(algo || lp(digest))`).
- **"app not installed"** / signature mismatch — signed with a different key than the installed
  app. Android only updates an app from the same key.

## The key

`google_drive/key/` — `peanuts-forked.p12` (use this one), password `peanutsforked`, alias
`peanuts-forked`. `peanuts-forked.key` and `.crt` are the PEM sources. **Losing it means every
installed copy must be uninstalled before a new build can go on.** `fix_dex_and_sign.py`
regenerates a key if the files are missing from the folder it is pointed at, so always point it
at that exact folder.

This is a test build's key, not a release key.

## Adding games to an existing fork APK without recompiling

A game profile is data. `V1.3-BUILD.md` added two games to v1.2 with no native code compiled:

```
python3 scripts/nx_profile_row.py <IDS...> > rows.tsv
python3 scripts/apk_profile_repack.py <base.apk> repacked.apk rows.tsv
python3 scripts/fix_dex_and_sign.py repacked.apk signed.apk google_drive/key
```

That changes exactly three entries: `assets/kits/index.tsv`, `assets/pack/tools.zip` and
`assets/pack/version.txt`. `classes.dex` is left alone — the game table exists twice and the
asset copy is the safe one to edit. Useful for adding a profile to a tested build, but it cannot
carry native changes, so it is not a substitute for a CI build when C code changes.

## Build log

### v1.4 — four games, 2026-12-13

`Peanuts-Forked-v1.4-4games.apk` — 40,512,449 B (38.6 MB), md5 `621ed9fc3eebc435ed5d6002f21713b5`,
package `dev.nxnative.android.pforked`, certificate
`E5:5C:E5:41:32:5C:B6:20:94:65:43:42:6E:45:2A:30:22:2C:94:BA:AD:BC:34:4F:6E:DE:58:C9:DB:4B:0C:FC` (the fork key, verified out of the v2 block).

**Made by the repack path, not the full recipe above, and that is worth knowing.** The CI APK
that should have been the input (run `49069431484`, `package: dev.nxnative.android.peanuts`) could
not be downloaded: Actions artifacts are served from `blob.core.windows.net`, which the build
sandbox cannot reach. So the base is `google_drive/peanuts-forked-b12.apk`, an existing fork build
of v1.2.

That is safe here only because the change is game *data*: the four profiles are already in the repo,
and `scripts/nx_profile_row.py` was validated by reproducing 8 of b12's own shipped rows byte for
byte before being used. It is **not** a way to ship the C changes on this branch (deswizzle, #2980,
#2982) — those are not in this APK.

| | |
|---|---|
| base | `peanuts-forked-b12.apk` (v1.2, 202 games) |
| added | JUMP FORCE, Great Ace Attorney, Stardew Valley, NEO — 4 rows, 28 tools.zip files |
| games now | 206 in `assets/kits/index.tsv` |
| changed entries | exactly 3: `assets/kits/index.tsv`, `assets/pack/tools.zip`, `assets/pack/version.txt` |
| alignment | 0 misaligned stored entries (4096 for `.so`, 4 for the rest) |
| 11 files already in b12's tools.zip | byte-identical to ours, so "original kept" lost nothing |

**Pending.** This APK does not contain the branch's native work. Shipping that needs the CI APK
itself, which needs either a host that can reach `blob.core.windows.net`, or the artifact moved to
a reachable place (the owner's Drive) after the run.

### v1.4 build 1 was wrong: the stamp

The first v1.4 APK (`621ed9fc…`) is **not usable**. `scripts/apk_profile_repack.py` wrote
`assets/pack/version.txt` as SHA-256 over `index.tsv` + `tools.zip`, but the launcher computes it
as SHA-256 over **`python.zip` + `tools.zip`** (`android/app/build.gradle`, `nxPackAssets`). The
launcher unpacks the packer under that stamp and **reuses an existing folder**, so a stamp that
cannot match makes it keep the old unpack and never read the new `tools.zip`. The four games would
not have appeared, and the failure looks like a shader error rather than a missing game.

This is the same defect class as BUILD-21.md's defect 2, which the repacker still had. Fixed in
`1b7d006dc`. The formula was checked against b21, whose stamp is verified: it ships
`e80c56aea71780fb`, and its own two archives hash to exactly that.

**Always recompute the stamp from the finished APK before shipping:**

```
python3 - <<'PY'
import zipfile, hashlib
z = zipfile.ZipFile('<apk>')
h = hashlib.sha256()
for n in ('python.zip', 'tools.zip'):
    h.update(n.encode()); h.update(z.read('assets/pack/' + n))
print(z.read('assets/pack/version.txt').decode().strip(), h.hexdigest()[:16])
PY
```

The two must be equal.

### b22 — the four games on the b21 base, 2026-12-13

`peanuts-forked-b22.apk` — 100,342,087 B, md5 `a552c20f3982a14372c4b5d7472c07c1`,
Drive `1-lhUAW6GXiw5B5qVPqUL786Jz073SbaQ`. Package `dev.nxnative.android.pforked`, cert
`E5:5C:E5:41…0C:FC` (fork key, RSA verify + fingerprint both checked), stamp
`09edfb9d968a8409` recomputed-verified, 206 games.

Base is **b21**, not b12. Same repack path as v1.4b, one command, three entries changed
(`assets/kits/index.tsv`, `assets/pack/tools.zip`, `assets/pack/version.txt`), 0 misaligned
STORED entries, all 17 `lib/` entries byte-identical to b21. This supersedes v1.4b, which was
the same four games on the much older v1.2 base.

## What b21 actually is, and three corrections

b21 is not "b12 plus games". Comparing the two APKs entry by entry: **all 755 entries are
identical except `assets/pack/tools.zip`** — and `lib/` is *byte-identical* between them
(`libnxhost.so` is the same SHA-256 in both). b12 already carried native libs. The size
difference is `tools.zip` growing 5.1 MB → 64.9 MB, because b21 ships **1,632 `shader_map.tsv`
and `shader_pairs.tsv` tables** (337 MB uncompressed) for 173 games. It is a *data* superset,
not a code superset.

So, corrected:

1. **"b12 is a plain installable app without the native host" — wrong.** b12 is a fork build with
   the full native runtime.
2. **"b21 carries the native work, so it is the better base for code" — wrong.** b21's code is
   the same code as b12's. The base change is worth it for the shader tables, not the code.
3. **"v1.4b lacks the perf fixes" — too broad.** b12/b21's `libnxhost.so` already contains
   `DM_VK_IMG_DEAD` and `DM_VK_TEX_LINGER_FRESH`, i.e. the gates this branch's `vka_dgates.h`
   lists. The deswizzle work, #2980 and #2982 are still absent.

## What the native-libs zips are, and which branch they came from

`native-libs (1|2)`, `native-libs-dev`, `native-libs-dev2` are Gradle intermediates
(`intermediates/{cxx,merged_native_libs,stripped_native_libs}/…/arm64-v8a/`), 7 libs each, not
APK-ready trees. The `stripped_native_libs` copies are what belongs in `lib/arm64-v8a/`;
unstripped `libnxhost.so` is 118 MB against the stripped 15 MB.

`native-libs-dev2.zip` (md5 `32f7e8c698718c6ca8d309fd07e2fc5f`) is **newer than b21 and not a
CI equivalent of this branch.** Evidence it is dev2 @ `0d9aa3276`, not our branch:

- its `.rodata` carries `DM_VK_IMG_GPU_ONCE`, which our branch does not have at all — it exists
  only on `dev2` / `up/dev` (`d6c53de08`);
- its gate set is exactly dev2's `vka_dgates.h` (`IMG_DECL_REMAKE`, `IMG_DEAD`,
  `TEX_LINGER_FRESH`, `IMG_GPU_ONCE`) with **no `DM_VK_B2T_VOLUME`** — i.e. no #2982;
- our branch's four deswizzle commits (`03dd4f436`, `23e41f764`, `93829f60b`, `0cfbb9a35`) are
  in **no** remote branch, and there is no `DM_VK_DESWIZZLE`/band switch in the binary;
- the build timestamp (2026-12-12 20:11) lands two minutes after dev2's tip `7000e5888`.

**These libs are a real, current, optimized build** — clang 19, `-O1` for most of the host and
`-O2` for `vk_android/*.c` per `android/host/CMakeLists.txt`, stripped, RELRO + BIND_NOW, and
every exported function is byte-for-byte the same size as b21's. They are a good runtime. They
are **not** this branch.

The profile schema is identical between dev2 and this branch (`gen_runtime_profile.py` is
unchanged since the common base `8d8214e74`), so a dev2-built host does accept this branch's
shipped `profile.bin` data — a lib swap is possible without a schema rebuild.

### b23 — the first fork build with the native work, 2026-12-13

`Peanuts-Forked-b23.apk` — 138,265,041 B, md5 `23548f00948c2628d8c9bbc91be150a4`, 762 entries.
Drive, split into three parts (the upload limit is 100 MB):

| part | file | size | md5 |
|---|---|---|---|
| 1 | `peanuts-forked-b23.apk.001` (`1xWFDOq9TtqaamXbxBkD9_QEMmeL_vSen`) | 50,000,000 | `0d6ef2c614439ca88b0dd6d5f73cf194` |
| 2 | `peanuts-forked-b23.apk.002` (`18_0x5M1my9jyA1uYZHh4K4spm6vXv3xt`) | 50,000,000 | `ab814c0bed2c0d17ac90625955beb3d0` |
| 3 | `peanuts-forked-b23.apk.003` (`1UQNoUqYp5yS4vu0C6hU5Hm3dZP-4gHlV`) | 38,265,041 | `e119ea3fe659c20f4b5ffbdb03366fcd` |

`cat .001 .002 .003 > Peanuts-Forked-b23.apk` gives the APK: md5
`23548f00948c2628d8c9bbc91be150a4`, 138,265,041 B.

**This is the build the whole exercise was for.** Unlike v1.4b and b22, it is a build from
source (`7a2af361c`, CI run `49073244438`) that was then repackaged and signed — not a repack of
an older APK. The chain:

```
CI APK            138,432,498 B  md5 c91533cfe7efd9a237500e13cc8b464a  package ...peanuts
package_second_app          -> /tmp/pforked-b23.apk
apk_align                   -> 41 stored entries aligned to 4
fix_dex_and_sign            -> Peanuts-Forked-b23.apk  138,265,041 B
```

Exactly three entries differ from the CI APK — `AndroidManifest.xml`, `classes7.dex`,
`resources.arsc`. All 17 `lib/` entries are byte-identical to it.

| | |
|---|---|
| package | `dev.nxnative.android.pforked` (12 occurrences in the manifest, 0 of the old) |
| label | `Peanuts Forked dev` (string[14] of `resources.arsc`, from `Peanuts Native dev`) |
| certificate | `E5:5C:E5:41…0C:FC`, RSA verified out of the v2 block |
| stamp | `ec32cb2905f9cf4d`, recomputed from its own `python.zip` + `tools.zip` — MATCH |
| games | 202 profiles, including all four (JUMP FORCE 11 files, GAA 8, Stardew 8, NEO 12) |
| DQ `01000F1021FB0000` | still dropped |
| `libnxhost.so` | 14,996,704 B, sha256 `4657f0082e612ba2` — **unique to this build** |

`libnxhost.so` is neither b21's (8,810,808 B, `2587f41a…`) nor the `native-libs-dev2` one
(15,034,120 B, `b741f678…`). Its `.rodata` carries **`DM_VK_B2T_VOLUME`** (#2982) and does **not**
carry `DM_VK_IMG_GPU_ONCE` (dev2-only, #2884, not taken). The deswizzle band walk is in by
construction: `0cfbb9a35` is an ancestor of the CI commit and `NVN_BAND_MIN_BYTES` is 512 KiB in
the tree that built it.

### `package_second_app.py` needed two fixes for a multidex CI build

Both found on b23; the script had only ever seen v1.2's single-dex APK.

- **It looked for the package string only in `classes.dex`.** A CI build ships 13 dex files and
  `BuildConfig.APPLICATION_ID` landed in **`classes7.dex`**. It now treats
  `classes.dex`, `classes2.dex` … `classesN.dex` alike and fails if the string is in none of them.
- **It matched the label as `Peanuts Native`.** A CI build is `Peanuts Native dev` (the debug key
  is not the release key). It now matches on the `Peanuts Native` prefix and keeps any suffix:
  `Peanuts Native dev` -> `Peanuts Forked dev`, which is the same 19 bytes, so it stays a byte
  patch and not a resource rebuild.

## Saving the branch: tags, and where each shipped build lives

Every shipped fork build has an annotated tag, pushed to `origin`, so a reset, a recreated
branch or a force-push cannot lose the source tree an APK was built from:

| tag | commit | CI run | `peanuts-apk` artifact |
|---|---|---|---|
| `v2.1` | `1c9fbbc6` | `49112256113` | 230,368,851 B |
| `v2.2` | `617bd0aa` | `49120090130` | 236,757,044 B |
| `v2.3` | `0be7fbea` | `49131089599` | 245,040,762 B |
| `v2.4` | `f90da48d` | `49139779855` | 245,041,210 B |
| `v2.5` | `1ac759a0` | `49186991303` | 245,166,908 B |
| `v2.5-mh-stories-2` | `3142ad23` | not built | — (MH Stories 2 1.6.1) |
| `v2.6` | `3a21028a` | `49282006798` | 245,167,096 B |

Each tag's message names its run and artifact size; `git show v2.5` prints it. The shipped
v2.5 APK's `assets/pack/tools.zip` and `res/raw/peanuts_games.json` are byte-identical to
`v2.5`, so that tag is the tree to rebuild from if the rest is ever in doubt.

`arena/010cba7f-peanuts-native-forked` tracks `origin/arena/010cba7f-peanuts-native-forked`
(`git branch --set-upstream-to`), and the clone is no longer shallow (`git fetch --unshallow`),
so `git status` shows how far the branch is ahead or behind.

Three rules from 2026-12-14, when a branch recreated at `0aa7a8d` held 213 new files but none
of the 312 modified ones and the real v2.5 (`1ac759a0`) was on origin the whole time:

- **Push before ending a session.** Uncommitted work, and untracked notes, are not on origin.
  A stash is a reflog entry, not a backup — it disappears with the clone and does not survive
  a reset that removes its base.
- **Compare before a reset or checkout.** `git fetch origin` and
  `git ls-remote origin refs/heads/arena/010cba7f-peanuts-native-forked` first; if they differ
  from `git rev-parse HEAD`, look at the difference before overwriting anything.
- **Keep the branch protection on GitHub** (Settings > Rules > Rulesets: the branch and `v*`
  tags, no deletion, no force-push). The API token in the sandbox cannot create rulesets
  (403), so that switch is set in the browser.

## Build log

### v2.6 — Monster Hunter Stories 2 1.6.1, 2026-12-14

Run **`49282006798`** @ `3a21028a` — SUCCESS, all 19 steps green. Version `v2.6`,
versionCode `20600000`. The only game change over v2.5: MH Stories 2
(`0100E21011446000`) gains the 1.6.1 build (v786432), ported from PR #2987.

| | |
|---|---|
| CI APK (`nxnative-debug.apk`) | 145,883,620 B, md5 `28e20e303186037263b162909b9015b4` |
| `tools.zip` | 103,449,475 B, 2,705 files, 212 profiles |
| `python.zip` | 5,655,766 B |
| `classes.dex` md5 | `c7eee564e1e3ca2e6e3b41f7872e8aa4` |
| `peanuts-apk` artifact | 245,167,096 B |
| `native-libs` artifact | 99,164,789 B |
| `fork-log` artifact | 1,030 B |

The CI contents check names ten title IDs now (v2.5's nine plus
`0100E21011446000`). MH Stories 2: 8 files in `tools.zip`. Details in
`V2.6-CHANGES.md`.
