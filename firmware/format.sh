#!/bin/bash
#
# Format all firmware sources with clang-format (style: .clang-format)
#
# Usage: format.sh [--check]
#   --check  Only check the formatting: lists the deviations and fails if any file is not formatted.
#
# The CI uses the clang-format version from PyPI given in .github/workflows/platform-io.yml.
# ----------------------------------------------------------------------------------------------------------------------
cd "$(dirname "$0")" || exit 1

if [ "$1" == "--check" ]; then
  echo "---- Check Formatting ($(clang-format --version)) ----"
  clang_format_args=(--dry-run --Werror)
else
  echo "---- Format ($(clang-format --version)) ----"
  clang_format_args=(-i)
fi

find src -type f \( -name '*.cpp' -o -name '*.h' \) -print0 | sort -z | xargs -0 clang-format "${clang_format_args[@]}"
result=$?

if [ ${result} -eq 0 ]; then
  echo "---- Format SUCCESS ----"
else
  echo "---- Format FAILED ----"
fi
exit ${result}
