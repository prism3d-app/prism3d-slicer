#!/bin/sh
# Historical transport test fixture, not part of the upstream object build.
# Only counted plans go to stdout.
set -eu
sha256sum -c candidate.sha256 config-reference.sha256 >&2
sha256sum --quiet -c build.sha256 >&2
grep -Ex '[0-9a-f]{64}  stock-reference' stock-reference.sha256 | sha256sum -c - >&2
timeout -k 5 60 /stock-reference >/dev/null 2>&1 || {
    echo 'Stock reference failed or timed out' >&2
    exit 1
}

# The locked executable succeeds only after checking both MINI refusals.
# Require exactly codes 0–9; never treat a missing accepted plan as refusal.
cd tmp
set -- stock-*.plan
test "$#" = 10
for code in 0 1 2 3 4 5 6 7 8 9; do
    file="stock-$code.plan"
    n=$(wc -c < "$file")
    test "$n" -gt 0 && test "$n" -le 131072 || exit 1
    # Same little-endian length prefix as the private configuration transfer.
    printf '%b' "$(printf '\\0%03o\\0%03o\\0%03o\\0000' "$((n % 256))" "$((n / 256 % 256))" "$((n / 65536))")"
    cat "$file"
done
