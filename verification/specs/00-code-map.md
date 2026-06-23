# Repository and compiler code map

## Repository shape

- Implementation language: C++ with CMake/Ninja support.
- Main compiler executable: `solc/main.cpp`, linked with `solc/CommandLineInterface.cpp`.
- Public C API surface: `libsolc/libsolc.cpp` and `libsolc/libsolc.h`.
- Frontend parser and scanner: `libsolidity/parsing/`.
- AST, type model, and semantic analysis: `libsolidity/ast/` and `libsolidity/analysis/`.
- Standard JSON compiler interface: `libsolidity/interface/StandardCompiler.cpp`.
- Compiler orchestration and contract artifacts: `libsolidity/interface/CompilerStack.cpp`.
- ABI JSON generation: `libsolidity/interface/ABI.cpp`.
- Legacy EVM code generation: `libsolidity/codegen/`.
- IR/Yul generation and optimization: `libsolidity/codegen/ir/` and `libyul/`.
- SMTChecker/formal components: `libsolidity/formal/` and `libsmtutil/`.

## Build and developer workflow

- Top-level build system: `CMakeLists.txt`.
- Local configure command used for this verification effort:
  `cmake -S . -B build-verification -G Ninja -DTESTS=ON -DSTRICT_Z3_VERSION=OFF`.
- Local build target used by the tool: `solc`.
- Baseline native test target used when practical: `soltest`.

## Tests and fuzzing infrastructure

- Unit/integration test binary: `test/soltest.cpp` plus suites under `test/libsolidity/`,
  `test/libyul/`, `test/libevmasm/`, and related folders.
- Command-line golden tests: `test/cmdlineTests.sh` and `test/cmdlineTests/`.
- Syntax, semantic, ABI JSON, AST JSON, optimizer, and SMTChecker expectation tests live
  under `test/libsolidity/`.
- Existing fuzzing harnesses: `test/tools/afl_fuzzer.cpp` and `test/tools/ossfuzz/`.
- OSS-Fuzz build support: `cmake/toolchains/libfuzzer.cmake`,
  `cmake/toolchains/ossfuzz.cmake`, and `scripts/ci/build_ossfuzz.sh`.

## Documentation and specs

- Compiler interface and CLI behavior: `docs/using-the-compiler.rst`.
- ABI interface, canonical types, selectors, events, errors, and JSON: `docs/abi-spec.rst`.
- Grammar reference: `docs/grammar.rst` and `docs/grammar/*.g4`.
- Import/path behavior: `docs/path-resolution.rst`.
- EVM and compatibility behavior: `docs/using-the-compiler.rst`,
  `docs/*-breaking-changes.rst`, and `docs/bugs*.json`.
- Yul and optimizer specs: `docs/yul.rst` and `docs/internals/optimizer.rst`.
- Storage, memory, calldata, metadata, SMTChecker, and source-map specs under `docs/`.

## Selected source files for first verifier

- `docs/abi-spec.rst` is the source of truth for canonical ABI types, function
  selectors, event metadata, error metadata, and ABI JSON fields.
- `docs/using-the-compiler.rst` is the source of truth for `--standard-json`,
  `outputSelection`, `abi`, `evm.methodIdentifiers`, and standard-JSON exit behavior.
- `libsolidity/interface/ABI.cpp` is the implementation under test for ABI JSON.
- `libsolidity/interface/StandardCompiler.cpp` is the implementation under test for
  standard-JSON artifact emission.
- `solc/CommandLineInterface.cpp` is the implementation under test for CLI ABI output.
