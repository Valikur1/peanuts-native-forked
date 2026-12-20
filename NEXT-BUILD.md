# The next fork build — what is done, what to push, what comes back

Written 2026-12-13, after b22. The goal: a fork APK carrying this branch's native changes
**and** the four new games.

## Two things turned out to be already true

**1. The four games are already in `nxGames`.** `android/app/gradle.properties` lists 202 title
IDs, and the last four are JUMP FORCE, Great Ace Attorney, Stardew Valley and NEO. Nothing needs
adding. b21 was built from the *same line* with the previous four in those slots:

```
b21 last 4 : 01000A10041EA000 01000F1021FB0000 0100726014352000 01008EE0177A8000
ours last 4: 010036E00FB20000 0100E65002BB8000 0100183010F12000 010043B013C5C000
```

So a build from this branch already ships them, and drops the DQ game (`01000F1021FB0000`) that
is meant to stay dropped. `01000A10041EA000` and the other two are gone from `nxGames` as well.

**2. A repack cannot add a game, so b22 was the wrong shape.** On a bundled build
(`nxKits=bundled`, the default, and what every fork APK has been) the launcher's game list is
`BuildConfig.NX_PROFILES` — a constant compiled into `classes.dex`. `assets/kits/index.tsv` is
only read when `Kits.remote()` is true, which needs `-PnxKits=remote` *and* the releases' key.
`scripts/apk_profile_repack.py` edits that asset, so on a bundled build it changes nothing the
launcher looks at.

b22 and v1.4b only show the four games because they are repacks of an APK that already had them
compiled in. The repack was a no-op dressed up as a feature. It is kept only because it does no
harm; nothing downstream should rely on it.

## What is done

Nine upstream PRs are on this branch, each verified patch-identical to its PR head:

| PR | commit | what |
|---|---|---|
| 2958 | `7351e2b07` + `86cd5558e` | two env scans per compute dispatch |
| 2963 | `f024ae8ca` | mesh shader key formatting |
| 2974 | `9b7553d2e` | reuse the graphics pipeline key |
| 2975 | `98b49d2a4` | O(1) waiter unlink under the scheduler lock |
| 2976 | `e8d8d492d` | launcher picks the game version once |
| 2977 | `b01fd98fc` | skip unrelated writes in texture uploads |
| 2978 | `b55ab5a03` | stop reserving unused command arrays |
| 2979 | `aab0b05a7` | empty GPU waits dropping events |
| 2957 | `cb86f1a71` | overlay bars drawn once per block |

Plus, already there: #2982 and #2980 (`e3a4ba2e4`), and the four deswizzle commits
(`03dd4f436`, `23e41f764`, `93829f60b`, `0cfbb9a35`) which are **patch-identical to open PR
#2886** (`perf/deswizzle-gob-band`). Taking #2886 as a PR would add nothing; it is the same
change. `tbuf-store-core` stays out of scope.

Checks run: `test_env_switches`, `test_vka_memu`, `test_vka_write_region`,
`test_vk_android_enc_ring`, `test_vk_android_oq_flush`, `test_vka_b2t_source` — all pass. Every
touched `.c` outside the host platform layer passes `gcc -fsyntax-only`. The `hle_thread.c`
unlink was additionally verified standalone under ASan+UBSan (2000 rounds × 64 nodes, random
unlink order, link invariants held).

`test_android_rewritekey` still fails on `dm/games/game.py:472`, a PEP 701 f-string that needs
Python 3.12. Upstream has the identical line, and CI pins `python-version: '3.12'`, so it is not
a build blocker — but it does mean the host test makefiles cannot run on a 3.11 box, including
this sandbox. Left alone deliberately rather than diverging from upstream.

## What to push

Push this branch. The workflow's defaults are already right — `mode=all`, `generic_host=true`,
`pack_engine=native`, empty `app_id`, `-PnxKits=bundled` — and `nxGames` already has the four.

```
git push origin arena/010cba7f-peanuts-native-forked
```

Then a run of `.github/workflows/build-apk.yml` on it produces both a
`dev.nxnative.android.peanuts` APK and the `native-libs` artifact.

## What comes back

The **`native-libs` artifact** (`android/app/build/**/*.so`, retention 14 days). That is what
cannot be built here: this sandbox has no NDK and no Android SDK.

Check before trusting it:

- `libnxhost.so` carries **`DM_VK_B2T_VOLUME`** (#2982) — none of the four native-libs zips in
  `google_drive/` do;
- it carries the deswizzle band walk (#2886);
- it does **not** carry `DM_VK_IMG_GPU_ONCE`, which is `dev2`-only (#2884) and not taken;
- the `stripped_native_libs/.../arm64-v8a/` copies are what belongs in `lib/`, not the 118 MB
  unstripped intermediates.

## Then the APK

If the APK itself comes back, it needs only the fork package and the fork key:

```
python3 scripts/package_second_app.py <peanuts.apk> pforked.apk
python3 scripts/fix_dex_and_sign.py pforked.apk Peanuts-Forked-b23.apk google_drive/key
python3 scripts/fix_dex_and_sign.py --verify Peanuts-Forked-b23.apk
```

`package_second_app.py` aligns; the certificate must come back `E5:5C:E5:41…0C:FC`.

If **only the libs** come back, it is a lib swap into b21: replace the 17
`lib/arm64-v8a/*.so`, leave `assets/` untouched, align, sign. Viable because the profile schema
is unchanged since the common base `8d8214e74`, so a host built today still accepts b21's
`profile.bin` data.

**But a lib swap keeps b21's `classes.dex`, so the game list stays b21's** — the DQ game stays
in and the four from `nxGames` stay out. Only a build from source carries the right game list.
That is the whole reason to prefer the APK over the libs.

## The stamp

A CI build gets `assets/pack/version.txt` right on its own. A repack or a swap must not touch
`assets/`, and if it does it must restamp:

```
python3 - <<'PY'
import zipfile, hashlib
z = zipfile.ZipFile('<apk>'); h = hashlib.sha256()
for n in ('python.zip', 'tools.zip'):
    h.update(n.encode()); h.update(z.read('assets/pack/' + n))
print(z.read('assets/pack/version.txt').decode().strip(), h.hexdigest()[:16])
PY
```

The two must be equal.
