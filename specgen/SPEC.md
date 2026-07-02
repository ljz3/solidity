# Specgen MCP Fragment Gateway Specification

Status: Draft

## 1. Purpose

`specgen` generates auditable formal-specification artifacts from the
normative Solidity documentation.

This specification defines the target MCP-backed fragment gateway architecture.
It also documents the current implementation flow so the intended migration is
unambiguous. When this specification conflicts with the current code, this
specification is authoritative.

The key invariant is that Codex sessions reason from approved fragments, not raw
source documentation files. Source paths, line numbers, section labels, excerpts,
ignored blocks, and source-document mappings are internal specgen data.

## 2. Normative Language

The words MUST, MUST NOT, REQUIRED, SHOULD, SHOULD NOT, and MAY are to be
interpreted as described in RFC 2119.

## 3. Current Flow

The current implementation is path-scoped:

1. Python selects and hashes Solidity documentation paths.
2. Python parses selected RST files into source fragments and ignored blocks.
3. The master Codex agent receives selected repo-relative doc paths and counts
   only, not fragment text.
4. The master uses Specgen MCP tools to create categories and assign temporary
   fragment refs.
5. `GEN` exists before categorization and is populated only by explicit master
   assignment.
6. Non-empty generator categories run in parallel.
7. Generators read assigned fragments only through MCP.
8. Agents submit claims, invariants, reviews, and holistic status through MCP.
9. Python/MCP validates fragment-ID citations and rejects path/span/excerpt/
   section citation fields.
10. Reviewers run in parallel per generated invariant without generator-output
    dedupe in this migration.
11. A holistic arbiter finalizes invariant statuses through MCP.
12. Runs persist `gateway-state.json`, Markdown artifacts, transcripts, usage,
    and a Markdown report under `specgen-data/runs/<run_id>/`.

The MCP-backed target flow replaces doc-path reads and source-span citations
with fragment reads and fragment-ID citations.

## 4. Source Parsing

Specgen MUST parse documentation before any Codex session starts.

Approved fragments are non-empty prose fragments that survive parser skip rules.
Approved fragments are eligible to become agent-visible evidence.

Ignored blocks are source ranges that MUST NOT become agent-visible evidence.
Ignored blocks include:

- code and literal directives such as `.. code-block::`, `.. sourcecode::`,
  `.. parsed-literal::`, and `.. literalinclude::`;
- literal blocks introduced by `::`;
- sections whose headings contain `example`, `examples`, or `tutorial`;
- dropped RST scaffolding such as anchors, index entries, notes, hints,
  warnings, and toctrees.

Ignored blocks MUST be hidden from all Codex sessions. Specgen MUST NOT expose
visible-but-noncitable diagnostics for ignored blocks to agents.

## 5. Agent Evidence Model

Agents MUST see only fragment IDs and fragment text.

Agents MUST NOT see:

- source file paths;
- start lines or end lines;
- section labels or heading paths;
- excerpt fields;
- ignored blocks;
- source-document mappings.

Submitted artifacts MUST cite MCP fragment IDs through `fragment_ids`.
Submitted artifacts MUST NOT cite source spans directly. Artifact submissions
MUST reject path, span, excerpt, section, singular `fragment_id`, legacy
`citations`, and `cited_fragment_ids` fields.

Specgen MUST retain internal mappings from fragment IDs to source paths and line
ranges for validation, audit output, reports, and hash mismatch detection.

## 6. Codex Sessions and Hooks

No Codex session SHOULD read raw source documentation files directly.

Live Codex sessions MUST be launched with a stable stdio MCP server named
`specgen` using the documented `[mcp_servers.specgen]` `config.toml` shape.
The stdio server MUST be required for the session, MUST use role-specific
`enabled_tools`, and MUST return role workflow guidance through MCP
`instructions`.

Live Codex sessions MUST run from a temporary per-session CWD with
`--sandbox read-only`, inherit the operator's normal Codex config/model/auth,
and MUST NOT use `--output-last-message`. Codex process success plus MCP state
validation is authoritative; final assistant text has no artifact contract.

Specgen MUST generate a `PreToolUse` command hook using the documented
`hooks.json`/inline `[hooks]` shape and invoke Codex with
`--dangerously-bypass-hook-trust` for the vetted generated hook. The hook MUST
deny every non-`specgen` tool call, including filesystem tools, shell tools,
and existing user-controlled MCP servers. Existing user MCP server definitions
remain user controlled, but the hook denies their use during Specgen sessions.
Where Codex exposes an attempted path read, the hook response MUST steer the
agent to use MCP-approved fragments instead. The hook MUST block reads under the
selected Solidity documentation path set. The block response MUST include the
MCP tool names `fragment.list` and `fragment.read` and MUST NOT include the
requested file contents.
During Codex sessions, Specgen MUST NOT expose `specgen-data` runtime logs,
transcripts, stdout/stderr captures, usage files, or run summaries through MCP
tools, prompts, or filesystem/tool access. PreToolUse hooks MUST block Codex
reads of `specgen-data/runs/<run_id>/` paths.

The hook is a steering and audit guardrail. It is not a complete security
boundary.

Opening prompts MUST stay tiny. The master prompt MAY include only the original
`--doc` patterns plus selected repo-relative doc paths and counts. Generator,
reviewer, and holistic prompts MUST NOT embed fragment text or downstream
artifact context; they MUST direct agents to use `session.context` and the
role-appropriate MCP tools.

Production runs MUST launch real Codex sessions by default. The default CLI run
path MUST NOT use a fake, mock, deterministic, or stubbed Codex implementation.
Tests MUST use fake or mock Codex clients and MUST NOT launch live Codex
sessions. Fake or mock Codex clients MUST be available only through explicitly
test-only injection points, and MUST be opt-in from the test harness.

Specgen MUST NOT expose its own model-selection setting, CLI option,
configuration key, or public run parameter. Model selection MUST be delegated to
the operator's normal Codex CLI configuration and environment. Specgen MAY
record model names reported by the Codex runtime for transcript metadata and
token usage accounting, but those recorded names MUST NOT imply that Specgen
selected the model.

## 7. Master Categorization

The master Codex session MUST use MCP tools to inspect approved fragment text,
create categories, and assign fragments to categories.

The master MUST NOT emit the category plan as final JSON. MCP state is the source
of truth for categorization.

Before categorization, MCP MUST expose unassigned approved fragments to the
master with temporary master-only handles, such as `U1` and `U2`.

Temporary handles MUST NOT appear in generator, reviewer, holistic, final, or
persisted user-facing artifacts.

Every approved fragment MUST be assigned to exactly one category total,
including `GEN` when appropriate. Empty master-created categories are allowed
and skipped for generation.

## 8. Category and Fragment IDs

Category prefixes MUST be one to three uppercase ASCII letters.

`GEN` is reserved for general or cross-category fragments and invariants.
MCP MUST create `GEN` before master categorization begins.
`GEN` MUST be a normal category for ID allocation and visibility. Only the
master phase MAY assign fragments to `GEN`; assignment MUST use the same
validation and numbering rules as other categories. `GEN` membership MUST NOT be
implicit: a fragment is in `GEN` only after explicit assignment.

Master-created category prefixes MUST NOT duplicate `GEN` or any existing
category prefix.

Final fragment IDs MUST be category-prefixed, auto-incrementing IDs:

```text
ABI1
ABI2
GEN1
```

MCP MUST assign the numeric suffix when fragments are assigned to a category.
Numbers MUST start at `1` per category and increment without gaps.

Fragments assigned to ordinary categories MUST NOT also be assigned to `GEN`.
Any attempt to assign a fragment that is already assigned to any category MUST
be rejected atomically.

## 9. MCP API

The MCP API MUST provide the following tools.

Each MCP session MUST have exactly one role: `master`, `generator`, `reviewer`,
or `holistic`. A generator session MUST have exactly one assigned `category_id`.
A reviewer session MUST have an explicit allowlist of cited fragment IDs for the
invariant under review. A holistic session MUST have an explicit allowlist of
fragments permitted for final arbitration. MCP visibility checks MUST derive
from the session role and its assigned category or allowlist.

Transcript labels MUST be used as MCP `session_id` values. MCP MUST expose
`session.context` for role, task, category, invariant, allowlist, and artifact
reference metadata.

Tool parameters are shown as JSON because MCP tool arguments are JSON objects.
AI-facing tool result content returned by MCP tools MUST be serialized as
Token-Oriented Object Notation (TOON), not JSON. MCP protocol envelopes MAY
remain JSON as required by MCP.

TOON output MUST be strict-compatible `text/toon`: UTF-8 text with LF line
endings, two-space indentation, no trailing whitespace, and deterministic key
ordering. Uniform arrays of objects MUST use tabular TOON headers with explicit
lengths and field lists. String values, including fragment text, MUST be quoted
and escaped when required by TOON syntax.

Tool failure content returned to the AI MUST also be TOON and include
`error_code` and `message` fields.

All MCP tool parameter objects MUST be strict JSON objects. Required fields MUST
be present. Unknown fields, null values, wrong types, empty strings for ID
fields, and duplicate array entries MUST be rejected unless this specification
explicitly permits them.

Tool validation failures MUST return an MCP tool result marked as an error with
TOON content. Malformed JSON-RPC, unknown JSON-RPC methods, invalid JSON-RPC
envelopes, and invalid MCP protocol messages MUST return JSON-RPC errors with
deterministic error codes.

### 9.1 `fragment.list`

Parameters:

```json
{
  "category_ids": ["ABI", "GEN"]
}
```

`category_ids` is optional. When supplied, `category_ids` MUST be a non-empty
array of category IDs. Each supplied category ID MUST identify an existing
category visible to the current session. Unknown, malformed, unauthorized, or
duplicate category IDs MUST be rejected with `INVALID_CATEGORY`.

The legacy singular `category_id` parameter MUST NOT be used. Requests that
provide `category_id`, or provide both `category_id` and `category_ids`, MUST be
rejected with `INVALID_PARAMS`.

During the master phase, omitting `category_ids` returns all approved fragments as
temporary refs plus text:

```toon
ref_type: temporary
fragments[1]{ref,text}:
  U1,Static values must be encoded in-place.
```

After categorization, omitting `category_ids` returns all fragments allowed for
the current session.

When `category_ids` is supplied, the response MUST return only fragments assigned
to any requested category and allowed for the current session:

```toon
ref_type: final
fragments[2]{category_id,fragment_id,text}:
  ABI,ABI1,Static values must be encoded in-place.
  GEN,GEN1,General rule applies to multiple invariants.
```

`fragment.list` responses MUST include `ref_type`. `ref_type` MUST be
`temporary` for master pre-categorization responses and `final` for responses
that contain final fragment IDs. Temporary responses MUST include `ref` and MUST
NOT include `fragment_id`. Final responses MUST include `fragment_id` and MUST
NOT include `ref`.

The response MUST contain one row per visible category assignment. Because
category assignment is exclusive, each approved source fragment can appear in at
most one final row.

`fragment.list` output ordering MUST be deterministic. When `category_ids` is
supplied, rows MUST be grouped in the order of the requested `category_ids`, then
sorted by each category's numeric fragment suffix. When `category_ids` is
omitted, rows MUST use the current session's deterministic category order, then
sort by numeric fragment suffix.

### 9.2 `category.create`

Parameters:

```json
{
  "prefix": "ABI",
  "name": "ABI Encoding",
  "description": "Rules for ABI value encoding."
}
```

Response:

```toon
category_id: ABI
name: ABI Encoding
description: Rules for ABI value encoding.
fragment_count: 0
next_fragment_id: ABI1
```

Validation:

- `prefix` MUST be one to three uppercase ASCII letters.
- `name` MUST be a non-empty string.
- `description` MUST be a non-empty string.
- duplicate prefixes MUST be rejected.
- `GEN` MUST be rejected for master-created categories.

### 9.3 `category.assign_fragments`

Parameters:

```json
{
  "category_id": "ABI",
  "fragment_refs": ["U1", "U2"]
}
```

Response:

```toon
category_id: ABI
assigned[2]{fragment_id,text}:
  ABI1,Static values must be encoded in-place.
  ABI2,Dynamic values are encoded after the current block.
next_fragment_id: ABI3
```

Validation:

- `category_id` MUST identify an existing category.
- `fragment_refs` MUST be a non-empty array.
- every ref MUST identify an approved unhidden fragment.
- duplicate assignment to the same category MUST be rejected.
- assignment of a ref already assigned to any category MUST be rejected.
- `category.assign_fragments` MUST be atomic.
- fragment IDs MUST be assigned in the order of `fragment_refs`.
- a failed request MUST NOT mutate category state.

### 9.4 `fragment.read`

Parameters:

```json
{
  "fragment_id": "ABI1"
}
```

Response:

```toon
fragment_id: ABI1
text: Static values must be encoded in-place.
```

Validation:

- `fragment_id` MUST exist.
- the current session MUST be allowed to read the fragment.

### 9.5 `artifact.submit`

Parameters:

```json
{
  "artifact_kind": "generator_batch",
  "artifact": {}
}
```

MCP MUST automatically validate:

- artifact schema;
- cited fragment ID existence;
- cited fragment permissions for the current session;
- category/session consistency;
- artifact-specific invariants.

MCP MUST persist valid artifacts durably and return a receipt.

MCP MUST reject invalid artifacts with structured diagnostics.

There is no AI-facing `artifact.validate` tool.

Response:

```toon
receipt_id: receipt-ABI-generator-batch
artifact_kind: generator_batch
content_hash: sha256:...
status: stored
```

### 9.6 `artifact.get`

Parameters:

```json
{
  "artifact_kind": "generator_batch",
  "artifact_id": "ABI"
}
```

Response:

```toon
artifact_kind: generator_batch
artifact_id: ABI
artifact:
  kind: generator_batch
receipt:
  receipt_id: receipt-ABI-generator-batch
  content_hash: sha256:...
```

The MCP API MUST NOT require `corpus.list_fragments`, `category.finalize`,
`run.status`, or an AI-facing `artifact.validate` tool.

## 10. Pipeline Flow

The target pipeline is:

1. Python selects and hashes documentation files.
2. Python parses approved fragments and ignored blocks.
3. Python initializes MCP state with approved fragments and internal source
   mappings.
4. Python starts the master session with MCP access.
5. Master lists fragments, creates categories, and assigns every approved
   fragment to at least one category.
6. Python validates MCP categorization state.
7. Python starts generator sessions with category-scoped MCP access.
8. Generators read assigned fragments and submit generator batches through
   `artifact.submit`.
9. Python/MCP validates and stores generator batches.
10. Python builds invariant review tasks directly from stored generator
    artifacts without deduplicating generator output in this migration.
11. All reviewer sessions run in parallel with unlimited fanout. Each reviewer
    receives context only through MCP session descriptors and reads only
    allowlisted fragments/artifacts through MCP.
12. Reviewers submit reviews through `artifact.submit`.
13. The holistic arbiter receives final context only through MCP session
    descriptors and MCP-permitted fragments/artifacts.
14. Final report generation resolves fragment IDs to internal source mappings
    for human audit output.

Generator phases and reviewer phases MUST launch all sessions in the phase in
parallel with unlimited fanout. If any session in a parallel phase fails, the
phase MUST continue draining all already-started sessions and then fail. Specgen
MUST NOT impose a hard session timeout, automatic retry, concurrency-limit
option, model-selection option, retry option, or timeout option.

In production, all Codex session starts in this flow MUST be live Codex runtime
invocations. Test fakes MUST NOT be the default implementation of any production
pipeline step.

## 11. Runtime Logging and Transcripts

Specgen MUST persist structured runtime logs and Codex session transcripts for
each run under `specgen-data/runs/<run_id>/`.

Each run directory MUST contain:

- `events.jsonl` for pipeline step, Codex session lifecycle, and error records;
- `usage_by_model.json` for aggregate token usage at the end of the run;
- `transcripts/<transcript_label>/` for per-session artifacts.

Completed JSON files MUST be written atomically. Specgen MUST flush JSONL
records after writing them. On resume, Specgen MUST tolerate a final partial
JSONL line by logging a corrupt-tail error and ignoring the partial line.

After each pipeline step completes, Specgen MUST log a step-completion record.
The record MUST include the run ID, step number, step name, status, start time,
end time, and duration. Failed and skipped steps MUST also be logged.

Specgen MUST log the start and end of every Codex session. Codex session log
records MUST include the run ID, session role, session ID, assigned category ID
or fragment allowlist when applicable, status, start time, end time, and
duration.

Specgen MUST persist a dedicated transcript directory for each Codex session.
Transcript directory names MUST be deterministic, human-readable labels, not
opaque session IDs. Labels MUST include a stable ordinal and the session purpose,
such as `00-master`, `01-generator-ABI`, `02-reviewer-ABI-invariant-12`, or
`03-holistic`. Internal Codex process, session, or thread IDs MAY be stored in
metadata, but MUST NOT be the primary transcript directory name.

Transcript ordinals MUST be assigned from the deterministic pipeline schedule
before session launch. Generator labels MUST sort by `category_id`. Reviewer
labels MUST sort by final invariant ID. Resume MUST reuse existing labels and
allocate only missing labels from the same schedule. Specgen MUST NOT perform
automatic retry.

Each transcript directory MUST contain:

- `meta.json` with the run ID, transcript label, session role, internal Codex
  session ID when available, assigned category ID or fragment allowlist when
  applicable, model, status, start time, end time, and duration;
- `transcript.jsonl` with one JSON object per observable session event;
- `stdout.log` containing the raw stdout stream captured from the Codex process;
- `stderr.log` containing the raw stderr stream captured from the Codex process;
- `usage.json` written at session end with token usage for the session.

`events.jsonl` records MUST include `seq`, `timestamp`, `run_id`, `event_type`,
and `payload`. `seq` MUST start at `1` and increase by `1` in capture order.
`event_type` for run-level records MUST be one of `pipeline_step_completed`,
`pipeline_step_failed`, `pipeline_step_skipped`, `session_started`,
`session_ended`, or `error` unless this specification is extended.

`transcript.jsonl` MUST be written programmatically by Specgen. Each
`transcript.jsonl` record MUST include `seq`, `timestamp`, `run_id`,
`transcript_label`, `session_role`, `event_type`, and `payload`. `seq` MUST
start at `1` and increase by `1` in capture order within that transcript.
`event_type` for transcript records MUST be one of `session_start`,
`user_prompt`, `assistant_message`, `tool_call`, `tool_result`, `reasoning`,
`thinking`, `session_usage`, `error`, or `session_end` unless this specification
is extended.

Specgen MUST capture only reasoning or thinking events explicitly emitted by the
Codex runtime event stream as observable events. Specgen MUST NOT infer,
request, synthesize, expand, or backfill private reasoning. If the runtime emits
redacted or summary reasoning metadata, Specgen MUST record the emitted metadata
exactly as observed with `event_type` set to `reasoning` or `thinking`.

Specgen MUST own and capture the Codex subprocess pipes or equivalent Codex
runtime event stream. Specgen MUST write transcript, stream, metadata, usage,
and run-summary files programmatically. Codex sessions MUST NOT be prompted or
asked to create transcripts, calculate token usage, summarize logs, label
sessions, or produce the run usage summary.

Specgen MUST NOT print Codex session log or transcript content by default.
Default CLI and report output MAY include only transcript labels, paths,
statuses, durations, models, and aggregate usage. A human operator MAY inspect
transcript files directly from `specgen-data/runs/<run_id>/transcripts/`.
Transcript inspection MUST be a human/operator activity, not an MCP evidence
source for Codex sessions. Any CLI output, report section, or run summary
containing transcript labels, transcript paths, statuses, durations, models, or
token usage MUST be computed programmatically from Specgen-owned metadata and
usage files, without Codex session involvement.

At the end of each Codex session, Specgen MUST record token usage in
`usage.json` and append a `session_usage` event to `transcript.jsonl`.
`usage.json` MUST contain `available`, `model`, `input_tokens`,
`cached_input_tokens`, `output_tokens`, `reasoning_tokens`, `total_tokens`,
`total_tokens_computed`, and `missing_reason`. Token fields MUST be non-negative
integers when available and `null` when unavailable. `total_tokens` MUST be the
Codex-reported total when provided; otherwise Specgen MAY compute it from
available components and MUST set `total_tokens_computed` to `true`. Missing
usage MUST log an error but MUST NOT by itself fail the run unless strict usage
accounting is enabled.

At the end of the whole run, Specgen MUST aggregate all session `usage.json`
files by model, write the aggregate to
`specgen-data/runs/<run_id>/usage_by_model.json`, and print a concise token
usage summary grouped by model. The aggregate and printed summary MUST be
computed programmatically from session usage files, without AI involvement.
`usage_by_model.json` MUST contain `generated_at`, `models`,
`unavailable_sessions`, and `totals`. `models` MUST be keyed by model name,
using `unknown` when absent. Each model entry MUST include `session_count` plus
sums for every token field over available integer values. Sessions with
`available: false` MUST be listed in `unavailable_sessions` and excluded from
token sums. The printed token usage summary MUST order models lexicographically
with `unknown` last.

All errors MUST be logged. Error log records MUST include the run ID, pipeline
step when known, Codex session ID when known, error type, message, and enough
structured context to diagnose validation, MCP, hook, storage, subprocess,
resume, and artifact failures. Logging an error MUST NOT expose raw source
documentation content, ignored blocks, source paths, or line numbers to Codex
sessions.

## 12. Storage and Resume

Each run directory MUST contain `gateway-state.json`. The gateway state MUST
store approved fragments, source hashes, ignored blocks, categories,
assignments, MCP session descriptors, receipts, and artifact references.
Snapshot writes MUST be atomic and protected by a file lock so multiple stdio
MCP server processes can safely update the same run state.

Submitted durable artifacts MUST be stored as Markdown files with exactly one
canonical fenced `specgen-data` JSON block.

The Markdown store MUST support:

- canonical `specgen-data` extraction;
- write/read round trips;
- malformed, missing, duplicate, and non-object data block rejection;
- artifact index updates;
- resume reads.

Artifact submission MUST be idempotent for identical content and MUST reject
conflicting resubmission.

`specgen resume <run_dir>` MUST continue the run from durable MCP state,
reuse valid stored artifacts, and rerun only missing work. If a Codex process
fails after submitting a valid artifact, the current phase MUST fail, but resume
MUST treat that artifact as complete. Backward compatibility with old JSON run
directories is not required.

## 13. Coverage and CI

`coverage.py` MUST be added as a test-only dependency:

```text
coverage>=7.6,<8
```

Coverage configuration MUST:

- enable branch coverage;
- measure all production Python code under `specgen`;
- fail below 100%;
- show missing lines and branches.

`python specgen/run_tests.py` MUST be the canonical local test command.

If `run_tests.py` is inside `specgen`, it MUST itself be covered except for
an unavoidable conventional `if __name__ == "__main__"` line.

CI MUST run on pull requests touching `specgen/**` or
`test/scripts/test_specgen*.py`, install test requirements, and run the
canonical test command.

Tests MUST NOT require or launch live Codex sessions or network access. Tests
that exercise pipeline behavior MUST use fake Codex clients. Those fakes MUST be
explicitly injected or enabled by test-only code. The production CLI MUST NOT
expose a fake-Codex mode.

## 14. Required Tests

Tests MUST cover:

- MCP JSON-RPC initialize, initialized notification, tools/list, tools/call,
  unknown method/tool, malformed JSON-RPC, invalid params, and tool success and
  failure response shapes, including TOON AI-facing content;
- MCP stdio state load/save, file locking, session descriptors,
  `session.context`, role-specific tool visibility, and role instructions;
- master fragment listing, reserved `GEN`, category creation, temporary refs,
  assignment, exclusive total assignment including explicit `GEN`, empty
  categories, duplicate prefix rejection, invalid prefix rejection,
  auto-increment IDs, and all-fragments-assigned validation;
- `fragment.list` with omitted `category_ids`, one category ID, multiple
  category IDs, unknown category IDs, unauthorized category IDs, duplicate
  category IDs, rejected legacy `category_id`, deterministic ordering, and
  `ref_type` discrimination;
- fragment visibility rules proving agents see only IDs and text;
- hidden ignored blocks;
- hook policy behavior for blocked raw doc reads and steering messages;
- hook policy behavior proving only Specgen MCP tools are allowed and
  filesystem, shell, and non-Specgen MCP tools are denied;
- hook policy behavior proving live Codex sessions cannot read
  `specgen-data/runs/<run_id>/` logs, transcripts, usage files, or run summaries;
- `artifact.submit` schema failures, invalid fragment IDs, disallowed fragment
  IDs, category mismatch, idempotent submit, conflict rejection, and durable
  writes;
- Markdown store extraction, malformed/missing/duplicate/non-object data blocks,
  index updates, and resume reads;
- live command construction using `--sandbox read-only`, stable
  `[mcp_servers.specgen]` config, generated `PreToolUse` hooks,
  `--dangerously-bypass-hook-trust`, role-specific enabled tools, and no
  `--output-last-message`;
- pipeline success paths for master, generator, reviewer, and holistic stages
  using fake Codex clients;
- parallel generator/reviewer drain-then-fail behavior, no automatic retry,
  artifact-wins-on-resume, and resume continuing missing work;
- production pipeline defaults that use the real Codex client path rather than
  fake Codex, with tests using explicitly injected fake Codex clients;
- CLI behavior proving there is no Specgen-owned model-selection option or
  run parameter, while preserving model recording for usage accounting;
- structured logging for every completed, failed, and skipped pipeline step;
- Codex session start and end logging for master, generator, reviewer, and
  holistic sessions;
- transcript directory creation under `specgen-data/runs/<run_id>/transcripts/`
  with deterministic human-readable labels rather than opaque session IDs;
- transcript label ordering across master, generators, reviewers, holistic
  sessions, skipped sessions, and resume;
- programmatic transcript, stdout, stderr, metadata, and session usage file
  creation without asking Codex sessions to generate those artifacts;
- `events.jsonl` and `transcript.jsonl` record envelopes, monotonic `seq`
  values, allowed `event_type` values, and corrupt-tail resume handling;
- default CLI and report output that includes transcript labels or paths without
  printing full Codex session logs or transcripts;
- per-session token usage capture, missing-usage error logging, and final
  per-model token usage aggregation, schema, deterministic ordering, unavailable
  session handling, and printed summary;
- error logging for validation, MCP, hook, storage, subprocess, resume, and
  artifact failures;
- resumable failures at each stage;
- invalid receipts, missing stored artifacts, hash mismatches, failed Codex
  subprocesses, and MCP submission failures;
- existing parser, model, pipeline, CLI, doctor, git, progress, report, and store
  branches until 100% line and branch coverage is achieved.

## 15. Acceptance Criteria

The implementation satisfies this specification when:

- Codex sessions submit artifacts using MCP fragment IDs only.
- AI-facing MCP tool result content is serialized as TOON.
- raw source documentation reads are blocked by hook guardrails where available.
- live Codex sessions cannot access `specgen-data` logs, transcripts, usage
  files, or run summaries through MCP tools, prompts, or filesystem/tool access.
- ignored blocks are hidden from agents.
- master categorization is represented through MCP state rather than a final
  master-emitted category-plan JSON artifact.
- `GEN` exists, is populated only by explicit master assignment, and category
  assignment is exclusive across all categories.
- artifact submission validates and persists artifacts programmatically.
- final reports include a human audit map from final fragment IDs to source
  paths and line ranges.
- every pipeline step, Codex session start, Codex session end, and error is
  logged with structured durable records.
- Codex session transcripts are stored under deterministic human-readable labels
  in `specgen-data` and are not printed by default.
- production CLI runs launch real Codex sessions by default, and fake Codex
  clients are used by tests through explicit test-only injection.
- Specgen does not expose a model-selection option, configuration key, or run
  parameter; model selection remains delegated to Codex CLI configuration.
- per-session token usage is recorded with the model, and a final token usage
  summary grouped by model is printed at the end of the run.
- `events.jsonl`, `transcript.jsonl`, `usage.json`, and `usage_by_model.json`
  are written with the specified schemas.
- transcript and token accounting artifacts are produced programmatically
  without AI involvement.
- `python specgen/run_tests.py` passes locally with 100% statement and
  branch coverage.
- CI fails if statement or branch coverage drops below 100%.
