#!/bin/bash
source "$(dirname "$0")/pio-progress.sh"

echo "---- Flash Firmware (serial) ----"

pio_run --target upload -e wt32-eth01_esptool
result=$?

if [ ${result} -eq 0 ]; then
  echo "---- Flash SUCCESS ----"
else
  echo "---- Flash FAILED ----"
fi
exit ${result}
