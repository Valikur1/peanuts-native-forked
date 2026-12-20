# NEO: The World Ends with You — why the name was wrong and why the rebuild finds no kit

`010043B013C5C000` · your build log says `peanuts-native-0.2.0`, commit `24f42e1b`

## The build you ran is not our fork

```
version    0.2.0 (200000)
build tag  peanuts-native-0.2.0
commit     24f42e1b109d
```

`24f42e1b` is tag **`v0.2.0-1`** on `main`, dated 2026-12-10. Our branch is at
`cbd2358b`, based on `8d8214e7` (0.2.1). `v0.2.0-1` is **not an ancestor** of
either — it is a different line entirely.

Both problems below follow from that one fact.

## Why it named the game instead of the code

**NEO's profile did not exist in the 0.2.0-1 tree.**

```
git cat-file -e 24f42e1b109d:dm/games/010043B013C5C000/game.tsv   → absent
git grep 010043B013C5C000 24f42e1b109d                            → no hits at all
```

The profile was added on 2026-12-11 by PR #2689 (`031ea107`) — **one day after**
`v0.2.0-1` was cut.

With no profile, nothing supplies a code name, so the build falls back to
`BuildRequest.fileName()` (BuildRequest.java:63) — the display name it got from
the `.nup` import: `NEO The World Ends with You`. That produced:

```
game file:   .../NEO The World Ends with You/NEO The World Ends with You.nup
work folder: .../NEO The World Ends with You/010043B013C5C000-work
```

Note the code ID survived inside the *work* folder and the pack
(`.../files/packs/010043B013C5C000`). Only the user-facing folder lost it.

## Why the rebuild said "no build kit"

**`v0.2.0-1` is a `remote`-kits build with a manifest that predates NEO.**

Proof it is remote, from your own log line:

```
build kits: Allow unsigned build kits off; this game uses signed kits
```

`Kits.shareLine` returns `"bundled tables (no build kits)"` when the app is
bundled. It said *signed kits*, so `BuildConfig.NX_KITS == "remote"`.

That makes `Kits.tables()` take the remote path (Kits.java:438):

```java
public static InputStream tables(Context c, String titleId) throws IOException {
    if (!remote()) return c.getAssets().open("pack/tools.zip");   // bundled
    File f = kit(c, titleId);
    if (f == null) throw new FileNotFoundException("no build kit for " + titleId + " on this phone");
    return new FileInputStream(f);
}
```

And NEO is in **none** of that APK's kit tables:

| table | NEO present |
|---|---|
| `assets/kits/manifest.tsv` (198 rows) | **no** |
| `assets/kits/index.tsv` (203 rows) | **no** |
| `assets/kits/history.tsv` | **no** |

So `kit()` returns null → the throw → your card.

The APK's `assets/pack/tools.zip` is **5,116,043 B** — stripped. A full one from
this tree is **95,334,906 B**. (The 11 NEO files sitting in that 5 MB stub are
just the app's own `game.tsv`; the shader tables are not there.)

This is why the 04:31 run worked and 05:10 onward did not: the first run used the
tables packed in the APK, then the second build box
(`/Peanuts Native/bld/010043B013C5C000`) went for a kit and found none.

## Both are fixed on our branch

Our `cbd2358b` carries NEO's profile, byte-identical to the one your APK's stub
was built from:

```
md5(dm/games/010043B013C5C000/game.tsv) == md5(the APK's)  → 6adc20fa15cd35239871598eb52b07c9
```

with `build v196608 / 1.03` and a 4.1 MB `shader_map.tsv`. So on our tree NEO is
a known title with a name and its shader tables.

**But there is a trap.** `scripts/make_tools_zip.py` packs *only* `nxGames`
(that is what produced the 5 MB stub), and NEO is not in `nxGames` — see
`NEO-SHIP.md`. Until it is added, a fork-built APK would hit the exact same
"no build kit" (bundled) or the same missing-manifest (remote) for NEO.
