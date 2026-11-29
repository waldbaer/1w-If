#!/usr/bin/env bash
# Generates the PCB production files (Gerber, drill, BOM, placement) for a manufacturer.
#
# Usage: hardware/export-production.sh [--mfr NAME] [--ignore-validation] [--force]
#   --mfr NAME           manufacturer (default: jlcpcb); supported: jlcpcb
#   --ignore-validation  run validate.sh and report, but export even if it fails
#   --force              jlcpcb: continue although parts share an LCSC number with different values
#
# First runs hardware/validate.sh (kct DFM rules, KiCad ERC, LVS, KiCad DRC with schematic
# parity); if it fails, nothing is exported unless --ignore-validation is given.
#
# Output: hardware/production/<mfr>/ (created if missing; gitignored)
#
# jlcpcb: runs the kicad-jlcpcb-tools plugin (https://github.com/Bouni/kicad-jlcpcb-tools)
#   headless via scripts/jlcpcb_production.py - same output as its "Generate" button:
#   production/jlcpcb/{GERBER,BOM,CPL}-1w-If.* (upload these), production/jlcpcb/gerber/
#   (the zipped files) and production/jlcpcb/project.db (plugin parts database)
#   Rotation corrections: hardware/jlcpcb-corrections.csv (tracked; replaces the plugin's global
#   corrections.db for this board; deviations from the global defaults are reported)
#   Plugin location: $JLCPCB_TOOLS_DIR, else the newest KiCad 3rd-party plugin install.
# Requires: kicad-cli (KiCad 10), python3 with the pcbnew module, the plugin for jlcpcb
set -euo pipefail

HW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PCB="$HW_DIR/1w-If.kicad_pcb"
NAME="$(basename "$PCB" .kicad_pcb)"
MFR="jlcpcb"
IGNORE_VALIDATION=0
FORCE=()

usage() { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'; }

while (($#)); do
    case "$1" in
        --mfr) MFR="${2:?--mfr needs a value}"; shift 2 ;;
        --mfr=*) MFR="${1#--mfr=}"; shift ;;
        --ignore-validation) IGNORE_VALIDATION=1; shift ;;
        --force) FORCE=(--force); shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
done
MFR="${MFR,,}"

generate_jlcpcb() {
    local plugin="${JLCPCB_TOOLS_DIR:-}"
    if [[ -z "$plugin" ]]; then
        plugin="$(ls -d "$HOME"/.local/share/kicad/*/3rdparty/plugins/com_github_bouni_kicad-jlcpcb-tools \
            2>/dev/null | sort -V | tail -n 1 || true)"
    fi
    if [[ ! -f "$plugin/fabrication.py" ]]; then
        echo "kicad-jlcpcb-tools plugin not found (set JLCPCB_TOOLS_DIR)" >&2
        exit 1
    fi
    echo "kicad-jlcpcb-tools: $plugin (version $(cat "$plugin/VERSION" 2>/dev/null || echo '?'))"

    local out="$HW_DIR/production/jlcpcb"
    mkdir -p "$out/gerber"
    # The plugin zips everything in the gerber folder: remove stale outputs first
    rm -f "$out/gerber/$NAME"-* "$out/"{GERBER,BOM,CPL}-"$NAME".{zip,csv}

    python3 "$HW_DIR/scripts/jlcpcb_production.py" "$PCB" "$plugin" "$out" \
        "$HW_DIR/jlcpcb-corrections.csv" "${FORCE[@]}" \
        2> >(grep -v 'swig/python detected a memory leak\|Debug: Adding duplicate image handler' >&2)
}

case "$MFR" in
    jlcpcb|jlc) ;;
    *) echo "Unsupported manufacturer: $MFR (supported: jlcpcb)" >&2; exit 2 ;;
esac

if ! "$HW_DIR/validate.sh" --quiet --mfr "$MFR"; then
    if ((IGNORE_VALIDATION)); then
        echo "Validation failed - ignored (--ignore-validation)" >&2
    else
        echo "Validation failed - nothing exported (fix the board, waive the finding with a reason," \
             "or pass --ignore-validation)" >&2
        exit 1
    fi
fi

case "$MFR" in
    jlcpcb|jlc) generate_jlcpcb ;;
esac
