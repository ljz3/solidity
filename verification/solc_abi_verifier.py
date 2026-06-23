#!/usr/bin/env python3
"""Spec-backed ABI verifier for the Solidity compiler.

The harness targets compiler behavior, not behavior of generated contracts. It checks
ABI JSON and method identifiers against repository specs and compares standard-JSON,
combined-JSON, and text ABI compiler entry points.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as _dt
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Iterable


SPEC_REFERENCES = [
    "verification/specs/03-compiler-invariants.md",
    "verification/specs/04-oracle-design.md",
    "verification/specs/06-technique-selection-matrix.md",
]

DEFAULT_SEED = 8675309
DEFAULT_TIMEOUT = 20.0

MUTANTS = [
    "uint_alias_not_canonical",
    "address_payable_not_canonical",
    "wrong_selector_hash",
    "omit_event_indexed",
    "standard_json_nonzero_required",
    "combined_json_expected_empty",
]


@dataclasses.dataclass(frozen=True)
class Param:
    name: str
    sol_type: str
    abi_type: str
    indexed: bool | None = None
    components: tuple["Param", ...] = ()

    def abi_json(self, *, include_indexed: bool, mutant: str | None = None) -> dict[str, Any]:
        abi_type = mutated_abi_type(self.sol_type, self.abi_type, mutant)
        item: dict[str, Any] = {"name": self.name, "type": abi_type}
        if self.components:
            item["components"] = [
                component.abi_json(include_indexed=False, mutant=mutant)
                for component in self.components
            ]
        if include_indexed and mutant != "omit_event_indexed":
            item["indexed"] = bool(self.indexed)
        return item


@dataclasses.dataclass(frozen=True)
class AbiEntry:
    kind: str
    name: str | None = None
    inputs: tuple[Param, ...] = ()
    outputs: tuple[Param, ...] = ()
    state_mutability: str | None = None
    anonymous: bool | None = None

    def abi_json(self, *, mutant: str | None = None) -> dict[str, Any]:
        item: dict[str, Any] = {"type": self.kind}
        if self.name is not None:
            item["name"] = self.name
        if self.kind in {"function", "constructor", "event", "error"}:
            item["inputs"] = [
                param.abi_json(include_indexed=self.kind == "event", mutant=mutant)
                for param in self.inputs
            ]
        if self.kind == "function":
            item["outputs"] = [
                param.abi_json(include_indexed=False, mutant=mutant)
                for param in self.outputs
            ]
        if self.state_mutability is not None:
            item["stateMutability"] = self.state_mutability
        if self.kind == "event":
            item["anonymous"] = bool(self.anonymous)
        return item


@dataclasses.dataclass(frozen=True)
class AbiCase:
    name: str
    contract_name: str
    source: str
    entries: tuple[AbiEntry, ...]
    check_metamorphic: bool = True

    def expected_abi(self, *, mutant: str | None = None) -> list[dict[str, Any]]:
        return [entry.abi_json(mutant=mutant) for entry in self.entries]


@dataclasses.dataclass
class CommandResult:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str
    timeout: bool = False


@dataclasses.dataclass
class CaseResult:
    name: str
    passed: bool
    failures: list[str]
    artifacts: dict[str, str]
    commands: list[str]


def mutated_abi_type(sol_type: str, abi_type: str, mutant: str | None) -> str:
    if mutant == "uint_alias_not_canonical" and sol_type == "uint":
        return "uint"
    if mutant == "address_payable_not_canonical" and sol_type == "address payable":
        return "address payable"
    return abi_type


def is_reference_type(sol_type: str) -> bool:
    if sol_type in {"bytes", "string"}:
        return True
    if "[" in sol_type and "]" in sol_type:
        return True
    return False


def function_param_decl(param: Param, *, output: bool = False) -> str:
    location = ""
    if is_reference_type(param.sol_type):
        location = " memory" if output else " calldata"
    return f"{param.sol_type}{location} {param.name}"


def event_or_error_param_decl(param: Param, *, event: bool = False) -> str:
    indexed = " indexed" if event and param.indexed else ""
    return f"{param.sol_type}{indexed} {param.name}"


def normalize_param(param: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {
        "name": param.get("name", ""),
        "type": param.get("type", ""),
    }
    if "indexed" in param:
        normalized["indexed"] = bool(param["indexed"])
    if "components" in param:
        normalized["components"] = [normalize_param(item) for item in param["components"]]
    return normalized


def normalize_entry(entry: dict[str, Any]) -> dict[str, Any]:
    keep: dict[str, Any] = {"type": entry.get("type")}
    for key in ("name", "stateMutability", "anonymous"):
        if key in entry:
            keep[key] = entry[key]
    if "inputs" in entry:
        keep["inputs"] = [normalize_param(param) for param in entry["inputs"]]
    if "outputs" in entry:
        keep["outputs"] = [normalize_param(param) for param in entry["outputs"]]
    return keep


def normalize_abi(abi: Any) -> list[dict[str, Any]]:
    if isinstance(abi, str):
        abi = json.loads(abi)
    if not isinstance(abi, list):
        raise ValueError(f"ABI is not a list: {type(abi).__name__}")
    normalized = [normalize_entry(entry) for entry in abi]
    return sorted(normalized, key=lambda item: json.dumps(item, sort_keys=True))


def signature_type(param: dict[str, Any]) -> str:
    typ = param["type"]
    if typ.startswith("tuple"):
        suffix = typ[len("tuple") :]
        components = ",".join(signature_type(component) for component in param.get("components", []))
        return f"({components}){suffix}"
    return typ


def expected_method_identifiers(expected_abi: list[dict[str, Any]], mutant: str | None) -> dict[str, str]:
    methods: dict[str, str] = {}
    for entry in expected_abi:
        if entry.get("type") != "function":
            continue
        signature = f"{entry['name']}({','.join(signature_type(param) for param in entry.get('inputs', []))})"
        methods[signature] = selector(signature, mutant=mutant)
    return dict(sorted(methods.items()))


def selector(signature: str, *, mutant: str | None = None) -> str:
    if mutant == "wrong_selector_hash":
        return hashlib.sha3_256(signature.encode("utf-8")).hexdigest()[:8]
    return keccak_256(signature.encode("utf-8")).hex()[:8]


def keccak_self_test() -> None:
    vectors = {
        b"": "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470",
        b"baz(uint32,bool)": "cdcd77c0",
        b"bar(bytes3[2])": "fce353f6",
        b"sam(bytes,bool,uint256[])": "a5643bf2",
    }
    for payload, expected in vectors.items():
        actual = keccak_256(payload).hex()
        if len(expected) == 8:
            actual = actual[:8]
        if actual != expected:
            raise RuntimeError(f"Keccak self-test failed for {payload!r}: {actual} != {expected}")


ROTATION_OFFSETS = [
    [0, 36, 3, 41, 18],
    [1, 44, 10, 45, 2],
    [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56],
    [27, 20, 39, 8, 14],
]

ROUND_CONSTANTS = [
    0x0000000000000001,
    0x0000000000008082,
    0x800000000000808A,
    0x8000000080008000,
    0x000000000000808B,
    0x0000000080000001,
    0x8000000080008081,
    0x8000000000008009,
    0x000000000000008A,
    0x0000000000000088,
    0x0000000080008009,
    0x000000008000000A,
    0x000000008000808B,
    0x800000000000008B,
    0x8000000000008089,
    0x8000000000008003,
    0x8000000000008002,
    0x8000000000000080,
    0x000000000000800A,
    0x800000008000000A,
    0x8000000080008081,
    0x8000000000008080,
    0x0000000080000001,
    0x8000000080008008,
]


def rotate_left(value: int, shift: int) -> int:
    shift %= 64
    return ((value << shift) | (value >> (64 - shift))) & 0xFFFFFFFFFFFFFFFF


def keccak_f1600(state: list[int]) -> None:
    for rc in ROUND_CONSTANTS:
        c = [state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20] for x in range(5)]
        d = [c[(x - 1) % 5] ^ rotate_left(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                state[x + 5 * y] ^= d[x]

        b = [0] * 25
        for x in range(5):
            for y in range(5):
                b[y + 5 * ((2 * x + 3 * y) % 5)] = rotate_left(
                    state[x + 5 * y], ROTATION_OFFSETS[x][y]
                )

        for x in range(5):
            for y in range(5):
                state[x + 5 * y] = (
                    b[x + 5 * y] ^ ((~b[((x + 1) % 5) + 5 * y]) & b[((x + 2) % 5) + 5 * y])
                ) & 0xFFFFFFFFFFFFFFFF

        state[0] ^= rc


def keccak_256(data: bytes) -> bytes:
    rate = 136
    state = [0] * 25
    offset = 0
    while offset + rate <= len(data):
        block = data[offset : offset + rate]
        for lane in range(rate // 8):
            state[lane] ^= int.from_bytes(block[lane * 8 : lane * 8 + 8], "little")
        keccak_f1600(state)
        offset += rate

    final = bytearray(rate)
    remainder = data[offset:]
    final[: len(remainder)] = remainder
    final[len(remainder)] ^= 0x01
    final[-1] ^= 0x80
    for lane in range(rate // 8):
        state[lane] ^= int.from_bytes(final[lane * 8 : lane * 8 + 8], "little")
    keccak_f1600(state)

    output = bytearray()
    while len(output) < 32:
        for lane in range(rate // 8):
            output.extend(state[lane].to_bytes(8, "little"))
            if len(output) >= 32:
                break
        if len(output) < 32:
            keccak_f1600(state)
    return bytes(output[:32])


def run_command(
    args: list[str],
    *,
    stdin: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    cwd: Path | None = None,
) -> CommandResult:
    try:
        proc = subprocess.run(
            args,
            input=stdin,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            cwd=str(cwd) if cwd else None,
            check=False,
        )
        return CommandResult(args=args, returncode=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)
    except subprocess.TimeoutExpired as exc:
        return CommandResult(
            args=args,
            returncode=-1,
            stdout=exc.stdout or "",
            stderr=exc.stderr or "",
            timeout=True,
        )


def standard_json_input(source: str, file_name: str) -> dict[str, Any]:
    return {
        "language": "Solidity",
        "sources": {file_name: {"content": source}},
        "settings": {
            "outputSelection": {
                "*": {
                    "*": ["abi", "evm.methodIdentifiers"],
                }
            }
        },
    }


def compile_standard_json(
    solc: Path,
    source: str,
    file_name: str,
    *,
    timeout: float,
) -> tuple[CommandResult, dict[str, Any] | None, str]:
    payload = json.dumps(standard_json_input(source, file_name), sort_keys=True)
    result = run_command([str(solc), "--standard-json"], stdin=payload, timeout=timeout)
    try:
        parsed = json.loads(result.stdout)
        return result, parsed, payload
    except json.JSONDecodeError:
        return result, None, payload


def compile_combined_json(solc: Path, source_path: Path, *, timeout: float) -> tuple[CommandResult, dict[str, Any] | None]:
    result = run_command([str(solc), "--combined-json", "abi", str(source_path)], timeout=timeout)
    try:
        return result, json.loads(result.stdout)
    except json.JSONDecodeError:
        return result, None


def compile_abi_text(solc: Path, source_path: Path, *, timeout: float) -> CommandResult:
    return run_command([str(solc), "--abi", str(source_path)], timeout=timeout)


def extract_standard_contract(
    output: dict[str, Any],
    file_name: str,
    contract_name: str,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    contracts = output.get("contracts", {})
    try:
        contract = contracts[file_name][contract_name]
    except KeyError as exc:
        raise AssertionError(f"standard JSON missing contract {file_name}:{contract_name}") from exc
    return contract.get("abi", []), dict(sorted(contract.get("evm", {}).get("methodIdentifiers", {}).items()))


def extract_combined_abi(output: dict[str, Any], contract_name: str) -> list[dict[str, Any]]:
    contracts = output.get("contracts", {})
    for key, contract in contracts.items():
        if key.endswith(f":{contract_name}") or key == contract_name:
            abi = contract.get("abi", [])
            return json.loads(abi) if isinstance(abi, str) else abi
    raise AssertionError(f"combined JSON missing contract {contract_name}")


def extract_text_abi(stdout: str, contract_name: str) -> list[dict[str, Any]]:
    sections = re.split(r"^=======\s+(.+?)\s+=======\s*$", stdout, flags=re.MULTILINE)
    if len(sections) >= 3:
        for index in range(1, len(sections), 2):
            header = sections[index]
            body = sections[index + 1]
            if not (header.endswith(f":{contract_name}") or header == contract_name):
                continue
            return decode_first_json_array(body)
    return decode_first_json_array(stdout)


def decode_first_json_array(text: str) -> list[dict[str, Any]]:
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "[":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, list):
            return value
    raise AssertionError("could not find ABI JSON array in --abi output")


def severity_errors(output: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not output:
        return []
    return [error for error in output.get("errors", []) if error.get("severity") == "error"]


def command_line(args: Iterable[str]) -> str:
    return " ".join(shell_quote(item) for item in args)


def shell_quote(value: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_./:=@%+-]+", value):
        return value
    return "'" + value.replace("'", "'\"'\"'") + "'"


def compare_json(actual: Any, expected: Any, label: str, failures: list[str]) -> None:
    if actual != expected:
        failures.append(
            f"{label} mismatch\nexpected: {json.dumps(expected, sort_keys=True)}\n"
            f"actual:   {json.dumps(actual, sort_keys=True)}"
        )


def run_case(
    case: AbiCase,
    *,
    solc: Path,
    corpus_dir: Path,
    failure_dir: Path,
    timeout: float,
    mutant: str | None,
) -> CaseResult:
    case_dir = corpus_dir / case.name
    case_dir.mkdir(parents=True, exist_ok=True)
    source_path = case_dir / "input.sol"
    file_name = "input.sol"
    source_path.write_text(case.source, encoding="utf-8")

    expected_abi = normalize_abi(case.expected_abi(mutant=mutant))
    expected_methods = expected_method_identifiers(expected_abi, mutant)

    commands: list[str] = []
    artifacts = {"source": str(source_path)}
    failures: list[str] = []

    std_result, std_output, std_input = compile_standard_json(solc, case.source, file_name, timeout=timeout)
    commands.append(command_line(std_result.args) + f" < {case_dir / 'standard-json-input.json'}")
    (case_dir / "standard-json-input.json").write_text(std_input, encoding="utf-8")
    (case_dir / "standard-json-output.json").write_text(std_result.stdout, encoding="utf-8")
    artifacts["standard_json_input"] = str(case_dir / "standard-json-input.json")
    artifacts["standard_json_output"] = str(case_dir / "standard-json-output.json")

    if std_result.timeout:
        failures.append("standard JSON timed out")
    if std_result.returncode != 0:
        failures.append(f"standard JSON returned non-zero exit code {std_result.returncode}")
    if std_output is None:
        failures.append("standard JSON stdout was not valid JSON")
    elif severity_errors(std_output):
        failures.append("standard JSON reported errors: " + json.dumps(severity_errors(std_output), sort_keys=True))
    else:
        try:
            std_abi, std_methods = extract_standard_contract(std_output, file_name, case.contract_name)
            compare_json(normalize_abi(std_abi), expected_abi, "standard JSON ABI", failures)
            compare_json(dict(sorted(std_methods.items())), expected_methods, "method identifiers", failures)
        except Exception as exc:
            failures.append(f"standard JSON extraction failed: {exc}")

    combined_result, combined_output = compile_combined_json(solc, source_path, timeout=timeout)
    commands.append(command_line(combined_result.args))
    (case_dir / "combined-json-output.json").write_text(combined_result.stdout, encoding="utf-8")
    artifacts["combined_json_output"] = str(case_dir / "combined-json-output.json")
    if combined_result.timeout:
        failures.append("combined JSON timed out")
    if combined_result.returncode != 0:
        failures.append(f"combined JSON returned non-zero exit code {combined_result.returncode}: {combined_result.stderr}")
    if combined_output is None:
        failures.append("combined JSON stdout was not valid JSON")
    else:
        try:
            combined_abi = normalize_abi(extract_combined_abi(combined_output, case.contract_name))
            combined_expected = [] if mutant == "combined_json_expected_empty" else expected_abi
            compare_json(combined_abi, combined_expected, "combined JSON ABI", failures)
        except Exception as exc:
            failures.append(f"combined JSON extraction failed: {exc}")

    abi_result = compile_abi_text(solc, source_path, timeout=timeout)
    commands.append(command_line(abi_result.args))
    (case_dir / "abi-output.txt").write_text(abi_result.stdout, encoding="utf-8")
    artifacts["abi_output"] = str(case_dir / "abi-output.txt")
    if abi_result.timeout:
        failures.append("--abi timed out")
    if abi_result.returncode != 0:
        failures.append(f"--abi returned non-zero exit code {abi_result.returncode}: {abi_result.stderr}")
    else:
        try:
            text_abi = normalize_abi(extract_text_abi(abi_result.stdout, case.contract_name))
            compare_json(text_abi, expected_abi, "--abi text ABI", failures)
        except Exception as exc:
            failures.append(f"--abi extraction failed: {exc}")

    if case.check_metamorphic and mutant is None and not failures:
        variant_source = metamorphic_variant(case.source)
        variant_result, variant_output, _ = compile_standard_json(solc, variant_source, file_name, timeout=timeout)
        commands.append(command_line(variant_result.args) + " < metamorphic-standard-json-input")
        if variant_result.returncode != 0 or variant_output is None or severity_errors(variant_output):
            failures.append("metamorphic standard JSON compilation failed")
        else:
            try:
                variant_abi, variant_methods = extract_standard_contract(
                    variant_output, file_name, case.contract_name
                )
                compare_json(normalize_abi(variant_abi), expected_abi, "metamorphic ABI", failures)
                compare_json(
                    dict(sorted(variant_methods.items())),
                    expected_methods,
                    "metamorphic method identifiers",
                    failures,
                )
            except Exception as exc:
                failures.append(f"metamorphic extraction failed: {exc}")

    if failures:
        persist_failure(case, case_dir, failure_dir, failures, commands)

    return CaseResult(
        name=case.name,
        passed=not failures,
        failures=failures,
        artifacts=artifacts,
        commands=commands,
    )


def persist_failure(
    case: AbiCase,
    case_dir: Path,
    failure_dir: Path,
    failures: list[str],
    commands: list[str],
) -> None:
    target = failure_dir / case.name
    target.mkdir(parents=True, exist_ok=True)
    for path in case_dir.iterdir():
        if path.is_file():
            (target / path.name).write_bytes(path.read_bytes())
    (target / "failures.txt").write_text("\n\n".join(failures), encoding="utf-8")
    (target / "reproduce.sh").write_text("#!/usr/bin/env bash\nset -euo pipefail\n" + "\n".join(commands) + "\n", encoding="utf-8")


def metamorphic_variant(source: str) -> str:
    return (
        "// metamorphic verifier variant: comments and whitespace must not change ABI\n\n"
        + source.replace("interface", "\ninterface", 1).replace("contract", "\ncontract", 1)
        + "\n// end variant\n"
    )


def check_standard_json_error_behavior(
    *,
    solc: Path,
    report_dir: Path,
    timeout: float,
    mutant: str | None,
) -> list[str]:
    source = "// SPDX-License-Identifier: GPL-3.0\npragma solidity >=0.0;\ncontract Broken { function f( public {} }\n"
    result, output, payload = compile_standard_json(solc, source, "broken.sol", timeout=timeout)
    (report_dir / "invalid-standard-json-input.json").write_text(payload, encoding="utf-8")
    (report_dir / "invalid-standard-json-output.json").write_text(result.stdout, encoding="utf-8")

    failures: list[str] = []
    if mutant == "standard_json_nonzero_required":
        if result.returncode == 0:
            failures.append("mutant expected standard JSON syntax errors to return non-zero, but compiler returned 0")
        return failures

    if result.timeout:
        failures.append("invalid standard JSON check timed out")
    if result.returncode != 0:
        failures.append(f"standard JSON syntax-error case returned non-zero exit code {result.returncode}")
    if output is None:
        failures.append("standard JSON syntax-error case did not return JSON")
    elif not severity_errors(output):
        failures.append("standard JSON syntax-error case did not report JSON errors")
    return failures


def fixed_cases() -> list[AbiCase]:
    uint = Param("a", "uint", "uint256")
    int_param = Param("b", "int", "int256")
    payable_address = Param("c", "address payable", "address")
    bool_param = Param("d", "bool", "bool")
    basic_source = """// SPDX-License-Identifier: GPL-3.0
pragma solidity >=0.0;

interface I {
    function f(uint a, int b, address payable c, bool d) external view returns (uint ret, address who);
    function g(bytes32 x, bytes calldata y, string calldata z) external pure;
    event E(uint indexed a, string b, address payable indexed c);
    event Hidden(bytes32 indexed tag) anonymous;
    error Bad(uint code, address payable target);
}
"""
    basic_entries = (
        AbiEntry(
            "function",
            "f",
            inputs=(uint, int_param, payable_address, bool_param),
            outputs=(Param("ret", "uint", "uint256"), Param("who", "address", "address")),
            state_mutability="view",
        ),
        AbiEntry(
            "function",
            "g",
            inputs=(
                Param("x", "bytes32", "bytes32"),
                Param("y", "bytes", "bytes"),
                Param("z", "string", "string"),
            ),
            outputs=(),
            state_mutability="pure",
        ),
        AbiEntry(
            "event",
            "E",
            inputs=(
                Param("a", "uint", "uint256", indexed=True),
                Param("b", "string", "string", indexed=False),
                Param("c", "address payable", "address", indexed=True),
            ),
            anonymous=False,
        ),
        AbiEntry(
            "event",
            "Hidden",
            inputs=(Param("tag", "bytes32", "bytes32", indexed=True),),
            anonymous=True,
        ),
        AbiEntry(
            "error",
            "Bad",
            inputs=(Param("code", "uint", "uint256"), Param("target", "address payable", "address")),
        ),
    )

    struct_t = (
        Param("x", "uint", "uint256"),
        Param("y", "uint", "uint256"),
    )
    struct_s = (
        Param("a", "uint", "uint256"),
        Param("b", "uint[]", "uint256[]"),
        Param("c", "T[]", "tuple[]", components=struct_t),
    )
    lifecycle_source = """// SPDX-License-Identifier: GPL-3.0
pragma solidity >=0.7.5;
pragma abicoder v2;

contract Life {
    struct T { uint x; uint y; }
    struct S { uint a; uint[] b; T[] c; }

    constructor(uint initial) payable { initial; }
    receive() external payable {}
    fallback() external {}

    function f(S memory s, T memory t, uint a) public pure returns (S memory outS, T memory outT, uint outA) {
        return (s, t, a);
    }
}
"""
    lifecycle_entries = (
        AbiEntry("constructor", inputs=(Param("initial", "uint", "uint256"),), state_mutability="payable"),
        AbiEntry("receive", state_mutability="payable"),
        AbiEntry("fallback", state_mutability="nonpayable"),
        AbiEntry(
            "function",
            "f",
            inputs=(
                Param("s", "S", "tuple", components=struct_s),
                Param("t", "T", "tuple", components=struct_t),
                Param("a", "uint", "uint256"),
            ),
            outputs=(
                Param("outS", "S", "tuple", components=struct_s),
                Param("outT", "T", "tuple", components=struct_t),
                Param("outA", "uint", "uint256"),
            ),
            state_mutability="pure",
        ),
    )

    typed_source = """// SPDX-License-Identifier: GPL-3.0
pragma solidity >=0.8.8;

type Wad is uint128;
contract Token {}

interface Typed {
    enum Choice { A, B, C }
    function h(Wad amount, Choice choice, Token token) external returns (Wad ret);
    error TypedError(Wad amount, Choice choice, Token token);
}
"""
    typed_entries = (
        AbiEntry(
            "function",
            "h",
            inputs=(
                Param("amount", "Wad", "uint128"),
                Param("choice", "Choice", "uint8"),
                Param("token", "Token", "address"),
            ),
            outputs=(Param("ret", "Wad", "uint128"),),
            state_mutability="nonpayable",
        ),
        AbiEntry(
            "error",
            "TypedError",
            inputs=(
                Param("amount", "Wad", "uint128"),
                Param("choice", "Choice", "uint8"),
                Param("token", "Token", "address"),
            ),
        ),
    )

    return [
        AbiCase("fixed_basic_interface", "I", basic_source, basic_entries),
        AbiCase("fixed_lifecycle_tuple", "Life", lifecycle_source, lifecycle_entries),
        AbiCase("fixed_custom_types", "Typed", typed_source, typed_entries),
    ]


BASE_TYPES = [
    ("uint", "uint256"),
    ("uint8", "uint8"),
    ("uint32", "uint32"),
    ("uint256", "uint256"),
    ("int", "int256"),
    ("int16", "int16"),
    ("bool", "bool"),
    ("address", "address"),
    ("address payable", "address"),
    ("bytes1", "bytes1"),
    ("bytes32", "bytes32"),
    ("bytes", "bytes"),
    ("string", "string"),
    ("uint[]", "uint256[]"),
    ("bytes32[2]", "bytes32[2]"),
]


def generated_cases(*, seed: int, count: int) -> list[AbiCase]:
    rng = random.Random(seed)
    cases = []
    for index in range(count):
        cases.append(generate_case(rng, index))
    return cases


def random_param(rng: random.Random, name: str, *, event: bool = False) -> Param:
    sol_type, abi_type = rng.choice(BASE_TYPES)
    indexed = rng.choice([False, True]) if event else None
    return Param(name, sol_type, abi_type, indexed=indexed)


def generate_case(rng: random.Random, index: int) -> AbiCase:
    contract_name = f"I{index}"
    lines = [
        "// SPDX-License-Identifier: GPL-3.0",
        "pragma solidity >=0.8.8;",
        "",
        f"interface {contract_name} {{",
    ]
    entries: list[AbiEntry] = []

    for function_index in range(rng.randint(1, 3)):
        params = tuple(random_param(rng, f"p{param_index}") for param_index in range(rng.randint(0, 3)))
        returns = tuple(random_param(rng, f"r{return_index}") for return_index in range(rng.randint(0, 2)))
        state = rng.choice(["nonpayable", "view", "pure", "payable"])
        state_source = "" if state == "nonpayable" else f" {state}"
        input_source = ", ".join(function_param_decl(param) for param in params)
        output_source = ""
        if returns:
            output_source = " returns (" + ", ".join(function_param_decl(param, output=True) for param in returns) + ")"
        name = f"f{function_index}"
        lines.append(f"    function {name}({input_source}) external{state_source}{output_source};")
        entries.append(AbiEntry("function", name, inputs=params, outputs=returns, state_mutability=state))

    for event_index in range(rng.randint(1, 2)):
        params = tuple(random_param(rng, f"e{param_index}", event=True) for param_index in range(rng.randint(0, 3)))
        anonymous = rng.choice([False, True])
        anonymous_source = " anonymous" if anonymous else ""
        name = f"E{event_index}"
        lines.append(
            f"    event {name}({', '.join(event_or_error_param_decl(param, event=True) for param in params)}){anonymous_source};"
        )
        entries.append(AbiEntry("event", name, inputs=params, anonymous=anonymous))

    for error_index in range(rng.randint(1, 2)):
        params = tuple(random_param(rng, f"x{param_index}") for param_index in range(rng.randint(0, 3)))
        name = f"Err{error_index}"
        lines.append(f"    error {name}({', '.join(event_or_error_param_decl(param) for param in params)});")
        entries.append(AbiEntry("error", name, inputs=params))

    lines.append("}")
    lines.append("")
    return AbiCase(f"generated_{index:04d}", contract_name, "\n".join(lines), tuple(entries))


def run_verification(
    *,
    solc: Path,
    mode: str,
    seed: int,
    cases: int | None,
    artifacts: Path,
    timeout: float,
    mutant: str | None = None,
) -> dict[str, Any]:
    if not solc.exists():
        raise FileNotFoundError(f"solc executable not found: {solc}")
    if mutant != "wrong_selector_hash":
        keccak_self_test()

    run_id = _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    if mutant:
        run_id += f"-mutant-{mutant}"
    run_root = artifacts / "runs" / run_id
    corpus_dir = artifacts / "corpora" / run_id
    failure_dir = artifacts / "failures" / run_id
    report_dir = artifacts / "reports"
    for directory in (run_root, corpus_dir, failure_dir, report_dir):
        directory.mkdir(parents=True, exist_ok=True)

    generated_count = cases if cases is not None else (8 if mode == "smoke" else 100)
    selected_cases = fixed_cases() + generated_cases(seed=seed, count=generated_count)

    invalid_failures = check_standard_json_error_behavior(
        solc=solc,
        report_dir=run_root,
        timeout=timeout,
        mutant=mutant,
    )

    case_results = [
        run_case(
            case,
            solc=solc,
            corpus_dir=corpus_dir,
            failure_dir=failure_dir,
            timeout=timeout,
            mutant=mutant,
        )
        for case in selected_cases
    ]

    failures = []
    if invalid_failures:
        failures.append(
            {
                "name": "standard_json_error_behavior",
                "failures": invalid_failures,
                "artifacts": {
                    "input": str(run_root / "invalid-standard-json-input.json"),
                    "output": str(run_root / "invalid-standard-json-output.json"),
                },
            }
        )
    for result in case_results:
        if not result.passed:
            failures.append(dataclasses.asdict(result))

    report = {
        "tool": "solc_abi_verifier",
        "mode": mode,
        "seed": seed,
        "mutant": mutant,
        "solc": str(solc),
        "spec_references": SPEC_REFERENCES,
        "artifacts": {
            "run_root": str(run_root),
            "corpus_dir": str(corpus_dir),
            "failure_dir": str(failure_dir),
        },
        "summary": {
            "total_cases": len(case_results),
            "passed_cases": sum(1 for result in case_results if result.passed),
            "failed_cases": sum(1 for result in case_results if not result.passed),
            "invalid_behavior_failures": len(invalid_failures),
            "total_failures": len(failures),
        },
        "failures": failures,
        "cases": [dataclasses.asdict(result) for result in case_results],
    }

    report_path = report_dir / f"abi-verifier-{run_id}.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    report["report_path"] = str(report_path)
    return report


def run_mutation(
    *,
    solc: Path,
    seed: int,
    artifacts: Path,
    timeout: float,
) -> dict[str, Any]:
    mutation_dir = artifacts / "mutation"
    mutation_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for mutant in MUTANTS:
        report = run_verification(
            solc=solc,
            mode="smoke",
            seed=seed,
            cases=4,
            artifacts=artifacts,
            timeout=timeout,
            mutant=mutant,
        )
        killed = report["summary"]["total_failures"] > 0
        results.append(
            {
                "mutant": mutant,
                "status": "killed" if killed else "survived",
                "failures": report["summary"]["total_failures"],
                "report": report["report_path"],
                "reproduce": command_line(
                    [
                        sys.executable,
                        "verification/solc_abi_verifier.py",
                        "run",
                        "--solc",
                        str(solc),
                        "--mode",
                        "smoke",
                        "--seed",
                        str(seed),
                        "--cases",
                        "4",
                        "--mutant",
                        mutant,
                    ]
                ),
            }
        )

    run_id = _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    summary = {
        "tool": "solc_abi_verifier",
        "seed": seed,
        "solc": str(solc),
        "mutants": results,
        "killed": sum(1 for item in results if item["status"] == "killed"),
        "survived": [item["mutant"] for item in results if item["status"] == "survived"],
    }
    path = mutation_dir / f"mutation-{run_id}.json"
    path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    summary["report_path"] = str(path)
    return summary


def print_run_summary(report: dict[str, Any]) -> None:
    summary = report["summary"]
    print(
        f"mode={report['mode']} seed={report['seed']} cases={summary['total_cases']} "
        f"passed={summary['passed_cases']} failed={summary['failed_cases']} "
        f"total_failures={summary['total_failures']}"
    )
    print(f"report={report['report_path']}")
    if report["failures"]:
        for failure in report["failures"][:5]:
            print(f"FAIL {failure['name']}")
            for item in failure.get("failures", [])[:3]:
                print(f"  {item.splitlines()[0]}")


def print_mutation_summary(summary: dict[str, Any]) -> None:
    print(
        f"mutation seed={summary['seed']} killed={summary['killed']} "
        f"survived={len(summary['survived'])} report={summary['report_path']}"
    )
    for item in summary["mutants"]:
        print(f"{item['status'].upper()} {item['mutant']} failures={item['failures']}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="run ABI verification")
    add_common_args(run_parser)
    run_parser.add_argument("--mode", choices=["smoke", "deep"], default="smoke")
    run_parser.add_argument("--cases", type=int, default=None, help="override generated case count")
    run_parser.add_argument("--mutant", choices=MUTANTS, default=None, help=argparse.SUPPRESS)

    mutation_parser = subparsers.add_parser("mutation", help="run harness-source mutation validation")
    add_common_args(mutation_parser)

    return parser.parse_args(argv)


def add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--solc", type=Path, required=True, help="path to solc executable under test")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--artifacts", type=Path, default=Path("verification/artifacts"))
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    if args.command == "run":
        report = run_verification(
            solc=args.solc,
            mode=args.mode,
            seed=args.seed,
            cases=args.cases,
            artifacts=args.artifacts,
            timeout=args.timeout,
            mutant=args.mutant,
        )
        print_run_summary(report)
        return 0 if report["summary"]["total_failures"] == 0 else 1

    if args.command == "mutation":
        summary = run_mutation(
            solc=args.solc,
            seed=args.seed,
            artifacts=args.artifacts,
            timeout=args.timeout,
        )
        print_mutation_summary(summary)
        return 0 if not summary["survived"] else 1

    raise AssertionError(args.command)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
