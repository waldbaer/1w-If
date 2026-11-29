#!/bin/bash
source "$(dirname "$0")/pio-progress.sh"

echo "---- Flash Firmware (ota) ----"

pio_run --target upload
result=$?

if [ ${result} -eq 0 ]; then
  echo "---- Flash SUCCESS ----"
else
  echo "---- Flash FAILED ----"
fi
exit ${result}
