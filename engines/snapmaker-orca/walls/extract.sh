#!/bin/sh
# From the manufacturer tree already verified by the mesh build. Keep the
# selected classic branches verbatim, not a second implementation of offsets.
set -eu
cd src/libslic3r
sha256sum -c <<'EOF'
fc9ac30a23b86d9ac8ea634fc2cd9c84b32e1d70f83d294d82e751fc8ce828d9  PerimeterGenerator.cpp
271c33c568d364282058c6ede55fde28594f4d000456168863a97ec177ad15fc  Flow.cpp
2bf102273d15d53a246d6858cf52b7724f55a80decabe02fa958a7c87e927d6b  EdgeGrid.cpp
EOF
# No debug PNGs or Print/translation dependencies for Flow's geometric methods.
sed '/^#include <png.h>$/d' EdgeGrid.cpp > ../../grid.cpp
sed -n '14,18p;182,212p' Flow.cpp > ../../flow.inc

extract() { sed -n "$2" PerimeterGenerator.cpp > "../../$1.inc"; }
extract loop '23,27p;33,55p;2554,2563p'
# Non-precise spacing, no thin walls, no spiral mode or gap-fill pass.
extract spacing '1133,1143p;1148p;1175p;1179,1185p'
extract shells '1210p;1216,1221p;1226,1227p;1230,1234p;1253,1272p;1285,1288p;1304,1309p;1318p'
extract collect '1329,1358p'
extract nest '1407,1427p'
# Supported contours only, no fuzzy skin, smaller-width or overhang segments.
extract roles '112,125p'
extract path '217,223p'
