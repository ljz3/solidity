from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

import specgen.clients as clients_module
import specgen.pipeline as pipeline_module
import specgen.run_tests as _run_tests_import_probe
from specgen.clients import CodexCliClient, CodexCliError, build_codex_exec_command, codex_subprocess_env
from specgen.cli import main as cli_main
from specgen.docs import parse_rst_document, selected_doc_paths
from specgen.doctor import run_doctor
from specgen.errors import SpecgenError, StorageError, ValidationError
from specgen.hooks import HookPolicy, run_hook, write_hook_policy
from specgen.mcp import SpecgenMCPServer, run_stdio
from specgen.models import (
    ApprovedFragment,
    IgnoredBlock,
    category_assignment,
    claim,
    generator_batch_output,
    invariant,
    source_span,
    validate_category_plan,
    validate_generator_batch,
    validate_generator_batch_citations,
    validate_run,
)
from specgen.pipeline import dedupe_generator_batches, resume_run, run_new
from specgen.progress import ProgressLogger, format_failure_summaries, quiet_progress
from specgen.runtime import (
    RunLogger,
    TranscriptRecorder,
    aggregate_usage,
    format_usage_summary,
    normalize_usage,
    plan_transcript_labels,
    retry_label,
)
from specgen.schemas import schema_for
from specgen.state import GatewayState, GatewayStateStore
from specgen.storage import MarkdownArtifactStore
from specgen.toon import ToonTable, dumps


class SpecgenGatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write_doc(self, relative: str, text: str) -> Path:
        path = self.tmp / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def state(self):
        return GatewayState(
            [
                ApprovedFragment(1, "Static values must be encoded in-place.", "docs/abi.rst", 1, 1),
                ApprovedFragment(2, "Dynamic values are encoded after the head.", "docs/abi.rst", 2, 2),
            ],
            [IgnoredBlock("docs/abi.rst", 4, 8, "directive:code-block", "pragma solidity;")],
            artifact_store=MarkdownArtifactStore(self.tmp / "store"),
        )

    def categorized_state(self):
        state = self.state()
        master = state.session("master")
        state.create_category(master, {"prefix": "ABI", "name": "ABI Encoding", "description": "ABI rules."})
        state.assign_fragments(master, {"category_id": "ABI", "fragment_refs": ["U1"]})
        state.assign_fragments(master, {"category_id": "GEN", "fragment_refs": ["U2"]})
        return state

    def test_docs_selection_and_parser_hide_ignored_blocks(self):
        doc = self.write_doc(
            "docs/abi.rst",
            """ABI
===

Static values must be encoded in-place.

.. code-block:: solidity

   contract Hidden {}

Examples
--------

Example prose must disappear.

Rules
-----

Visible rule continues
across lines.

Literal intro::

  hidden literal

.. warning:: hidden warning
""",
        )
        self.write_doc("docs/readme.md", "ignored")
        self.assertEqual(selected_doc_paths(self.tmp, ["docs/**/*.rst"]), ["docs/abi.rst"])
        parsed = parse_rst_document(doc, repo_root=self.tmp)
        self.assertEqual([fragment.text for fragment in parsed.fragments], ["Static values must be encoded in-place.", "Visible rule continues across lines."])
        self.assertTrue(all("Hidden" not in fragment.text for fragment in parsed.fragments))
        self.assertGreaterEqual(len(parsed.ignored_blocks), 4)
        self.assertEqual(parsed.fragments[0].temporary_ref, "U1")
        self.assertTrue(parsed.fragments[0].content_hash.startswith("sha256:"))

    def test_state_master_categories_assignments_and_visibility(self):
        state = self.state()
        master = state.session("master")
        listed = state.list_fragments(master)
        self.assertEqual(listed["ref_type"], "temporary")
        self.assertEqual(listed["fragments"].rows[0]["ref"], "U1")
        created = state.create_category(master, {"prefix": "ABI", "name": "ABI Encoding", "description": "ABI rules."})
        self.assertEqual(created["next_fragment_id"], "ABI1")
        assigned = state.assign_fragments(master, {"category_id": "ABI", "fragment_refs": ["U1"]})
        self.assertEqual([row["fragment_id"] for row in assigned["assigned"].rows], ["ABI1"])
        state.assign_fragments(master, {"category_id": "GEN", "fragment_refs": ["U2"]})
        state.validate_all_fragments_assigned()
        final = state.list_fragments(master, {"category_ids": ["ABI", "GEN"]})
        self.assertEqual(final["ref_type"], "final")
        self.assertEqual([row["fragment_id"] for row in final["fragments"].rows], ["ABI1", "GEN1"])
        generator = state.session("generator", category_id="ABI")
        self.assertEqual(state.read_fragment(generator, {"fragment_id": "ABI1"})["text"], "Static values must be encoded in-place.")
        reviewer = state.session("reviewer", fragment_allowlist=["GEN1"])
        self.assertEqual([row["fragment_id"] for row in state.list_fragments(reviewer)["fragments"].rows], ["GEN1"])
        with self.assertRaises(ValidationError):
            state.read_fragment(reviewer, {"fragment_id": "ABI1"})

    def test_state_validation_failures_are_atomic(self):
        state = self.state()
        master = state.session("master")
        with self.assertRaises(ValidationError):
            state.create_category(master, {"prefix": "GEN", "name": "x", "description": "x"})
        with self.assertRaises(ValidationError):
            state.create_category(master, {"prefix": "abi", "name": "x", "description": "x"})
        state.create_category(master, {"prefix": "ABI", "name": "ABI", "description": "rules"})
        with self.assertRaises(ValidationError):
            state.create_category(master, {"prefix": "ABI", "name": "ABI", "description": "rules"})
        with self.assertRaises(ValidationError):
            state.assign_fragments(master, {"category_id": "ABI", "fragment_refs": ["U1", "U1"]})
        self.assertEqual(state.categories["ABI"].assignments, [])
        state.assign_fragments(master, {"category_id": "ABI", "fragment_refs": ["U1"]})
        with self.assertRaises(ValidationError):
            state.assign_fragments(master, {"category_id": "ABI", "fragment_refs": ["U1", "BAD"]})
        self.assertEqual([final for _, final in state.categories["ABI"].assignments], ["ABI1"])
        generator = state.session("generator", category_id="ABI")
        with self.assertRaises(ValidationError):
            state.create_category(generator, {"prefix": "EV", "name": "Events", "description": "rules"})
        with self.assertRaises(ValidationError):
            state.validate_all_fragments_assigned()

    def test_fragment_list_parameter_validation(self):
        state = self.categorized_state()
        generator = state.session("generator", category_id="ABI")
        self.assertEqual([row["fragment_id"] for row in state.list_fragments(generator, {"category_ids": ["ABI"]})["fragments"].rows], ["ABI1"])
        for params in (
            {"category_id": "ABI"},
            {"category_ids": []},
            {"category_ids": ["ABI", "ABI"]},
            {"category_ids": ["NO"]},
            {"category_ids": ["GEN"]},
        ):
            with self.assertRaises(ValidationError):
                state.list_fragments(generator, params)

    def test_artifact_submit_get_idempotent_and_rejects_bad_inputs(self):
        state = self.categorized_state()
        generator = state.session("generator", category_id="ABI")
        artifact = {
            "category_id": "ABI",
            "claims": [{"claim_id": "C1", "fragment_ids": ["ABI1"]}],
            "invariants": [{"invariant_id": "I1", "claim_id": "C1", "fragment_ids": ["ABI1"]}],
        }
        receipt = state.submit_artifact(generator, {"artifact_kind": "generator_batch", "artifact": artifact})
        self.assertEqual(receipt["status"], "stored")
        self.assertEqual(state.submit_artifact(generator, {"artifact_kind": "generator_batch", "artifact": artifact})["content_hash"], receipt["content_hash"])
        got = state.get_artifact(generator, {"artifact_kind": "generator_batch", "artifact_id": "ABI"})
        self.assertEqual(got["artifact"]["category_id"], "ABI")
        reviewer = state.session("reviewer", fragment_allowlist=["ABI1"], context={"generator_artifact_id": "ABI"})
        self.assertEqual(state.get_artifact(reviewer, {})["artifact"]["category_id"], "ABI")
        with self.assertRaises(ValidationError):
            state.get_artifact(state.session("reviewer", fragment_allowlist=["ABI1"]), {})
        bads = [
            {"category_id": "GEN", "claims": [], "invariants": []},
            {"category_id": "ABI", "claims": [{"claim_id": "C1", "fragment_ids": ["BAD1"]}], "invariants": [{"claim_id": "C1", "fragment_ids": ["BAD1"]}]},
            {"category_id": "ABI", "claims": [{"claim_id": "C1", "fragment_ids": ["GEN1"]}], "invariants": [{"claim_id": "C1", "fragment_ids": ["GEN1"]}]},
            {"category_id": "ABI", "claims": [{"claim_id": "C1", "fragment_ids": ["ABI1"]}], "invariants": [{"claim_id": "missing", "fragment_ids": ["ABI1"]}]},
        ]
        for bad in bads:
            with self.assertRaises(ValidationError):
                state.submit_artifact(generator, {"artifact_kind": "generator_batch", "artifact": bad})
        conflict = {
            "category_id": "ABI",
            "claims": [{"claim_id": "C2", "fragment_ids": ["ABI1"]}],
            "invariants": [{"invariant_id": "I2", "claim_id": "C2", "fragment_ids": ["ABI1"]}],
        }
        with self.assertRaises(ValidationError):
            state.submit_artifact(generator, {"artifact_kind": "generator_batch", "artifact": conflict})
        with self.assertRaises(SpecgenError):
            state.get_artifact(generator, {"artifact_kind": "missing", "artifact_id": "x"})

    def test_mcp_jsonrpc_and_tool_shapes(self):
        state = self.categorized_state()
        server = SpecgenMCPServer(state, state.session("master"))
        initialize = json.loads(server.handle('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'))
        self.assertEqual(initialize["result"]["serverInfo"]["name"], "specgen")
        self.assertIn("instructions", initialize["result"])
        self.assertEqual(server.handle('{"jsonrpc":"2.0","method":"notifications/initialized","params":{}}'), "")
        tools = json.loads(server.handle('{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}'))
        self.assertIn("fragment.list", [tool["name"] for tool in tools["result"]["tools"]])
        self.assertNotIn("artifact.submit", [tool["name"] for tool in tools["result"]["tools"]])
        tools_with_cursor = json.loads(server.handle('{"jsonrpc":"2.0","id":22,"method":"tools/list","params":{"cursor":null,"_meta":{}}}'))
        self.assertIn("session.context", [tool["name"] for tool in tools_with_cursor["result"]["tools"]])
        generator = state.session("generator", category_id="ABI")
        generator_server = SpecgenMCPServer(state, generator)
        generator_tools = json.loads(generator_server.handle('{"jsonrpc":"2.0","id":23,"method":"tools/list","params":{}}'))
        submit_tool = next(tool for tool in generator_tools["result"]["tools"] if tool["name"] == "artifact.submit")
        self.assertEqual(submit_tool["inputSchema"]["required"], ["artifact_kind", "artifact"])
        self.assertFalse(submit_tool["inputSchema"]["additionalProperties"])
        self.assertEqual(submit_tool["inputSchema"]["properties"]["artifact_kind"]["enum"], ["generator_batch"])
        self.assertIn("claim_id", json.dumps(submit_tool["inputSchema"]["properties"]["artifact"]))
        state.submit_artifact(
            generator,
            {
                "artifact_kind": "generator_batch",
                "artifact": {
                    "category_id": "ABI",
                    "claims": [{"claim_id": "C", "fragment_ids": ["ABI1"]}],
                    "invariants": [{"invariant_id": "I", "claim_id": "C", "fragment_ids": ["ABI1"]}],
                },
            },
        )
        reviewer_server = SpecgenMCPServer(state, state.session("reviewer", fragment_allowlist=["ABI1"], context={"generator_artifact_id": "ABI"}))
        reviewer_tools = json.loads(reviewer_server.handle('{"jsonrpc":"2.0","id":24,"method":"tools/list","params":{}}'))
        get_tool = next(tool for tool in reviewer_tools["result"]["tools"] if tool["name"] == "artifact.get")
        self.assertNotIn("required", get_tool["inputSchema"])
        self.assertEqual(get_tool["inputSchema"]["properties"]["artifact_kind"]["enum"], ["generator_batch"])
        default_artifact = json.loads(
            reviewer_server.handle('{"jsonrpc":"2.0","id":25,"method":"tools/call","params":{"name":"artifact.get","arguments":{}}}')
        )
        self.assertFalse(default_artifact["result"]["isError"])
        self.assertIn("artifact_id: ABI", default_artifact["result"]["content"][0]["text"])
        call = json.loads(
            generator_server.handle(
                '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"fragment.read","arguments":{"fragment_id":"ABI1"}}}'
            )
        )
        self.assertFalse(call["result"]["isError"])
        call_with_meta = json.loads(
            generator_server.handle(
                '{"jsonrpc":"2.0","id":33,"method":"tools/call","params":{"name":"session.context","arguments":{},"_meta":{"progressToken":"x"}}}'
            )
        )
        self.assertFalse(call_with_meta["result"]["isError"])
        self.assertIn("fragment_id: ABI1", call["result"]["content"][0]["text"])
        failure = json.loads(
            generator_server.handle(
                '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"fragment.read","arguments":{"fragment_id":"BAD1"}}}'
            )
        )
        self.assertTrue(failure["result"]["isError"])
        self.assertIn("error_code: INVALID_FRAGMENT", failure["result"]["content"][0]["text"])
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":5,"method":"missing"}')))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":6,"method":"initialize","params":{')))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":7,"id":8,"method":"initialize"}')))
        unknown_tool = json.loads(
            server.handle('{"jsonrpc":"2.0","id":9,"method":"tools/call","params":{"name":"missing","arguments":{}}}')
        )
        self.assertTrue(unknown_tool["result"]["isError"])
        missing_submit_fields = json.loads(
            generator_server.handle(
                '{"jsonrpc":"2.0","id":10,"method":"tools/call","params":{"name":"artifact.submit","arguments":{"artifact":{}}}}'
            )
        )
        self.assertIn("artifact_kind", missing_submit_fields["result"]["content"][0]["text"])

    def test_storage_extract_roundtrip_and_errors(self):
        store = MarkdownArtifactStore(self.tmp / "store")
        payload = {"artifact_kind": "x", "artifact_id": "one", "artifact": {"fragment_ids": ["ABI1"]}}
        first = store.write("x", "one", payload)
        second = store.write("x", "one", payload)
        self.assertEqual(first["content_hash"], second["content_hash"])
        self.assertEqual(store.read("x", "one"), payload)
        self.assertIn("x/one", store.resume_index()["artifacts"])
        with self.assertRaises(StorageError):
            store.write("x", "one", {"artifact_kind": "x", "artifact_id": "one", "artifact": {"changed": True}})
        for markdown in ("no block", "```specgen-data\n{}\n```\n```specgen-data\n{}\n```", "```specgen-data\n[\n]\n```", "```specgen-data\nnot json\n```"):
            with self.assertRaises(StorageError):
                store.extract(markdown)
        with self.assertRaises(StorageError):
            store.path_for("bad/name", "x")

    def test_hooks_block_docs_and_runtime_data(self):
        policy = HookPolicy(self.tmp, ["docs/abi.rst"], run_id="run-1")
        self.write_doc("docs/abi.rst", "hidden")
        self.assertFalse(policy.evaluate({"tool_input": {"path": "docs/abi.rst"}}).allowed)
        blocked = policy.response_for("specgen-data/runs/run-1/events.jsonl")
        self.assertFalse(blocked["allowed"])
        self.assertEqual(blocked["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("fragment.list", blocked["message"])
        self.assertFalse(policy.response_for({"tool_name": "Bash"})["allowed"])
        self.assertTrue(policy.response_for({"tool_name": "mcp__specgen__fragment.list"})["allowed"])
        self.assertTrue(policy.evaluate("docs/other.rst").allowed)

    def test_runtime_logging_transcripts_and_usage(self):
        run_dir = self.tmp / "specgen-data" / "runs" / "run-1"
        logger = RunLogger(run_dir, "run-1")
        logger.pipeline_step_completed(1, "done", 1.0, 2.5)
        logger.pipeline_step_skipped(2, "skip", "cached")
        try:
            with logger.step(3, "fail"):
                raise RuntimeError("boom")
        except RuntimeError:
            pass
        logger.session_started("master", "00-master")
        logger.session_ended("master", "00-master", "completed", 1.0, 2.0)
        logger.error("Validation", "bad", pipeline_step=1)
        logger.close()
        records = [json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([record["seq"] for record in records], list(range(1, len(records) + 1)))
        (run_dir / "events.jsonl").write_text((run_dir / "events.jsonl").read_text(encoding="utf-8") + "{partial", encoding="utf-8")
        logger2 = RunLogger(run_dir, "run-1")
        logger2.close()
        self.assertIn("CorruptTail", (run_dir / "events.jsonl").read_text(encoding="utf-8"))
        transcript = TranscriptRecorder(run_dir, "run-1", "00-master", "master", model="m", category_id="ABI", fragment_allowlist=["ABI1"])
        transcript.record("tool_call", {"name": "fragment.list"})
        transcript.record("reasoning", {"summary": "observed"})
        transcript.record("thinking", {"summary": "observed"})
        transcript.write_streams("out", "err")
        usage = transcript.end({"model": "m", "input_tokens": 1, "cached_input_tokens": 2, "output_tokens": 3, "reasoning_tokens": 4})
        self.assertTrue(usage["total_tokens_computed"])
        missing = TranscriptRecorder(run_dir, "run-1", "01-generator-ABI", "generator", model=None)
        missing.end(None)
        aggregate = aggregate_usage(run_dir)
        self.assertEqual(aggregate["models"]["m"]["total_tokens"], 10)
        self.assertEqual(aggregate["unavailable_sessions"], ["01-generator-ABI"])
        self.assertIn("m: sessions=1", format_usage_summary(aggregate))
        with self.assertRaises(SpecgenError):
            transcript.record("not-allowed", {})

    def test_transcript_planning_and_usage_normalization(self):
        schedule = plan_transcript_labels(["ZZ", "AA"], ["I2", "I1"])
        self.assertEqual(schedule.labels(), ["00-master", "01-generator-AA", "02-generator-ZZ", "03-reviewer-I1", "04-reviewer-I2", "05-holistic"])
        self.assertEqual(retry_label("01-generator-AA", 2), "01-generator-AA-retry-2")
        self.assertFalse(normalize_usage(None, "m")["available"])
        self.assertIsNone(normalize_usage({"input_tokens": -1}, None)["input_tokens"])

    def test_legacy_models_validation_and_dedupe(self):
        span = source_span(start_line=3, end_line=3)
        cat = category_assignment()
        self.assertEqual(cat["category_id"], "ABI")
        batch = generator_batch_output(span=span)
        validate_category_plan({"categories": [cat]}, ["docs/example.rst"])
        validate_generator_batch(batch, ["docs/example.rst"])
        with self.assertRaises(ValidationError):
            validate_category_plan({"categories": [{**cat, "claims": []}]}, ["docs/example.rst"])
        with self.assertRaises(ValidationError):
            validate_generator_batch({"category_id": "ABI", "claims": [{"claim_id": "C"}], "invariants": [{"claim_id": "missing"}]})
        with self.assertRaises(ValidationError):
            validate_generator_batch_citations(batch, ["docs/other.rst"])
        with self.assertRaises(ValidationError):
            validate_generator_batch_citations(batch, ["docs/example.rst"], [IgnoredBlock("docs/example.rst", 1, 10, "hidden")])
        other = generator_batch_output(claim_id="C2", invariant_id="I2", span=span)
        other["claims"][0]["normalized_claim"] = batch["claims"][0]["normalized_claim"]
        deduped = dedupe_generator_batches([batch, other])
        self.assertEqual(len(deduped["claims"]), 1)
        self.assertEqual(claim()["claim_id"], "ABI-C1")
        self.assertEqual(invariant()["invariant_id"], "ABI-I1")

    def test_pipeline_cli_progress_doctor_and_schemas(self):
        self.write_doc("docs/abi.rst", "ABI\n===\n\nStatic values must be encoded in-place.\n")
        stream = io.StringIO()
        result = run_new(self.tmp, doc_patterns=["docs/**/*.rst"], run_id="run-1", progress=ProgressLogger(stream=stream), mock=True)
        run_dir = Path(result["run_dir"])
        self.assertTrue((run_dir / "manifest.json").exists())
        self.assertIn("00-master", os.listdir(run_dir / "transcripts"))
        validate_run(run_dir)
        (run_dir / "usage_by_model.json").unlink()
        self.assertEqual(resume_run(run_dir, progress=quiet_progress())["manifest"]["status"], "completed")
        self.assertIn("pipeline: failed", format_failure_summaries([{"step": "pipeline", "message": "failed", "resumable": False}]))
        self.assertIn("pipeline: failed", format_failure_summaries({"failures": [{"step": "pipeline", "message": "failed", "resumable": True}]}))
        with self.assertRaises(ValidationError):
            run_new(self.tmp / "no-docs", doc_patterns=["docs/**/*.rst"], run_id="failed", progress=quiet_progress(), mock=True)
        self.assertFalse(run_doctor({})["ok"])
        with mock.patch("shutil.which", return_value="/bin/codex"):
            self.assertTrue(run_doctor({"CODEX_ACCESS_TOKEN": "x"})["ok"])
        self.assertFalse(schema_for("generator_batch")["additionalProperties"])
        with self.assertRaises(KeyError):
            schema_for("missing")
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = cli_main(["--quiet", "resume", str(run_dir)])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue().strip(), str(run_dir))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli_main(["resume", str(run_dir / "missing")]), 1)
            self.assertIn("specgen:", err.getvalue())
        with self.assertRaises(SystemExit):
            cli_main(["--quiet", "--verbose"])

    def test_live_pipeline_uses_injected_codex_client(self):
        self.write_doc("docs/live.rst", "Live\n====\n\nStatic values must be encoded in-place.\n\nGeneral values remain deterministic.\n")

        class FakeLiveClient:
            model = "real-test-model"

            def run(self, prompt, *, cwd, transcript_dir, purpose):
                del prompt
                Path(cwd).mkdir(parents=True, exist_ok=True)
                Path(transcript_dir).mkdir(parents=True, exist_ok=True)
                if purpose == "00-master":
                    artifact = {
                        "categories": [
                            {
                                "prefix": "DOC",
                                "name": "Documentation",
                                "description": "Documentation rules.",
                                "fragment_refs": ["U1"],
                            }
                        ],
                        "gen_fragment_refs": ["U2"],
                    }
                elif "generator-DOC" in purpose:
                    artifact = {
                        "category_id": "DOC",
                        "claims": [{"claim_id": "DOC-C1", "text": "Static in-place.", "fragment_ids": ["DOC1"]}],
                        "invariants": [{"invariant_id": "DOC-I1", "claim_id": "DOC-C1", "controlled_prose": "Static in-place.", "fragment_ids": ["DOC1"]}],
                    }
                elif "generator-GEN" in purpose:
                    artifact = {
                        "category_id": "GEN",
                        "claims": [{"claim_id": "GEN-C1", "text": "General static in-place.", "fragment_ids": ["GEN1"]}],
                        "invariants": [{"invariant_id": "GEN-I1", "claim_id": "GEN-C1", "controlled_prose": "General static in-place.", "fragment_ids": ["GEN1"]}],
                    }
                elif "reviewer-DOC" in purpose:
                    artifact = {"artifact_id": "DOC-I1", "invariant_id": "DOC-I1", "status": "accepted", "rationale": "ok", "fragment_ids": ["DOC1"]}
                elif "reviewer-GEN" in purpose:
                    artifact = {"artifact_id": "GEN-I1", "invariant_id": "GEN-I1", "status": "accepted", "rationale": "ok", "fragment_ids": ["GEN1"]}
                else:
                    artifact = {"artifact_id": "final", "status": "accepted", "rationale": "ok", "invariant_ids": ["DOC-I1", "GEN-I1"], "fragment_ids": ["DOC1", "GEN1"]}
                return {
                    "artifact": artifact,
                    "events": [{"usage": {"model": self.model, "input_tokens": 1, "cached_input_tokens": 0, "output_tokens": 1, "reasoning_tokens": 0}}],
                    "stdout": "{}\n",
                    "stderr": "",
                }

        result = run_new(self.tmp, doc_patterns=["docs/live.rst"], run_id="live", progress=quiet_progress(), codex_client=FakeLiveClient())
        run_dir = Path(result["run_dir"])
        self.assertEqual(result["usage"]["models"]["real-test-model"]["session_count"], 6)
        self.assertIn("05-holistic", os.listdir(run_dir / "transcripts"))

    def test_live_pipeline_rejects_bad_codex_artifacts(self):
        self.write_doc("docs/live.rst", "Live\n====\n\nStatic values must be encoded in-place.\n")

        class NonObjectClient:
            model = "bad-model"

            def run(self, prompt, *, cwd, transcript_dir, purpose):
                del prompt, cwd, transcript_dir, purpose
                return {"artifact": [], "events": [], "stdout": "", "stderr": ""}

        with self.assertRaises(ValidationError):
            run_new(self.tmp, doc_patterns=["docs/live.rst"], run_id="bad-object", progress=quiet_progress(), codex_client=NonObjectClient())

        class NoInvariantClient:
            model = "bad-model"

            def run(self, prompt, *, cwd, transcript_dir, purpose):
                del prompt, cwd, transcript_dir
                if purpose == "00-master":
                    artifact = {
                        "categories": [{"prefix": "DOC", "name": "Documentation", "description": "Rules.", "fragment_refs": ["U1"]}],
                        "gen_fragment_refs": [],
                    }
                else:
                    artifact = {
                        "category_id": "DOC",
                        "claims": [{"claim_id": "DOC-C1", "text": "Static.", "fragment_ids": ["DOC1"]}],
                        "invariants": [],
                    }
                return {"artifact": artifact, "events": [], "stdout": "", "stderr": ""}

        with self.assertRaises(ValidationError):
            run_new(self.tmp, doc_patterns=["docs/live.rst"], run_id="no-invariants", progress=quiet_progress(), codex_client=NoInvariantClient())

    def test_live_pipeline_helper_validation_edges(self):
        state = GatewayState([ApprovedFragment(1, "A rule.", "docs/live.rst", 1, 1)])
        session = state.session("master")
        for artifact in (
            {"categories": []},
            {"categories": ["bad"]},
            {"categories": [{"prefix": "DOC", "name": "Doc", "description": "Rules.", "fragment_refs": ["U1"]}], "gen_fragment_refs": "bad"},
        ):
            with self.assertRaises(ValidationError):
                pipeline_module._apply_master_plan(state, session, artifact)

        state_ok = GatewayState([ApprovedFragment(1, "A rule.", "docs/live.rst", 1, 1)])
        pipeline_module._apply_master_plan(
            state_ok,
            state_ok.session("master"),
            {"categories": [{"prefix": "DOC", "name": "Doc", "description": "Rules.", "fragment_refs": ["U1"]}], "gen_fragment_refs": []},
        )
        self.assertEqual(pipeline_module._invariant_contexts({"invariants": [{}, {"invariant_id": "I", "fragment_ids": ["DOC1"]}]}, "r")[0]["fragment_ids"], ["DOC1"])
        self.assertEqual(pipeline_module._fragment_ids([{"fragment_ids": ["DOC1", {"fragment_ids": ["DOC2"]}]}]), {"DOC1", "DOC2"})
        self.assertIsNone(pipeline_module._usage_from_events([{}], None))
        with mock.patch.object(pipeline_module.resource, "getrlimit", return_value=(100, pipeline_module.resource.RLIM_INFINITY)), mock.patch.object(pipeline_module.resource, "setrlimit") as setrlimit:
            pipeline_module._raise_open_file_limit_for_parallel_phase(2)
            setrlimit.assert_called_once_with(pipeline_module.resource.RLIMIT_NOFILE, (384, pipeline_module.resource.RLIM_INFINITY))
        with mock.patch.object(pipeline_module.resource, "getrlimit", return_value=(100, 300)), mock.patch.object(pipeline_module.resource, "setrlimit") as setrlimit:
            pipeline_module._raise_open_file_limit_for_parallel_phase(2)
            setrlimit.assert_called_once_with(pipeline_module.resource.RLIMIT_NOFILE, (300, 300))
        with mock.patch.object(pipeline_module.resource, "getrlimit", return_value=(1000, 2000)), mock.patch.object(pipeline_module.resource, "setrlimit") as setrlimit:
            pipeline_module._raise_open_file_limit_for_parallel_phase(2)
            setrlimit.assert_not_called()

    def test_clients_command_env_and_process_errors(self):
        command = build_codex_exec_command("prompt.txt", "out.json", cwd=self.tmp)
        self.assertIn("--sandbox", command)
        self.assertIn("--dangerously-bypass-hook-trust", command)
        self.assertIn("--skip-git-repo-check", command)
        self.assertNotIn("--output-last-message", command)
        self.assertNotIn("--model", command)
        env = codex_subprocess_env({"OPENAI_API_KEY": "secret", "CODEX_ACCESS_TOKEN": "keep", "CODEX_API_KEY": "keep2", "PATH": "p", "OTHER_TOKEN": "drop"})
        self.assertNotIn("OPENAI_API_KEY", env)
        self.assertNotIn("OTHER_TOKEN", env)
        self.assertEqual(env["CODEX_ACCESS_TOKEN"], "keep")
        self.assertEqual(env["CODEX_API_KEY"], "keep2")

        class FakeProcess:
            def __init__(self, returncode, stdout='{"event":"ok"}\n', stderr=""):
                self.returncode = returncode
                self._stdout = stdout
                self._stderr = stderr
                self.prompt = None

            def communicate(self, prompt):
                self.prompt = prompt
                return self._stdout, self._stderr

        def good_factory(cmd, **kwargs):
            self.assertNotIn("--output-last-message", cmd)
            return FakeProcess(0)

        client = CodexCliClient(process_factory=good_factory)
        result = client.run("prompt", cwd=self.tmp, transcript_dir=self.tmp / "t", purpose="p")
        self.assertEqual(result["events"], [{"event": "ok"}])

        def bad_return(cmd, **kwargs):
            return FakeProcess(9, stderr="bad")

        with self.assertRaises(CodexCliError):
            CodexCliClient(process_factory=bad_return).run("prompt", cwd=self.tmp, transcript_dir=self.tmp / "t2", purpose="p")

        configured = build_codex_exec_command(
            "prompt.txt",
            cwd=self.tmp,
            repo_root=self.tmp,
            state_path=self.tmp / "gateway-state.json",
            session_id="00-master",
            hook_policy_path=self.tmp / "hook.json",
            enabled_tools=["session.context", "fragment.list"],
        )
        self.assertIn("--config", configured)
        self.assertTrue(any("mcp_servers.specgen.command" in item for item in configured))
        self.assertTrue(any('mcp_servers.specgen.default_tools_approval_mode="approve"' in item for item in configured))
        self.assertTrue(any("hooks.PreToolUse" in item for item in configured))
        no_hook = build_codex_exec_command(
            "prompt.txt",
            cwd=self.tmp,
            repo_root=self.tmp,
            state_path=self.tmp / "gateway-state.json",
            session_id="00-master",
        )
        self.assertFalse(any("hooks.PreToolUse" in item for item in no_hook))
        self.assertEqual(clients_module._parse_final_json('```json\n{"ok": true}\n```'), {"ok": True})
        with self.assertRaises(json.JSONDecodeError):
            clients_module._parse_final_json("not json")
        self.assertEqual(clients_module._extract_fenced_json('```toml\nx\n```\n```json\n{"ok": true}\n```'), '{"ok": true}')
        self.assertIsNone(clients_module._extract_fenced_json("```json"))
        self.assertIsNone(clients_module._extract_fenced_json("```json\nx"))
        self.assertIsNone(clients_module._extract_fenced_json("no fence"))

    def test_toon_and_error_payload(self):
        text = dumps({"ref_type": "final", "fragments": ToonTable([{"fragment_id": "ABI1", "text": "a,b"}], ("fragment_id", "text")), "nested": {"empty": ""}})
        self.assertIn('ABI1,"a,b"', text)
        self.assertIn('empty: ""', text)
        self.assertEqual(ValidationError("bad", error_code="X", field="f").to_payload()["context"], {"field": "f"})

    def test_additional_validation_and_defensive_branches(self):
        self.write_doc("docs/default.rst", "Title\n=====\n\n.. _anchor:\n\nA paragraph.\n")
        self.write_doc("docs/nested/skip.rst", "Skip\n====\n")
        self.write_doc("docs/not_rst.txt", "x")
        self.assertEqual(selected_doc_paths(self.tmp, ["docs/*"]), ["docs/default.rst", "docs/not_rst.txt"])
        self.assertEqual(selected_doc_paths(self.tmp), ["docs/default.rst", "docs/nested/skip.rst"])
        self.write_doc("docs/empty-example.rst", "Title\n=====\n\nExamples\n--------\nRules\n-----\n\nVisible.\n")
        self.write_doc("docs/eof-example.rst", "Title\n=====\n\nExamples\n--------")
        parsed = parse_rst_document(self.tmp / "docs/default.rst")
        parsed_example = parse_rst_document(self.tmp / "docs/empty-example.rst")
        parse_rst_document(self.tmp / "docs/eof-example.rst")
        self.assertIn("A paragraph.", [fragment.text for fragment in parsed.fragments])
        self.assertEqual([fragment.text for fragment in parsed_example.fragments], ["Visible."])
        self.assertTrue(any(block.reason == "rst-scaffold" for block in parsed.ignored_blocks))
        self.assertIsNone(parse_rst_document.__globals__["_heading_level"](["only"], 0))
        self.assertIsNone(parse_rst_document.__globals__["_heading_level"](["", "==="], 0))
        self.assertFalse(parse_rst_document.__globals__["_is_indented"]("plain"))

        with self.assertRaises(ValidationError):
            GatewayState([ApprovedFragment(1, "a", "p", 1, 1), ApprovedFragment(1, "b", "p", 2, 2)])
        state = self.categorized_state()
        for args in (("bad",), ("generator",), ("reviewer",), ("holistic",)):
            with self.assertRaises(ValidationError):
                state.session(*args)
        master = state.session("master")
        for params in (
            {"prefix": "EV", "name": "", "description": "x"},
            {"prefix": "EV", "name": "x", "description": ""},
            {"prefix": "EV", "name": "x", "description": "x", "extra": "no"},
        ):
            with self.assertRaises(ValidationError):
                state.create_category(master, params)
        for params in (
            {"category_id": "NO", "fragment_refs": ["U1"]},
            {"category_id": "ABI", "fragment_refs": []},
            {"category_id": "ABI", "fragment_refs": [1]},
        ):
            with self.assertRaises(ValidationError):
                state.assign_fragments(master, params)
        with self.assertRaises(ValidationError):
            state.list_fragments(master, {"category_ids": None})
        self.assertEqual(state.list_fragments(master)["ref_type"], "final")
        with self.assertRaises(ValidationError):
            state.read_fragment(master, {"fragment_id": None})
        with self.assertRaises(ValidationError):
            state.read_fragment(master, [])
        with self.assertRaises(ValidationError):
            state.read_fragment(master, {})
        with self.assertRaises(ValidationError):
            state.submit_artifact(master, {"artifact_kind": "", "artifact": {}})
        with self.assertRaises(ValidationError):
            state.submit_artifact(master, {"artifact_kind": "x", "artifact": []})
        with self.assertRaises(ValidationError):
            state.submit_artifact(master, {"artifact_kind": "generator_batch", "artifact": {"category_id": "ABI", "claims": [], "invariants": [], "fragment_ids": ["ABI1"]}})
        generator = state.session("generator", category_id="ABI")
        with self.assertRaises(ValidationError):
            state.submit_artifact(generator, {"artifact_kind": "generator_batch", "artifact": {"category_id": "ABI", "claims": "bad", "invariants": [], "fragment_ids": ["ABI1"]}})
        with self.assertRaises(ValidationError):
            state.submit_artifact(generator, {"artifact_kind": "generator_batch", "artifact": {"category_id": "ABI", "claims": [{"claim_id": "C"}, {"claim_id": "C"}], "invariants": [], "fragment_ids": ["ABI1"]}})
        reviewer_session = state.session("reviewer", fragment_allowlist=["ABI1"])
        with self.assertRaises(ValidationError):
            state.submit_artifact(generator, {"artifact_kind": "review", "artifact": {"artifact_id": "", "fragment_ids": ["ABI1"]}})
        with self.assertRaises(ValidationError):
            state.submit_artifact(reviewer_session, {"artifact_kind": "review", "artifact": {"artifact_id": "no-cites"}})
        self.assertEqual(state.submit_artifact(reviewer_session, {"artifact_kind": "review", "artifact": {"invariant_id": "R2", "status": "accepted", "fragment_ids": ["ABI1"]}})["status"], "stored")
        with self.assertRaises(ValidationError):
            state.submit_artifact(reviewer_session, {"artifact_kind": "review", "artifact": {"artifact_id": "single", "fragment_id": "ABI1"}})
        with self.assertRaises(ValidationError):
            state.submit_artifact(reviewer_session, {"artifact_kind": "review", "artifact": {"artifact_id": "nested", "citations": [{"fragment_id": "ABI1"}]}})
        no_store_submit = GatewayState([ApprovedFragment(1, "a", "p", 1, 1)])
        no_store_master = no_store_submit.session("master")
        no_store_submit.assign_fragments(no_store_master, {"category_id": "GEN", "fragment_refs": ["U1"]})
        no_store_reviewer = no_store_submit.session("reviewer", fragment_allowlist=["GEN1"])
        self.assertEqual(no_store_submit.submit_artifact(no_store_reviewer, {"artifact_kind": "review", "artifact": {"invariant_id": "r", "status": "accepted", "fragment_ids": ["GEN1"]}})["status"], "stored")
        state.register_session(state.session("master", session_id="00-master", context={"task": "categorize"}))
        store = GatewayStateStore(self.tmp / "gateway-state.json", artifact_store=state.artifact_store)
        store.initialize(state)
        loaded = store.load()
        self.assertEqual(loaded.session_from_id("00-master").context["task"], "categorize")
        self.assertIn("fragments", loaded.list_fragments(loaded.session("master")))
        state.submit_artifact(
            generator,
            {
                "artifact_kind": "generator_batch",
                "artifact": {
                    "category_id": "ABI",
                    "claims": [{"claim_id": "C-ok", "fragment_ids": ["ABI1"]}],
                    "invariants": [{"invariant_id": "I-ok", "claim_id": "C-ok", "fragment_ids": ["ABI1"]}],
                },
            },
        )
        reloaded = GatewayState(
            [ApprovedFragment(1, "Static values must be encoded in-place.", "docs/abi.rst", 1, 1)],
            artifact_store=state.artifact_store,
        )
        self.assertEqual(reloaded.get_artifact(reloaded.session("master"), {"artifact_kind": "generator_batch", "artifact_id": "ABI"})["artifact"]["category_id"], "ABI")
        no_store = GatewayState([ApprovedFragment(1, "a", "p", 1, 1)])
        with self.assertRaises(ValidationError):
            no_store.get_artifact(no_store.session("master"), {"artifact_kind": "x", "artifact_id": "y"})
        with self.assertRaises(ValidationError):
            state.get_artifact(master, {"artifact_kind": "", "artifact_id": "x"})
        missing_category = no_store.session("generator", category_id="NO")
        self.assertEqual(no_store.list_fragments(missing_category)["fragments"].rows, [])

        server = SpecgenMCPServer(state, master)
        self.assertIn("error", json.loads(server.handle("[]")))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":1,"method":"initialize","params":[]}')))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":2,"method":"tools/list","params":[]}')))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":3,"method":"tools/list","params":{"x":1}}')))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":4,"method":"tools/call","params":[]}')))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":40,"method":"tools/call","params":{"name":"fragment.list"}}')))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":41,"method":"tools/call","params":{"name":"fragment.list","arguments":{},"extra":1}}')))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":5,"method":"tools/call","params":{"name":"","arguments":{}}}')))
        self.assertIn("error", json.loads(server.handle('{"jsonrpc":"2.0","id":6,"method":"tools/call","params":{"name":"fragment.list","arguments":[]}}')))
        self.assertIn("serverInfo", json.loads(server.handle('{"jsonrpc":"2.0","id":7,"method":"initialize","params":null}'))["result"])

        policy = HookPolicy(self.tmp, ["docs/default.rst"], run_id="r")
        self.assertTrue(policy.evaluate(self.tmp / "docs/not-selected.rst").allowed)
        self.assertTrue(policy.evaluate({"input": {"path": "docs/not-selected.rst"}}).allowed)
        self.assertTrue(policy.evaluate({"tool_input": []}).allowed)
        self.assertTrue(policy.evaluate({}).allowed)

        with self.assertRaises(ValidationError):
            validate_category_plan([], [])
        with self.assertRaises(ValidationError):
            validate_category_plan({"bad": []}, [])
        with self.assertRaises(ValidationError):
            validate_category_plan({"categories": []}, [])
        with self.assertRaises(ValidationError):
            validate_category_plan({"categories": ["bad"]}, [])
        bad_cat = category_assignment()
        bad_cat["category_id"] = ""
        with self.assertRaises(ValidationError):
            validate_category_plan({"categories": [bad_cat]}, ["docs/example.rst"])
        for replacement in ([], ["docs/missing.rst"]):
            bad = category_assignment(doc_paths=replacement)
            with self.assertRaises(ValidationError):
                validate_category_plan({"categories": [bad]}, ["docs/example.rst"])
        dup = {"categories": [category_assignment(), category_assignment()]}
        with self.assertRaises(ValidationError):
            validate_category_plan(dup, ["docs/example.rst"])
        with self.assertRaises(ValidationError):
            validate_generator_batch([])
        with self.assertRaises(ValidationError):
            validate_generator_batch({"category_id": "ABI"})
        with self.assertRaises(ValidationError):
            validate_generator_batch({"category_id": "ABI", "claims": {}, "invariants": []})
        with self.assertRaises(ValidationError):
            validate_generator_batch({"category_id": "ABI", "claims": [{"x": "y"}], "invariants": []})
        validate_generator_batch(generator_batch_output())
        with self.assertRaises(ValidationError):
            validate_generator_batch_citations({"claims": [{"source_spans": ["bad"]}], "invariants": []}, ["docs/example.rst"])
        validate_generator_batch_citations(generator_batch_output(), ["docs/example.rst"], [IgnoredBlock("docs/example.rst", 100, 101, "hidden")])
        with self.assertRaises(ValidationError):
            validate_run(self.tmp / "missing")
        empty_run = self.tmp / "empty-run"
        empty_run.mkdir()
        with self.assertRaises(ValidationError):
            validate_run(empty_run)

        logger = RunLogger(self.tmp / "run-events", "r")
        with logger.step(1, "ok"):
            pass
        with self.assertRaises(SpecgenError):
            logger._append("bad", {})
        logger.close()
        clean_logger = RunLogger(self.tmp / "run-events", "r")
        clean_logger.close()
        empty_events = self.tmp / "empty-events"
        empty_events.mkdir()
        (empty_events / "events.jsonl").write_text("", encoding="utf-8")
        empty_logger = RunLogger(empty_events, "r")
        empty_logger.close()
        schedule = plan_transcript_labels([], [], include_holistic=False)
        self.assertEqual(schedule.labels(), ["00-master"])
        unknown_dir = self.tmp / "unknown-usage"
        tr = TranscriptRecorder(unknown_dir, "r", "00-master", "master")
        tr.end({"input_tokens": 1, "cached_input_tokens": 0, "output_tokens": 2, "reasoning_tokens": None, "total_tokens": 4})
        self.assertIn("unknown", aggregate_usage(unknown_dir)["models"])

        out = io.StringIO()
        quiet_progress().log("hidden")
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli_main(["doctor"]), 1)
        run_stdout = io.StringIO()
        with mock.patch("specgen.cli.run_new", return_value={"run_dir": "fake-run", "usage": {"models": {}, "unavailable_sessions": []}}) as run_mock:
            with contextlib.redirect_stdout(run_stdout), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli_main(["--quiet", "run", "--repo-root", str(self.tmp), "--doc", "docs/default.rst", "--run-id", "cli-run"]), 0)
            self.assertNotIn("model", run_mock.call_args.kwargs)
        with mock.patch("specgen.cli.run_new", side_effect=RuntimeError("generic")):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(cli_main(["run", "--repo-root", str(self.tmp)]), 1)
                self.assertIn("generic", err.getvalue())

        MarkdownArtifactStore(self.tmp / "twice")
        MarkdownArtifactStore(self.tmp / "twice")
        self.assertNotIn("--output-last-message", build_codex_exec_command("p", "o"))
        class FakeProcess:
            returncode = 0
            def communicate(self, prompt):
                del prompt
                return "\nnot-json\n[]\n{\"ok\":true}\n", ""
        def non_object_output(cmd, **kwargs):
            return FakeProcess()
        self.assertEqual(CodexCliClient(process_factory=non_object_output).run("p", cwd=self.tmp, transcript_dir=self.tmp / "non-object", purpose="p")["events"], [{"ok": True}])

        toon = dumps({
            "plain_list": ["x", 1, True, False, None],
            "objects": [{"a": 1}, {"a": 2}],
            "nonuniform": [{"a": 1}, {"b": 2}],
            "nested": {"quoted": " line\n\t\"x\"", "newline": "a\nb"},
        })
        self.assertIn("plain_list[5]:", toon)
        self.assertIn("objects[2]{a}:", toon)
        self.assertIn("nonuniform[2]:", toon)
        self.assertIn("true", toon)
        self.assertEqual(SpecgenError("plain").to_payload(), {"error_code": "SPECGEN_ERROR", "message": "plain"})

    def test_mcp_durable_hook_resume_and_new_validation_edges(self):
        state = GatewayState([
            ApprovedFragment(1, "A rule.", "docs/a.rst", 2, 3),
            ApprovedFragment(2, "B rule.", "docs/b.rst", 4, 4),
        ])
        master = state.session("master")
        state.create_category(master, {"prefix": "A", "name": "A", "description": "A rules."})
        state.assign_fragments(master, {"category_id": "A", "fragment_refs": ["U1"]})
        with self.assertRaises(ValidationError):
            state.assign_fragments(master, {"category_id": "GEN", "fragment_refs": ["U1"]})
        state.assign_fragments(master, {"category_id": "GEN", "fragment_refs": ["U2"]})
        with self.assertRaises(ValidationError):
            state.register_session(state.session("master"))
        with self.assertRaises(ValidationError):
            state.session_from_id("missing")
        with self.assertRaises(ValidationError):
            state.session_context(master, {"x": 1})
        generator = state.session("generator", category_id="A")
        for bad in (
            {"category_id": "A", "claims": [{"claim_id": "", "fragment_ids": ["A1"]}], "invariants": []},
            {"category_id": "A", "claims": [{"claim_id": "C", "fragment_ids": []}], "invariants": []},
            {"category_id": "A", "claims": [{"claim_id": "C", "fragment_ids": ["A1"]}], "invariants": [{"invariant_id": "", "claim_id": "C", "fragment_ids": ["A1"]}]},
            {"category_id": "A", "claims": [{"claim_id": "C", "fragment_ids": ["A1"]}], "invariants": [{"invariant_id": "I", "claim_id": "C", "fragment_ids": ["A1"]}, {"invariant_id": "I", "claim_id": "C", "fragment_ids": ["A1"]}]},
            {"category_id": "A", "claims": [{"claim_id": "C", "fragment_ids": ["A1"], "path": "docs/a.rst"}], "invariants": []},
            {"category_id": "A", "claims": [{"claim_id": "C", "fragment_ids": ["BAD1"]}], "invariants": [{"invariant_id": "I", "claim_id": "C", "fragment_ids": ["BAD1"]}]},
            {"category_id": "A", "claims": [{"claim_id": "C", "fragment_ids": ["GEN1"]}], "invariants": [{"invariant_id": "I", "claim_id": "C", "fragment_ids": ["GEN1"]}]},
        ):
            with self.assertRaises(ValidationError):
                state.submit_artifact(generator, {"artifact_kind": "generator_batch", "artifact": bad})
        with self.assertRaises(ValidationError):
            state.submit_artifact(master, {"artifact_kind": "review", "artifact": {"invariant_id": "I", "status": "accepted", "fragment_ids": ["A1"]}})
        reviewer = state.session("reviewer", fragment_allowlist=["A1"])
        with self.assertRaises(ValidationError):
            state.submit_artifact(reviewer, {"artifact_kind": "review", "artifact": {"invariant_id": "I", "status": "bad", "fragment_ids": ["A1"]}})
        with self.assertRaises(ValidationError):
            state.submit_artifact(master, {"artifact_kind": "holistic", "artifact": {"artifact_id": "final", "status": "accepted", "invariant_ids": ["I"], "fragment_ids": ["A1"]}})
        holistic = state.session("holistic", fragment_allowlist=["A1"])
        for bad in (
            {"artifact_id": "no", "status": "accepted", "invariant_ids": ["I"], "fragment_ids": ["A1"]},
            {"artifact_id": "final", "status": "bad", "invariant_ids": ["I"], "fragment_ids": ["A1"]},
            {"artifact_id": "final", "status": "accepted", "invariant_ids": [1], "fragment_ids": ["A1"]},
        ):
            with self.assertRaises(ValidationError):
                state.submit_artifact(holistic, {"artifact_kind": "holistic", "artifact": bad})
        with self.assertRaises(ValidationError):
            state.submit_artifact(master, {"artifact_kind": "x", "artifact": {"artifact_id": "", "fragment_ids": ["A1"]}})
        with self.assertRaises(ValidationError):
            state.submit_artifact(master, {"artifact_kind": "x", "artifact": {"artifact_id": "x"}})
        self.assertEqual(state.submit_artifact(master, {"artifact_kind": "x", "artifact": {"category_id": "x", "fragment_ids": ["A1"]}})["artifact_kind"], "x")
        self.assertFalse(GatewayState([ApprovedFragment(1, "x", "p", 1, 1)]).has_artifact("x", "y"))
        self.assertEqual(GatewayState([ApprovedFragment(1, "x", "p", 1, 1)]).artifact_refs(), {})
        corrupt_store_state = GatewayState([ApprovedFragment(1, "x", "p", 1, 1)], artifact_store=MarkdownArtifactStore(self.tmp / "corrupt-store"))
        (corrupt_store_state.artifact_store.index_path).write_text("not-json", encoding="utf-8")
        self.assertEqual(corrupt_store_state.artifact_refs(), {})
        no_gen = GatewayState.from_snapshot({
            "fragments": [{"uid": 1, "text": "x", "source_path": "p", "start_line": 1, "end_line": 1}],
            "categories": [],
        })
        self.assertIn("GEN", no_gen.categories)

        store = GatewayStateStore(self.tmp / "gateway-state.json", artifact_store=state.artifact_store)
        state.register_session(state.session("generator", session_id="01-generator-A", category_id="A", context={"task": "generate"}))
        store.initialize(state)
        durable_server = SpecgenMCPServer(store, state.session_from_id("01-generator-A"))
        context = json.loads(durable_server.handle('{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"session.context","arguments":{}}}'))
        self.assertIn("task: generate", context["result"]["content"][0]["text"])
        submitted = json.loads(durable_server.handle('{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"artifact.submit","arguments":{"artifact_kind":"generator_batch","artifact":{"category_id":"A","claims":[{"claim_id":"C","fragment_ids":["A1"]}],"invariants":[{"invariant_id":"I","claim_id":"C","fragment_ids":["A1"]}]}}}}'))
        self.assertFalse(submitted["result"]["isError"])
        reloaded_without_receipt = GatewayState.from_snapshot(store.load().to_snapshot(), artifact_store=state.artifact_store)
        reloaded_without_receipt.receipts = {}
        self.assertTrue(reloaded_without_receipt.has_artifact("generator_batch", "A"))
        missing_store = GatewayStateStore(self.tmp / "missing-state.json")
        with self.assertRaises(ValidationError):
            missing_store.load()
        bad_state = self.tmp / "bad-state.json"
        bad_state.write_text("[]", encoding="utf-8")
        with self.assertRaises(ValidationError):
            GatewayStateStore(bad_state).load()

        policy_file = write_hook_policy(self.tmp / "hook.json", HookPolicy(self.tmp, ["docs/a.rst"], run_id="r"))
        stdin = io.StringIO('{"tool_name":"Bash"}')
        stdout = io.StringIO()
        with mock.patch("sys.stdin", stdin), contextlib.redirect_stdout(stdout):
            self.assertEqual(run_hook(["--policy", str(policy_file)]), 0)
        self.assertIn('"permissionDecision":"deny"', stdout.getvalue())
        stdout = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("not-json")), contextlib.redirect_stdout(stdout):
            self.assertEqual(run_hook(["--policy", str(policy_file)]), 0)
        self.assertIn('"permissionDecision":"allow"', stdout.getvalue())
        stdout = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("[]")), contextlib.redirect_stdout(stdout):
            self.assertEqual(run_hook(["--policy", str(policy_file)]), 0)
        self.assertIn('"permissionDecision":"allow"', stdout.getvalue())

        stdout = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n{"jsonrpc":"2.0","method":"notifications/initialized","params":{}}\n')), contextlib.redirect_stdout(stdout):
            self.assertEqual(run_stdio(["--state", str(store.state_path), "--session-id", "01-generator-A"]), 0)
        self.assertIn('"serverInfo"', stdout.getvalue())
        reviewer_tools = json.loads(SpecgenMCPServer(state, state.session("reviewer", fragment_allowlist=["A1"])).handle('{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'))
        self.assertIn("artifact.get", [tool["name"] for tool in reviewer_tools["result"]["tools"]])
        reviewer_init = json.loads(SpecgenMCPServer(state, state.session("reviewer", fragment_allowlist=["A1"])).handle('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'))
        self.assertIn("Review only the invariant", reviewer_init["result"]["instructions"])
        holistic_tools = json.loads(SpecgenMCPServer(state, state.session("holistic", fragment_allowlist=["A1"])).handle('{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'))
        self.assertIn("artifact.get", [tool["name"] for tool in holistic_tools["result"]["tools"]])
        holistic_init = json.loads(SpecgenMCPServer(state, state.session("holistic", fragment_allowlist=["A1"])).handle('{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}'))
        self.assertIn("Resolve final status", holistic_init["result"]["instructions"])
        with mock.patch("specgen.cli.run_stdio", return_value=0):
            self.assertEqual(cli_main(["mcp-server", "--state", str(store.state_path), "--session-id", "01-generator-A"]), 0)
        with mock.patch("specgen.cli.run_hook", return_value=0):
            self.assertEqual(cli_main(["hook", "--policy", str(policy_file)]), 0)

        with self.assertRaises(ValidationError):
            pipeline_module._validate_expected_artifact(store, ("review", "missing"))
        self.assertEqual([row["fragment_id"] for row in store.load().list_fragments(store.load().session("reviewer", fragment_allowlist=["A1"]))["fragments"].rows], ["A1"])
        self.assertEqual(store.load().submit_artifact(store.load().session("master"), {"artifact_kind": "nested", "artifact": {"artifact_id": "nested", "fragment_ids": [{"fragment_ids": ["A1"]}]}})["status"], "stored")
        pipeline_module._apply_legacy_fake_artifact_if_present({}, store, "01-generator-A")
        self.assertEqual(pipeline_module._fragment_text_rows(store.load(), ["A1"])[0]["text"], "A rule.")
        self.assertEqual(pipeline_module._enabled_tools_for("holistic")[-1], "artifact.submit")
        self.assertEqual(pipeline_module._enabled_tools_for("unknown"), ["session.context"])
        self.assertEqual(pipeline_module._audit_map(GatewayState([])), "_No final fragments._")
        plan_state = GatewayState([ApprovedFragment(1, "x", "p", 1, 1)])
        with self.assertRaises(ValidationError):
            pipeline_module._apply_master_plan(plan_state, plan_state.session("master"), {"categories": [{"prefix": "A", "name": "A", "description": "A", "fragment_refs": "bad"}]})
        empty_category_state = GatewayState([ApprovedFragment(1, "x", "p", 1, 1)])
        pipeline_module._apply_master_plan(
            empty_category_state,
            empty_category_state.session("master"),
            {"categories": [{"prefix": "A", "name": "A", "description": "A", "fragment_refs": []}], "gen_fragment_refs": ["U1"]},
        )
        self.assertEqual([row["fragment_id"] for row in empty_category_state.list_fragments(empty_category_state.session("master"))["fragments"].rows], ["GEN1"])
        cross_dup_state = GatewayState([ApprovedFragment(1, "x", "p", 1, 1)])
        with self.assertRaises(ValidationError):
            pipeline_module._apply_master_plan(
                cross_dup_state,
                cross_dup_state.session("master"),
                {"categories": [{"prefix": "A", "name": "A", "description": "A", "fragment_refs": ["U1"]}, {"prefix": "B", "name": "B", "description": "B", "fragment_refs": ["U1"]}]},
            )
        dup_state = GatewayState([ApprovedFragment(1, "x", "p", 1, 1), ApprovedFragment(2, "y", "p", 2, 2)])
        with self.assertRaises(ValidationError):
            pipeline_module._apply_master_plan(
                dup_state,
                dup_state.session("master"),
                {"categories": [{"prefix": "A", "name": "A", "description": "A", "fragment_refs": ["U1"]}], "gen_fragment_refs": ["U1"]},
            )
        missing_gateway_run = self.tmp / "specgen-data" / "runs" / "missing-gateway"
        missing_gateway_run.mkdir(parents=True)
        write_manifest = {"run_id": "missing-gateway", "run_dir": str(missing_gateway_run), "repo_root": str(self.tmp), "doc_paths": [], "doc_patterns": []}
        (missing_gateway_run / "manifest.json").write_text(json.dumps(write_manifest), encoding="utf-8")
        with self.assertRaises(ValidationError):
            resume_run(missing_gateway_run, progress=quiet_progress())

        self.write_doc("docs/resume.rst", "Resume\n======\n\nA rule.\n\nB rule.\n")

        class FailingAfterArtifactClient:
            model = "resume-model"

            def run(self, prompt, *, cwd, transcript_dir, purpose, state_path=None, session_id=None, **kwargs):
                del prompt, cwd, transcript_dir, kwargs
                if purpose == "00-master":
                    return {
                        "artifact": {
                            "categories": [{"prefix": "A", "name": "A", "description": "A.", "fragment_refs": ["U1"]}],
                            "gen_fragment_refs": ["U2"],
                        },
                        "events": [{"usage": {"model": self.model, "input_tokens": 1, "cached_input_tokens": 0, "output_tokens": 1, "reasoning_tokens": 0}}],
                        "stdout": "",
                        "stderr": "",
                    }
                if "generator-A" in purpose:
                    with GatewayStateStore(state_path).transaction(write=True) as saved:
                        session = saved.session_from_id(session_id)
                        saved.submit_artifact(session, {"artifact_kind": "generator_batch", "artifact": {"category_id": "A", "claims": [{"claim_id": "A-C", "fragment_ids": ["A1"]}], "invariants": [{"invariant_id": "A-I", "claim_id": "A-C", "fragment_ids": ["A1"]}]}})
                    raise CodexCliError("boom")
                if "generator-GEN" in purpose:
                    return {"artifact": {"category_id": "GEN", "claims": [{"claim_id": "G-C", "fragment_ids": ["GEN1"]}], "invariants": [{"invariant_id": "G-I", "claim_id": "G-C", "fragment_ids": ["GEN1"]}]}, "events": [], "stdout": "", "stderr": ""}
                raise AssertionError("phase should fail before review")

        with self.assertRaises(CodexCliError):
            run_new(self.tmp, doc_patterns=["docs/resume.rst"], run_id="resume", progress=quiet_progress(), codex_client=FailingAfterArtifactClient())
        run_dir = self.tmp / "specgen-data" / "runs" / "resume"

        class ResumeClient:
            model = "resume-model"

            def run(self, prompt, *, cwd, transcript_dir, purpose, **kwargs):
                del prompt, cwd, transcript_dir, kwargs
                if "generator-A" in purpose:
                    raise AssertionError("stored artifact should be reused")
                if "generator-GEN" in purpose:
                    artifact = {"category_id": "GEN", "claims": [{"claim_id": "G-C", "fragment_ids": ["GEN1"]}], "invariants": [{"invariant_id": "G-I", "claim_id": "G-C", "fragment_ids": ["GEN1"]}]}
                elif "reviewer-A-I" in purpose:
                    artifact = {"invariant_id": "A-I", "status": "accepted", "fragment_ids": ["A1"]}
                elif "reviewer-G-I" in purpose:
                    artifact = {"invariant_id": "G-I", "status": "accepted", "fragment_ids": ["GEN1"]}
                else:
                    artifact = {"artifact_id": "final", "status": "accepted", "invariant_ids": ["A-I", "G-I"], "fragment_ids": ["A1", "GEN1"]}
                return {"artifact": artifact, "events": [{"usage": {"model": self.model, "input_tokens": 1, "cached_input_tokens": 0, "output_tokens": 1, "reasoning_tokens": 0}}], "stdout": "", "stderr": ""}

        resumed = resume_run(run_dir, progress=quiet_progress(), codex_client=ResumeClient())
        self.assertEqual(resumed["manifest"]["status"], "completed")
        self.assertIn("| A1 | docs/resume.rst | 4 |", (run_dir / "report.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
