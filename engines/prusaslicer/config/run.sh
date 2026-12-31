#!/bin/sh
# Historical transport test fixture, not part of the upstream object build.
# Only the private binary record goes to stdout.
set -eu
sha256sum -c candidate.sha256 >&2
sha256sum --quiet -c build.sha256 >&2
test "$(sha256sum config-reference)" = "$(cat config-reference.sha256)" || {
    echo 'Unverified config-reference' >&2
    exit 1
}
cat config-reference.sha256 >&2
# Suppress library diagnostics as well as exception text: either may
# contain preset values. Never forward a partial file on failure.
timeout -k 5 60 /config-reference >/dev/null 2>&1 || {
    echo 'Native configuration observation failed or timed out' >&2
    exit 1
}
echo 'Locked observer completed; incompatible MK4S default refused' >&2
cat /tmp/stock.configs
