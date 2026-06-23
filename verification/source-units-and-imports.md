# Source Unit And Import Invariants

These invariants cover Solidity source-file pragmas, SPDX comments, imports, virtual filesystem names, path resolution, remapping, and CLI path normalization.

## Definitions

- A source unit name `SUN` is the compiler's virtual filesystem identifier for a source unit.
- An import path `IP` is the string written in an import statement.
- `VFS` maps source unit names to source contents.
- `resolve(importerSUN, IP)` is the source unit name produced by Solidity import resolution before any import callback loads content.
- `HFL` is the command-line Host Filesystem Loader import callback.
- A path segment is a non-empty part of a path bounded by forward slashes or string boundaries.

### INV-SRC-001 - SPDX Recognition And Metadata Inclusion

- Formal statement: A source-level comment `// SPDX-License-Identifier: X` is recognized by the compiler anywhere at file level, and the compiler includes the supplied string `X` in bytecode metadata without validating that `X` is in the SPDX license list.
- Interpretation: The SPDX comment is metadata-bearing, not a compiler-enforced license validation.
- Preconditions/scope: The docs recommend placing the comment at the top of each source file.
- Citations: `docs/layout-of-source-files.rst` section "SPDX License Identifier", lines 13-43.

### INV-SRC-002 - Pragma File Locality

- Formal statement: A pragma directive affects only the source file containing it. If file `A` imports file `B`, pragmas in `B` do not automatically apply to `A`.
- Interpretation: Project-wide pragma policy requires declaring pragmas in each file.
- Preconditions/scope: Applies to Solidity `pragma` directives generally.
- Citations: `docs/layout-of-source-files.rst` section "Pragmas", lines 50-58.

### INV-SRC-003 - Version Pragma Check

- Formal statement: A Solidity version pragma constrains acceptable compiler versions; compilation succeeds only if the compiler version satisfies the pragma expression, and otherwise the compiler issues an error. The pragma does not change the compiler version or enable/disable compiler features.
- Interpretation: Version pragmas are compatibility checks, not feature toggles.
- Preconditions/scope: Version-expression syntax follows npm semver-style rules.
- Citations: `docs/layout-of-source-files.rst` section "Version Pragma", lines 63-92.

### INV-SRC-004 - ABI Coder Pragma Scope

- Formal statement: `pragma abicoder v1` or `pragma abicoder v2` selects the ABI encoder/decoder implementation for all code defined in that file, regardless of where that code is inherited or used later.
- Interpretation: ABI coder selection is definition-file scoped.
- Preconditions/scope: ABI coder v2 is default starting with Solidity 0.8.0; v1 can still be selected by pragma in current docs.
- Citations: `docs/layout-of-source-files.rst` section "ABI Coder Pragma", lines 97-128.

### INV-SRC-005 - Import-All Semantics

- Formal statement: `import "filename";` imports all global symbols from the imported source unit and symbols imported there into the current global scope.
- Interpretation: Bare imports pollute the current global namespace.
- Preconditions/scope: Solidity has no default export concept.
- Citations: `docs/layout-of-source-files.rst` section "Importing other Source Files / Syntax and Semantics", lines 176-199.

### INV-SRC-006 - Namespace Import Equivalence

- Formal statement: `import "filename" as symbolName;` is equivalent to `import * as symbolName from "filename";`, and imported globals become accessible as `symbolName.symbol`.
- Interpretation: Both syntaxes create a namespace-style global symbol.
- Preconditions/scope: Applies at global level.
- Citations: `docs/layout-of-source-files.rst` section "Importing other Source Files / Syntax and Semantics", lines 201-217.

### INV-SRC-007 - Selective Import Alias Semantics

- Formal statement: `import {s1 as a, s2} from "filename";` introduces global symbol `a` referencing imported symbol `s1`, and global symbol `s2` referencing imported symbol `s2`.
- Interpretation: Selective imports can rename individual imported symbols.
- Preconditions/scope: The imported source must define or import the referenced symbols.
- Citations: `docs/layout-of-source-files.rst` section "Importing other Source Files / Syntax and Semantics", lines 218-225.

### INV-SRC-008 - VFS Source Unit Identity

- Formal statement: The compiler VFS assigns each source unit a unique source unit name, and source unit names are opaque, unstructured identifiers. Compiler identity is by source unit name, not physical file path.
- Interpretation: Two source unit names can refer to the same physical file yet remain distinct compiler source units.
- Preconditions/scope: Import callbacks may interpret names as paths, but VFS identity remains name-based.
- Citations: `docs/path-resolution.rst` section "Virtual Filesystem", lines 16-22; `docs/path-resolution.rst` section "Direct Imports", lines 197-217.

### INV-SRC-009 - Import Callback Failure

- Formal statement: If an import path resolves to a source unit name absent from `VFS`, the compiler invokes an import callback when available. If no callback is available when needed, or the callback fails to locate the source, compilation fails.
- Interpretation: Import resolution either finds VFS content, loads it through a callback, or rejects compilation.
- Preconditions/scope: The command-line compiler provides `HFL` by default; JavaScript interface does not provide a default callback.
- Citations: `docs/path-resolution.rst` section "Import Callback", lines 27-48.

### INV-SRC-010 - Standard JSON Source Names

- Formal statement: In Standard JSON input with `sources`, the keys of the `sources` dictionary become source unit names. When `urls` are supplied for callback loading, the `urls` contents do not affect source unit names.
- Interpretation: Standard JSON source identity is explicitly key-based.
- Preconditions/scope: Applies to Standard JSON compilation modes.
- Citations: `docs/path-resolution.rst` section "Initial Content of the Virtual Filesystem", lines 83-137.

### INV-SRC-011 - Direct Import Resolution

- Formal statement: If `IP` does not start with `./` or `../`, then after import remapping is applied, `resolve(importerSUN,IP)` is the resulting import path string itself; no shell-style normalization is applied to the source unit name.
- Interpretation: Direct imports are absolute in the VFS namespace, even if they look relative to a host filesystem.
- Preconditions/scope: Import callback lookup may later apply platform filesystem behavior outside the VFS.
- Citations: `docs/path-resolution.rst` section "Direct Imports", lines 182-217.

### INV-SRC-012 - Relative Import Classification

- Formal statement: `IP` is a relative import iff it starts with `./` or `../`; `import "util.sol"` is a direct import, not a relative import.
- Interpretation: VFS relativity is syntactic and narrower than host filesystem relativity.
- Preconditions/scope: Applies before callback lookup.
- Citations: `docs/path-resolution.rst` section "Imports", lines 158-177; `docs/path-resolution.rst` section "Relative Imports", lines 222-245.

### INV-SRC-013 - Relative Import Resolution Algorithm

- Formal statement: For relative import `IP` from `importerSUN`, initialize `R=importerSUN`; remove the last path segment with preceding slashes from `R`; then process `IP` segments left to right: skip `.`, remove the last path segment with preceding slashes for `..`, and otherwise append the segment to `R`, adding one slash if `R` is nonempty. Removing the last path segment means deleting everything after the last slash, then deleting trailing slashes.
- Interpretation: Relative imports normalize the imported suffix while leaving the importer-derived prefix unnormalized.
- Preconditions/scope: The algorithm uses forward slash as separator.
- Citations: `docs/path-resolution.rst` section "Relative Imports", lines 247-276.

### INV-SRC-014 - Base And Include Loader Order

- Formal statement: When `HFL` receives source unit name `SUN`, it first prepends the base path and attempts filesystem lookup; if lookup fails, it repeats lookup for each include path in list order.
- Interpretation: Base path has precedence over include paths for loader lookup.
- Preconditions/scope: Include paths cannot be empty and must be used with a non-empty base path.
- Citations: `docs/path-resolution.rst` section "Base Path and Include Paths", lines 297-343.

### INV-SRC-015 - CLI Source Unit Normalization

- Formal statement: For source paths supplied on the CLI, the compiler canonicalizes by making relative paths absolute using the current working directory, collapsing internal `.` and `..`, replacing platform separators with `/`, squashing repeated separators except leading UNC slashes, replacing same-current-root root names with `/`, not resolving symbolic links except for the working-directory case, and preserving original path case.
- Interpretation: CLI path inputs are normalized before source unit names are assigned.
- Preconditions/scope: Applies to command-line compiler source paths, not arbitrary Standard JSON keys.
- Citations: `docs/path-resolution.rst` section "CLI Path Normalization and Stripping", lines 346-377.

### INV-SRC-016 - CLI Path Stripping

- Formal statement: After CLI normalization, the compiler tries to make the path relative by stripping the base path first and include paths in given order; stripping is accepted only if the normalized directory path is an exact prefix of the normalized file path. Otherwise the source unit name remains absolute.
- Interpretation: CLI source unit names avoid leading `../` by accepting only unambiguous prefix stripping.
- Preconditions/scope: If base path is empty or unspecified, it is treated as the resolved current working directory for stripping.
- Citations: `docs/path-resolution.rst` section "CLI Path Normalization and Stripping", lines 387-395.

### INV-SRC-017 - Host Filesystem Allowed Paths

- Formal statement: Outside Standard JSON mode, `HFL` loads only from directories containing CLI input files, remapping target directories, base path, include paths, and paths explicitly whitelisted by `--allow-paths`. In Standard JSON mode, default allowed locations are base path and include paths, plus `--allow-paths`.
- Interpretation: The host loader enforces an allowlist around filesystem imports.
- Preconditions/scope: Nonexistent or empty allowed paths are ignored; allowed paths are case-sensitive.
- Citations: `docs/path-resolution.rst` section "Allowed Paths", lines 417-472.

### INV-SRC-018 - Remapping Match And Replacement

- Formal statement: A remapping has form `context:prefix=target`. It applies when `context` matches the beginning of the importing file's source unit name and `prefix` matches the beginning of the source unit name resulting from the import. The matched prefix is replaced by `target`.
- Interpretation: Remapping rewrites source unit names, not source text or physical paths.
- Preconditions/scope: Without a context, the remapping applies to every matching import in all VFS files.
- Citations: `docs/path-resolution.rst` section "Import Remapping", lines 485-503.

### INV-SRC-019 - Remapping Domain Limitation

- Formal statement: Remappings affect only translation from import paths to source unit names; source unit names introduced through CLI inputs or `sources.urls` are not remapped.
- Interpretation: Remapping is not a global VFS rename operation.
- Preconditions/scope: Applies to import resolution only.
- Citations: `docs/path-resolution.rst` section "Import Remapping", lines 555-569.

### INV-SRC-020 - Remapping Selection Priority

- Formal statement: At most one remapping applies to an import. If multiple remappings match, choose the one with longest matching context; if tied, choose longest matching prefix; if still tied, choose the remapping specified last. Remappings are not recursively remapped.
- Interpretation: Remapping resolution is deterministic by documented priority.
- Preconditions/scope: Prefix cannot be empty; context and target are optional.
- Citations: `docs/path-resolution.rst` section "Import Remapping", lines 622-642.

### INV-SRC-021 - URL Import Special Case

- Formal statement: Most URL prefixes, including `https://` and `data://`, have no special meaning in import paths. `file://` is the exception and is stripped from source unit names by `HFL`.
- Interpretation: URL-looking imports are ordinary source unit names unless the loader treats them specially.
- Preconditions/scope: Applies to Host Filesystem Loader behavior for `file://`.
- Citations: `docs/path-resolution.rst` section "Using URLs in imports", lines 645-660.

