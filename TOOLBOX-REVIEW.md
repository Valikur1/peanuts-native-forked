# Toolbox review — `PNCD-TOOLBOX-v1.zip` (Drive `1ToWuKnG-5CaqSj7mP2M-y-Dj5k_LqLsr`)

Read 2026-12-12. This closes the biggest gap in [`HANDOFF-REVIEW.md`](HANDOFF-REVIEW.md) §4
("the signing key is gone") **and**, on inspection, turns up a problem with the shipped scanner
build that the handoff itself could not see from the outside.

Everything below was verified by running the toolbox's own tools, not by trusting its README.

---

## 1. The toolbox is genuine and the JDK assumption is now solved

27,133,669 bytes, 14 entries, `testzip()` clean — matches Drive metadata exactly.

| File | Purpose | Verdict |
|---|---|---|
| `debug.keystore` | the signing key | **cert SHA-256 `1e08a903…953`** ✅ |
| `apksigner_33_0_2.jar` | sign + verify | runs, signs, verifies ✅ |
| `apktool.jar` (2.9.3) | decode / rebuild | runs ✅ |
| `align_apk.py` | Python zipaligner | works ✅ |
| `linux-zipalign-33_0_2` | — | knowingly broken (no libc++.so), as documented |
| `uber-apk-signer.jar` | recipe reference | present |
| `build_fixed_apk.sh`, `make_v4/v5/v6_edits.py`, `build_v3.sh`, `abi_compat.c` | **driver-era** D2R-Rakanishu hook work, unrelated to the CASC scanner | see §4 |

### The key is the real one
The README claims cert SHA-256 `1e08a903…`. Two independent checks confirm it:

```
parsed from the JKS bytes   → 1e08a903aef9c3a721510b64ec764d01d3d094eb954161b62544ea8f187b5953
keytool -list -v            → 1E:08:A9:03:…:18:7B:59:53   alias androiddebugkey, RSA 2048
                              valid 2016-10-23 → 2044-03-10, SHA256withRSA
```
The `debug.keystore` **file** hash (`161a0018…`) is not the quoted value — the README quotes the
**certificate** digest, not the keystore file's. Don't mistake one for the other.

### Java: not present, but restorable
The README says "java lives at `/usr/lib/jvm/jdk-11/bin/`" — **there is no JVM in this sandbox**
(`java`, `keytool`, `jarsigner`, Android SDK, `pytest` all absent; `openssl` 3.0.20 is). Restored
with `pip install --target … jdk4py` → **Temurin OpenJDK 25.0.5.1**, and all three jars run on it.
`apksigner` prints a `conscrypt` restricted-method warning, which is cosmetic: the signer gets all
the way to ZIP parsing. (apktool 2.9.3 on JDK 25 is unverified for large trees; JDK 11/17 is the
safe choice if it complains.)

---

## 2. Independent verification of the handoff's numbers — all four reproduce

| Claim in handoff | Re-derived here | |
|---|---|---|
| base APK SHA-256 `18b8ce3c…823fa` | `18b8ce3cf136be79bb17569d5ce039cf3f83670254dac2d3f9331d95bf9823fa` | ✅ |
| `.001` + `.002` = 100,856,248-byte `fix56-combined.zip` | concatenates to exactly that, valid zip, 1 member | ✅ |
| base versionName `0.1.11`, versionCode `101127` | `apktool.yml`: `versionName: 0.1.11`, `versionCode: 101127`, minSdk 31, targetSdk 35 | ✅ |
| package `dev.nxnative.android.peanutsforked` | manifest `package="dev.nxnative.android.peanutsforked"` | ✅ |
| stamp = "first 16 hex of tools.zip" | **the handoff's description is wrong; the build's rule is right** — see §3 | ⚠️ |

### The `version.txt` stamp rule
`android/app/build.gradle` `nxPackAssets` computes
`SHA-256("python.zip" ‖ python.zip ‖ "tools.zip" ‖ tools.zip)[:16]` — the **two** zips, names
included, not just `tools.zip`. Re-implemented and checked against both APKs:

```
FIX56 base 0.1.11     calc=00f70b74baada00d  stored=00f70b74baada00d  MATCH
PeanutsNative 0.2.0   calc=3387dcaa24c95de4  stored=3387dcaa24c95de4  MATCH
```
So `assets/pack/version.txt` **cannot** be used to prove which `tools.zip` shipped — it is a cache
key over both zips. The handoff's "stamped with the first 16 hex of its tools archive SHA-256" is
an incorrect description of the mechanism (harmless for identity, important for anyone who tries to
re-derive or hand-stamp a build).

---

## 3. The real finding: the FIX56 base is *older* than the handoff assumes

The base APK is signed `CN=Android Debug` / `1e08a903…` — i.e. the toolbox key, confirming the
handoff's signer statement. But its embedded `assets/pack/tools.zip` (84,775,799 bytes, 2,317
entries) is a **much older tool tree than this fork's `main`**:

| Probe on the FIX56 `tools.zip` | Result |
|---|---|
| `dm/gfx/tools/shader_split.py` lines | **5,337** (this branch: 5,581) |
| `shader_split.py` vs this branch | **698 changed lines** |
| `casc_jobs`, `casc_shaders`, `SHAD_CHUNK`, `shad_shaders`, `shad_record` | **0 occurrences each** |
| the string `CASC` (any case) anywhere in `dm/gfx/tools/` + `scripts/` | **0 files** |
| `BLTE`, `archive_manifest`, `base_manifest`, `build_key.txt` | **0 hits** — the CASC container format is unknown to this tree |
| `dm/gfx/tools/shader_readers.py` | **absent** (the `ssr_*` module registry does not exist) |
| `ssr_casc.py`, `ssr_d3cpk.py`, `ssr_vc2k.py`, `ssr_bl.py`, `ssr_tiger.py` | **all absent** (0 `ssr_*` modules) |
| games profiled | 73 (this branch: 262) |

**Conclusion: the scanner-only APK that was uploaded does not contain the CASC/SHAD reader.** The
handoff's three "changed payload entries" were `AndroidManifest.xml`, `assets/pack/tools.zip`,
`assets/pack/version.txt` — and the `tools.zip` swap evidently landed on a tree that predates the
`ssr_*` reader architecture and never received `casc.py` / `casc_jobs`. This is the same defect
class as the very problem the release was meant to fix (the g3d build that shipped without the
reader); it appears to have recurred one generation later.

This matters because it is **not externally observable**: the APK verifies, aligns, matches its
recorded hashes, and its zip layout is correct. Only unpacking `assets/pack/tools.zip` shows it.

### The D2R profile did ship, but is 1.0.33.0 and explicitly unproven
`dm/games/0100726014352000/` **is** present in the FIX56 payload — so `HANDOFF-REVIEW.md` §3's
"the D2R profile is absent from this branch" holds for the *branch*, not for the *APK*. Its
`game.tsv` headline says it plainly:

```
# Game profile of Diablo II Resurrected (Switch, update 1.0.33.0 = v2162688)
# PROVISIONAL, LOCAL ONLY, NOT FOR A PULL REQUEST: the values below are the survey's guess
#   (dm/games/profile_guess.py) and none of them has been checked in a run yet. …
#   its 158 shader programs (22 compute, 91 pixel, 43 vertex, in data/hd/shaders/*.bin)
#   are not in shader_map.tsv yet.
shader_groups  /data/=data
```
This is a **1.0.33.0** profile (this branch has no D2R profile at all; PR #1800's is 1.0.34.0), and
its own header says the shader map is incomplete and unrun. Its `shader_map.tsv` has 6,151 data
rows, and `shader_files.tsv` names only `data/00-00000003.data` and `data/00-00000005.data` — i.e.
the handful reachable from the executable, not the ~6,931 the CASC reader is supposed to find.
That is exactly the "5-shader library" failure mode from `README-g3e`.

---

## 4. The toolbox's scripts are from a different, earlier effort

`build_fixed_apk.sh`, `make_v4/v5/v6_edits.py`, `build_v3.sh`, `abi_compat.c` and `build-log.txt`
all target **D2R-Rakanishu 1.0.1** — an Adreno / `linkernsbypass` hook build under
`/home/user/pncd-odin2/…`, not the CASC scanner backport. `build-log.txt` ends with
`D2R-Rakanishu-1.0.1-hookfix.apk` and its own SHA-256. Treat the toolbox as **signing/alignment
infrastructure plus unrelated history**, not as a scanner build kit. Nothing here changes the
signer, which is the part that matters.

Zip-layout rules the README states are worth keeping: store entries with **no data descriptors**,
**UTF-8 name bit only for non-ASCII**, and never re-zip with the `zip` CLI (recompressing
`resources.arsc`/`classes.dex` = install failure).

---

## 5. What is feasible from here — and what is not

**Possible now:** running `apksigner`/`apktool`/`align_apk.py`; unpacking any APK's nested payload;
rebuilding a `tools.zip` and re-stamping `version.txt` with the correct rule; re-signing with
`1e08a903…` so the result installs in place over the user's build.

**Not possible here:** the CASC reader is ~115 new lines plus a `scan_jobs` hook (PR #1798), but it
assumes this branch's `shader_split.py` (5,581 lines) and the `ssr_*` architecture — **neither of
which the FIX56 tree has**. Porting it onto the FIX56 tree means hand-writing the `ssr_casc`
dispatch as well, and that tree cannot be rebuilt faithfully from this checkout.

**Blocked:** the shipped scanner APK is 117,886,031 bytes — **over Arena's 100 MiB (104,857,600 B)
transfer limit**, so it cannot be brought in to verify directly. Its `.idsig` sidecar and metadata
are available; its md5 `bebdb73e…` still matches the handoff.

**The honest recommendation:** rebuilding the scanner on the correct base — upstream `dev` (0.2.1),
where PR #1798 applies cleanly — with the toolbox's key, gives a `versionCode` well above 200003
while keeping `versionName` independent of the release label, and gets the 262-game tree and the
`ssr_*` reader that the CASC port actually needs. A corrected FIX56 patch instead needs the FIX56
tool tree, which is not in Drive.

---

*Documentation only. No APK was rebuilt, signed, installed, or run; no game data touched.*
