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
