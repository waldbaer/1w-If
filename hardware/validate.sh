#!/usr/bin/env bash
# Validates the PCB before production; exit code 0 = passed, 1 = failed.
#
# Usage: hardware/validate.sh [--mfr NAME] [--quiet] [extra kct check options ...]
#   --mfr NAME  manufacturer rules for kct (default: jlcpcb)
#   --quiet     print only the summaries, not the full kct report
#   e.g. hardware/validate.sh --errors-only
#
# Checks:
#   1. kicad-tools (https://github.com/rjwalters/kicad-tools) `kct check`:
#      - manufacturer DFM rules (kct's own DRC): 0 errors after the waivers in
#        1w-If.kct-waivers.json (reasons there), no stale waivers
#      - KiCad ERC (kct runs kicad-cli): passed
#      - LVS (kct's own netlist comparison): no copper mismatches, label mismatches only
#        those listed in KNOWN_LVS below (not waivable in kct)
#      kct's own exit code is not used: it is always non-zero here because of the known
#      LVS mismatches and the "Manifest" sub-check, which only applies to `kct export`.
#   2. KiCad DRC with the project rules and schematic parity (kicad-cli):
#      0 violations, 0 unconnected items, 0 parity issues
# Requires: kct (kicad-tools), kicad-cli (KiCad 10), python3
set -euo pipefail

HW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PCB="$HW_DIR/1w-If.kicad_pcb"
MFR="jlcpcb"
QUIET=0
KCT_ARGS=()

# kct LVS mismatches that are known and accepted: kct ignores the "not on board" flag of
# the external LEDs D3/D4 (connected via X3).
# Format: REF.PAD; any other mismatch fails the validation.
KNOWN_LVS="D3.1 D3.2 D4.1 D4.2"

usage() { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'; }

while (($#)); do
    case "$1" in
        --mfr) MFR="${2:?--mfr needs a value}"; shift 2 ;;
        --mfr=*) MFR="${1#--mfr=}"; shift ;;
        --quiet) QUIET=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) KCT_ARGS+=("$1"); shift ;;
    esac
done

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
RESULT=0

echo "== kct check (--mfr $MFR: DFM rules, KiCad ERC, LVS) =="
if ((QUIET)); then
    kct check "$PCB" --mfr "$MFR" --waivers "$HW_DIR/1w-If.kct-waivers.json" \
        -o "$TMP/kct.json" "${KCT_ARGS[@]}" >/dev/null 2>"$TMP/kct.err" || true
else
    kct check "$PCB" --mfr "$MFR" --waivers "$HW_DIR/1w-If.kct-waivers.json" \
        -o "$TMP/kct.json" "${KCT_ARGS[@]}" 2> >(tee "$TMP/kct.err" >&2) || true
    echo
fi
python3 - "$TMP/kct.json" "$TMP/kct.err" "$KNOWN_LVS" <<'EOF' || RESULT=1
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except (ValueError, OSError):
    print("  kct produced no result:")
    print(open(sys.argv[2]).read()[-2000:])
    sys.exit(1)
known = set(sys.argv[3].split())
s, meta = d["summary"], d["meta_checks"]
ok = True
errors = [v for v in d["violations"] if v["severity"] == "error" and not v.get("waived")]
print(f"  DFM: {s['errors']} error(s), {s['warnings']} warning(s), {s['waived']} waived, "
      f"{s['stale_waivers']} stale waiver(s)")
for v in errors[:10]:
    print(f"   - {v['rule_id']}: {v['message']}")
if s["errors"] or s["stale_waivers"]:
    ok = False
erc = meta["erc"]
print(f"  ERC (KiCad): {erc['status']} ({erc['detail']})")
if erc["status"] != "PASSED":
    ok = False
lvs = meta["lvs"]
mism = {f"{m['ref']}.{m['pad']}": m for m in lvs.get("mismatches", [])}
unknown = sorted(set(mism) - known)
copper = lvs.get("copper_mismatches", [])
print(f"  LVS: {len(mism)} label mismatch(es), {len(mism) - len(unknown)} known/accepted, "
      f"{len(copper)} copper mismatch(es)")
for k in unknown[:10]:
    m = mism[k]
    print(f"   - {k}: schematic {m['schematic_net']!r}, board {m['pcb_net']!r}")
if unknown or copper or lvs["status"] not in ("PASSED", "FAILED"):
    ok = False
sys.exit(0 if ok else 1)
EOF

echo "== KiCad DRC (project rules, schematic parity) =="
kicad-cli pcb drc --schematic-parity --severity-error --format json \
    -o "$TMP/drc.json" "$PCB" >/dev/null 2>&1 || true
python3 - "$TMP/drc.json" <<'EOF' || RESULT=1
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except (ValueError, OSError):
    print("  kicad-cli produced no DRC report")
    sys.exit(1)
v, u, p = d["violations"], d["unconnected_items"], d["schematic_parity"]
print(f"  {len(v)} violation(s), {len(u)} unconnected, {len(p)} parity issue(s)")
for item in (v + u + p)[:10]:
    print("   -", item["type"], item["description"])
sys.exit(1 if v or u or p else 0)
EOF

if ((RESULT == 0)); then
    echo "VALIDATION PASSED"
else
    echo "VALIDATION FAILED"
fi
exit "$RESULT"
