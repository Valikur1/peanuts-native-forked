# The fix: put NEO in `nxGames`

`scripts/make_tools_zip.py` packs exactly what `nxGames` names:

```python
def nx_profile_ids():
    """The games this APK runs: gradle.properties' nxGames ..."""
```

NEO is a complete profile on our branch (`build v196608 / 1.03`, 4.1 MB
`shader_map.tsv`, `check-profiles` OK) but it is **not** in `nxGames`, so
`tools.zip` leaves it out — which is precisely the 5 MB stub that has no kit for
it.

## What adding it touches

`release-titles.txt` and `nxGames` are locked together by
`dm/tools/tests/test_android_games.py`, and the README table comes from
`games_catalog.py`, so it is the same four-step edit as GAA / Stardew / JUMP
FORCE:

1. `peanuts/release-titles.txt` — append `010043B013C5C000`
2. `android/app/gradle.properties` — append to `nxGames`
3. `peanuts/games.tsv` — `010043B013C5C000  NEO: The World Ends with You`
4. `python3 peanuts/scripts/games_catalog.py` — rewrites the README table

`nxGames` 201 → 202, README table 200 → 201 cards.

## Two things to decide first

**Readiness.** NEO's `readiness.tsv` is empty — there is no status row. Every
other shipped game has one, and an empty one means "nothing has been confirmed
about this game on this phone". Shipping it advertises a game we have not run.
The honest options are to add a `status bring-up` row like JUMP FORCE has, or to
leave NEO out of the catalog and instead just widen `tools.zip`.

**That second option is the cheap one, and it is what you actually need.** The
only reason the build failed is that NEO's tables were not in the APK. They do
not have to be *shipped* for that — `make_tools_zip.py` takes `--games`:

```
python3 scripts/make_tools_zip.py --games <nxGames + 010043B013C5C000> out.zip
```

That keeps the catalog at 200 games while making NEO buildable. Measured on this
tree: **10 files, +4,615,714 B uncompressed** (+632,051 B in the zip) — 2,267 →
2,277 entries, because NEO's `shader_map.tsv` alone is 4,125,455 B.

## And the frame rate

NEO has no frame-rate rows at all — no `fps_limit`, no `fps_modes`. So it runs at
whatever the game asks for, and the launcher's 90/120 choices are all offered.
Nothing in the profile says any of those were reviewed.

Stardew's `fps_modes` restriction is the precedent for a reviewed list. NEO has
not been measured, so the honest state is "unrestricted, unreviewed" — same as
most of the other 200. I would not invent a list for it.
