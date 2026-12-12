#!/bin/sh
# PEANUTS: post a note about this build to the commit it is building (.github/workflows/build-apk.yml).
#
# Why this exists: the agent that drives these builds reads GitHub through the API, and the API
# will not give it an Actions step log -- those are served from results-receiver.actions
# .githubusercontent.com and blob.core.windows.net, which it cannot reach. A commit comment it
# can read, so a failing (or suspicious) step posts what it saw here, and the build becomes
# diagnosable without anyone opening a browser.
#
# Usage: peanuts/scripts/ci-report.sh <title> [file ...]
#   <title>   first line of the comment
#   [file ...] what to quote, in order; each is fenced and trimmed to the last 80 lines
# Needs GITHUB_SHA and GITHUB_REPOSITORY (both are set on a runner) and gh with a token in
# GH_TOKEN. Outside CI it does nothing and succeeds, so it is harmless when run by hand.
set -e
# NB: this runs as `sh` on the runner, which on Ubuntu is dash: no ${VAR:0:8} (bad
# substitution, and set -e turns that into a silent no-op caller-side), hence the
# cut below.
[ -n "${GITHUB_SHA:-}" ] && [ -n "${GITHUB_REPOSITORY:-}" ] || exit 0
command -v gh >/dev/null 2>&1 || { echo "ci-report: no gh, nothing posted"; exit 0; }
TITLE=${1:?usage: ci-report.sh <title> [file ...]}; shift
OUT=$(mktemp)
{
  echo "$TITLE"
  echo
  echo "commit $(echo "$GITHUB_SHA" | cut -c1-8), run ${GITHUB_RUN_ID:-?}, job ${GITHUB_JOB:-?}"
  for f in "$@"; do
    [ -f "$f" ] || { echo; echo "\`$f\` does not exist"; continue; }
    echo
    echo "\`$f\`, last 80 lines:"
    echo '```'
    tail -80 "$f" | cut -c1-500
    echo '```'
  done
} > "$OUT"
gh api -X POST "repos/${GITHUB_REPOSITORY}/commits/${GITHUB_SHA}/comments" -F "body=@$OUT" > /dev/null \
  || echo "ci-report: could not post the comment (permissions? contents: write is needed)"
rm -f "$OUT"
