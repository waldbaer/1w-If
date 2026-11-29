#!/bin/bash
#
# Run PlatformIO and show upload progress on a single, overwritten line.
#
# PlatformIO pipes the output of the upload tools: esptool then prints every percentage on a new line, and PlatformIO
# turns the carriage returns of espota into newlines. This filter redraws matching progress lines in place instead.
#
# Usage (sourced): pio_run <pio arguments...>; returns the exit code of pio.
# ----------------------------------------------------------------------------------------------------------------------

# Progress lines of esptool ("Writing at 0x00010000... (5 %)") and espota ("Uploading: [====    ] 30%")
PIO_PROGRESS_REGEX='Writing at 0x[0-9a-fA-F]+\.\.\. \([0-9]+ ?%\)|Uploading: \[[= ]*\] [0-9]+%'

pio_run() {
  # Keep PlatformIO's colors although its output goes through a pipe
  PLATFORMIO_FORCE_ANSI=true pio run "$@" 2>&1 | PIO_PROGRESS_REGEX="${PIO_PROGRESS_REGEX}" awk '
    $0 ~ ENVIRON["PIO_PROGRESS_REGEX"] { printf "\r\033[K%s", $0; fflush(); progress = 1; next }
    progress && /^[[:space:]]*$/ { next }
    {
      if (progress) { printf "\n"; progress = 0 }
      print; fflush()
    }
    END { if (progress) printf "\n" }'
  return "${PIPESTATUS[0]}"
}
