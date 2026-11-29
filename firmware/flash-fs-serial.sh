#!/bin/bash
#
# Flash filesystem
# ----------------------------------------------------------------------------------------------------------------------
source "$(dirname "$0")/pio-progress.sh"

echo "---- Flash Filesystem (serial) ----"

pio_run --target uploadfs -e wt32-eth01_esptool
result=$?

if [ ${result} -eq 0 ]; then
  echo "---- Flash SUCCESS ----"
  exit 0
else
  echo "---- Flash FAILED ----"
  exit 1
fi
