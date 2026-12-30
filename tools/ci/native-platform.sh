#!/bin/sh
# Print the native Docker architecture, never a requested cross-build target.
set -eu
refuse() {
    echo 'Expected a matching native Linux amd64 or arm64 runner and Docker daemon.' >&2
    exit 2
}

machine=$(uname -sm) || refuse
case "$machine" in
    'Linux x86_64') arch=amd64 ;;
    'Linux aarch64') arch=arm64 ;;
    *) refuse ;;
esac
[ "$#" -le 1 ] || refuse
[ "${1-$arch}" = "$arch" ] || refuse
daemon=$(docker info --format '{{.OSType}}/{{.Architecture}}') || refuse
case "$arch:$daemon" in
    amd64:linux/x86_64|amd64:linux/amd64|arm64:linux/aarch64|arm64:linux/arm64) ;;
    *) refuse ;;
esac
echo "$arch"
