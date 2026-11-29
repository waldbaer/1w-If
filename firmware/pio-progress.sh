#!/bin/bash
#
# Run PlatformIO and show upload progress on a single, overwritten line.
#
# PlatformIO pipes the output of the upload tools: esptool then prints every percentage on a new line, and PlatformIO
# turns the carriage returns of espota into newlines. This filter redraws matching progress lines in place instead.
# Only the progress part of a line is redrawn: PlatformIO runs espota with '--debug', which appends a debug message to
# every progress line ("... 30% 16:33:44 [DEBUG]: Chunk response: '1024'"); a long line would wrap and break the redraw.
#
# Usage (sourced): pio_run <pio arguments...>; returns the exit code of pio.
# ----------------------------------------------------------------------------------------------------------------------

# Progress of esptool ("Writing at 0x00010000... (5 %)" or "Writing at 0x00010000 [===   ]  5.2%")
# and espota ("Uploading: [====    ] 30%", "Uploading: [========] 100% Done...")
PIO_PROGRESS_REGEX='Writing at 0x[0-9a-fA-F]+[^%]*[0-9]+(\.[0-9]+)? ?%\)?|Uploading: \[[= ]*\] [0-9]+%( Done\.\.\.)?'

# Debug messages of espota for every uploaded chunk
PIO_DROP_REGEX='\[DEBUG\]: Chunk response:'

pio_run() {
  # Keep PlatformIO's colors although its output goes through a pipe
  PLATFORMIO_FORCE_ANSI=true pio run "$@" 2>&1 |
    PIO_PROGRESS_REGEX="${PIO_PROGRESS_REGEX}" PIO_DROP_REGEX="${PIO_DROP_REGEX}" awk '
    match($0, ENVIRON["PIO_PROGRESS_REGEX"]) {
      printf "\r\033[K%s", substr($0, RSTART, RLENGTH); fflush(); progress = 1; next
    }
    $0 ~ ENVIRON["PIO_DROP_REGEX"] { next }
    # Lines left empty by the dropped messages still carry color codes
    { plain = $0; gsub(/\033\[[0-9;]*m/, "", plain) }
    progress && plain ~ /^[[:space:]]*$/ { next }
    {
      if (progress) { printf "\n"; progress = 0 }
      print; fflush()
    }
    END { if (progress) printf "\n" }'
  return "${PIPESTATUS[0]}"
}
