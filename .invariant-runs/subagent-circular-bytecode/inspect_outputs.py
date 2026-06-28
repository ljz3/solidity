#!/usr/bin/env python3
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".invariant-runs/subagent-circular-bytecode/out"


def short_hash(value):
    return hashlib.sha256(bytes.fromhex(value)).hexdigest()[:16] if value else "-"


def summarize_case(path):
    data = json.loads(path.read_text())
    contracts = data.get("contracts", {})
    rows = []
    for name, artifact in sorted(contracts.items()):
        bin_hex = artifact.get("bin", "")
        runtime_hex = artifact.get("bin-runtime", "")
        rows.append(
            {
                "name": name.split(":")[-1],
                "full": name,
                "bin": bin_hex,
                "runtime": runtime_hex,
                "bin_len": len(bin_hex) // 2,
                "runtime_len": len(runtime_hex) // 2,
                "bin_hash": short_hash(bin_hex),
                "runtime_hash": short_hash(runtime_hex),
                "has_link_placeholder": "__" in bin_hex or "__" in runtime_hex,
            }
        )

    print(f"\n{path.stem.replace('.combined', '')}")
    for row in rows:
        print(
            f"  {row['name']}: bin={row['bin_len']} bytes sha256={row['bin_hash']} "
            f"runtime={row['runtime_len']} bytes sha256={row['runtime_hash']} "
            f"placeholder={row['has_link_placeholder']}"
        )

    for outer in rows:
        for inner in rows:
            if outer is inner:
                continue
            contains_bin = bool(inner["bin"]) and inner["bin"] in outer["bin"]
            contains_runtime = bool(inner["runtime"]) and inner["runtime"] in outer["bin"]
            if contains_bin or contains_runtime:
                parts = []
                if contains_bin:
                    parts.append(f"{inner['name']}.bin")
                if contains_runtime:
                    parts.append(f"{inner['name']}.runtime")
                print(f"    {outer['name']}.bin contains {', '.join(parts)}")


for path in sorted(OUT.glob("*.combined.json")):
    try:
        summarize_case(path)
    except json.JSONDecodeError:
        continue
