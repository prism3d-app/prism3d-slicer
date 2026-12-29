#!/bin/sh
# Inside the frozen worker stage, with /work/build as the current directory.
set -eu
mkdir /kit
ninja -t commands browser > /tmp/commands
sed -n '$p' /tmp/commands > /kit/relink.sh
# Review before extracting paths or running a changed Ninja command.
echo '86c5747c7e4f59b02aaa49dac01b9d7842523ed6b0b708d566838a1929a1989e  /kit/relink.sh' | sha256sum -c -

# The pinned command contains plain whitespace-separated paths. Resolve
# relative inputs here, retaining the layout expected by the original link.
awk '{for (i = 1; i <= NF; ++i) if ($i ~ /\.(a|o)$/) print $i}' /kit/relink.sh > /tmp/objects
xargs -d '\n' realpath --relative-to=/ --canonicalize-existing -- < /tmp/objects > /tmp/paths
LC_ALL=C sort -u /tmp/paths > /kit/inputs
test "$(wc -l < /kit/inputs)" -eq 41
cd /
xargs -d '\n' cp --parents --target-directory=/kit -- < /kit/inputs
cp -R --parents work/resources /kit/
cp "/work/build/$1.sha256" /kit/expected.sha256
