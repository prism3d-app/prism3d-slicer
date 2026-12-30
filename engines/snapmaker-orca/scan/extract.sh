#!/bin/sh
# Operate on the verified Snapmaker tree from the wall/fill build only.
set -eu
cd src/libslic3r
sha256sum -c <<'EOF'
3fb0d68f73b43aef7b253d3515c3f410732eab9139201fc16d1b1256acbbacf0  Fill/FillRectilinear.cpp
b3bbcbd8fbb7a150284094515ce95fab173e5dea48e5ba7d5d63c6091ebed6e8  Fill/FillBase.cpp
271c33c568d364282058c6ede55fde28594f4d000456168863a97ec177ad15fc  Flow.cpp
EOF
# Retain scan conversion, monotonic region chaining and both pattern methods.
# Multi-sweep patterns pull in sparse-infill routing. Fail if called instead.
sed -n '1,2961p;3039p;3039a\{ throw InfillFailedException(); }
3086,3108p;3344,3353p' Fill/FillRectilinear.cpp > Fill/mono.cpp
echo '}' >> Fill/mono.cpp
# Base vtable, Snapmaker top-row ordering, spacing and infill direction.
sed -n '32p;106,411p;539,603p' Fill/FillBase.cpp > ../../base.inc
# Omit only localization of the invalid-spacing error.
sed -n '129,146p' Flow.cpp > ../../spacing-adjust.inc
