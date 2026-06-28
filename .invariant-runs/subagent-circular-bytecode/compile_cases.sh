#!/usr/bin/env bash
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SOLC="$ROOT/build-verification/solc/solc"
CASES="$ROOT/.invariant-runs/subagent-circular-bytecode/cases"
OUT="$ROOT/.invariant-runs/subagent-circular-bytecode/out"
SUMMARY="$OUT/summary.tsv"

mkdir -p "$OUT"
printf "case\tstatus\tdiagnostic_or_contracts\n" > "$SUMMARY"

for src in "$CASES"/*.sol; do
    name="$(basename "$src" .sol)"
    stdout="$OUT/$name.combined.json"
    stderr="$OUT/$name.stderr.txt"

    "$SOLC" --combined-json abi,bin,bin-runtime "$src" > "$stdout" 2> "$stderr"
    rc=$?

    if [[ $rc -eq 0 ]]; then
        contracts="$(python3 - "$stdout" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
print(",".join(sorted(data.get("contracts", {}).keys())))
PY
)"
        printf "%s\tOK\t%s\n" "$name" "$contracts" >> "$SUMMARY"
    else
        diag="$(tr '\n' ' ' < "$stderr" | sed 's/[[:space:]][[:space:]]*/ /g; s/^\s*//; s/\s*$//')"
        printf "%s\tERROR\t%s\n" "$name" "$diag" >> "$SUMMARY"
    fi
done

cat "$SUMMARY"
