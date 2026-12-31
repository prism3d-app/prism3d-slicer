#!/bin/sh
# Run one vendor release CLI control. Leave raw captures on the runner.
set -eu
[ "$#" -eq 1 ] || exit 2
case "$1" in
    bambu-release) exec sh engines/bambu-studio/run.sh ;;
    snapmaker-release) exec sh engines/snapmaker-orca/run.sh ;;
    elegoo-release) exec sh engines/elegoo-slicer/run.sh ;;
    *) echo 'Unknown engine replay' >&2; exit 2 ;;
esac
