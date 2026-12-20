#!/bin/sh
# PEANUTS: the package id of an APK, printed on one line (.github/workflows/build-apk.yml, "Check the
# APK's contents": which app was built, so a report says it rather than "the APK").
#
# The manifest inside an APK is binary XML, but its string pool is UTF-16, so the package name survives
# stripping the NULs. Its own name is in that pool beside the class names it prefixes:
#
#   dev.nxnative.android          dev.nxnative.android.GameActivity ...   (the test app)
#   dev.nxnative.android.pforked  dev.nxnative.android.pforked.Launch ... (b12)
#
# so a name that is a prefix of another *and* has a lone occurrence (no class of its own) is a
# wrapper, and the package is the longest name that is not one.
# Usage: apk-package.sh <apk>     (exits 1, printing nothing, when the manifest cannot be read)
set -e
APK=${1:?usage: apk-package.sh <apk>}
command -v unzip >/dev/null 2>&1 || { echo "apk-package: unzip is not installed" >&2; exit 1; }
LIST=$(unzip -p "$APK" AndroidManifest.xml | tr -d '\000' | grep -ao 'dev[.]nxnative[.]android[.]\?[a-z]*' | sed 's/[.]$//' | sort -u) || true
[ -n "$LIST" ] || { echo "apk-package: $APK's manifest names no dev.nxnative.android package" >&2; exit 1; }
for c in $LIST; do
    n=$(printf '%s\n' "$LIST" | grep -c "^$c")
    printf '%s\t%s\n' "$n" "$c"
done | awk -F'\t' -v list="$LIST" '
    { n[$2] = $1 }
    END {
        # candidates: longest first; a name whose count is 1 is a wrapper only if another name starts with it
        best = ""
        for (c in n) {
            wrap = 0
            for (d in n) if (d != c && index(d, c) == 1 && n[c] == 1) wrap = 1
            if (!wrap && (best == "" || length(c) > length(best) || (length(c) == length(best) && c < best))) best = c
        }
        if (best == "") for (c in n) if (best == "" || length(c) < length(best)) best = c
        print best
    }'
