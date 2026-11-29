#!/bin/bash
#
# Flash filesystem
# ----------------------------------------------------------------------------------------------------------------------
source "$(dirname "$0")/pio-progress.sh"

echo "---- Flash Filesystem (ota) ----"

pio_run --target uploadfs
result=$?

if [ ${result} -eq 0 ]; then
  echo "---- Flash SUCCESS ----"
  exit 0
else
  echo "---- Flash FAILED ----"
  exit 1
fi
