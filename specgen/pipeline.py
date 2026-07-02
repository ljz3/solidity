"""End-to-end specgen pipeline."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import OrderedDict
from datetime import datetime, timezone
import json
from pathlib import Path
import resource
import tempfile
import time
from typing import Any, Iterable, Mapping
from uuid import uuid4

from .clients import CodexCliClient
from .docs import parse_rst_document, selected_doc_paths
from .errors import CodexCliError, SpecgenError, ValidationError
from .hooks import HookPolicy, write_hook_policy
from .models import ApprovedFragment, validate_generator_batch_citations, validate_run
from .progress import ProgressLogger
from .runtime import RunLogger, TranscriptRecorder, aggregate_usage, format_usage_summary, plan_transcript_labels, write_json_atomic
from .state import GatewayState, GatewayStateStore, MCPSession
from .storage import MarkdownArtifactStore


def run_new(
    repo_root: str | Path,
    *,
    doc_patterns: Iterable[str] | None = None,
    run_id: str | None = None,
    progress: ProgressLogger | None = None,
    mock: bool = False,
    codex_client: CodexCliClient | None = None,
) -> dict[str, Any]:
    root = Path(repo_root)
    run_id = run_id or "run-" + uuid4().hex[:12]
    run_dir = root / "specgen-data" / "runs" / run_id
    artifact_store = MarkdownArtifactStore(run_dir / "artifacts-md")
    state_store = GatewayStateStore(run_dir / "gateway-state.json", artifact_store=artifact_store)
    logger = RunLogger(run_dir, run_id)
    progress = progress or ProgressLogger()
    failures: list[dict[str, Any]] = []
    try:
        progress.step(1, "select-docs")
        start = time.time()
        paths = selected_doc_paths(root, doc_patterns)
        if not paths:
            raise ValidationError("no documentation paths selected")
        logger.pipeline_step_completed(1, "select-docs", start, time.time())

        progress.step(2, "parse-docs")
        start = time.time()
        documents = [parse_rst_document(root / path, repo_root=root, uid_start=1) for path in paths]
        state = GatewayState.from_documents(documents, artifact_store=artifact_store)
        state_store.initialize(state)
        write_json_atomic(
            run_dir / "manifest.json",
            {
                "run_id": run_id,
                "run_dir": str(run_dir),
                "repo_root": str(root),
                "status": "running",
                "doc_patterns": list(doc_patterns or ("docs/**/*.rst",)),
                "doc_paths": paths,
                "fragments": len(state.fragments),
                "failures": failures,
            },
        )
        logger.pipeline_step_completed(2, "parse-docs", start, time.time())

        if mock:
            return _run_mock_pipeline(root, run_id, run_dir, paths, state, state_store, logger, progress, failures)
        return _run_live_pipeline(
            root,
            run_id,
            run_dir,
            paths,
            state_store,
            logger,
            progress,
            failures,
            codex_client or CodexCliClient(),
            doc_patterns=list(doc_patterns or ("docs/**/*.rst",)),
        )
    except Exception as exc:
        failures.append({"step": "pipeline", "message": str(exc), "resumable": True})
        manifest_path = run_dir / "manifest.json"
        if manifest_path.exists():
            failed_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        else:
            failed_manifest = {"run_id": run_id, "run_dir": str(run_dir), "repo_root": str(root)}
        failed_manifest.update({"status": "failed", "failures": failures})
        write_json_atomic(manifest_path, failed_manifest)
        logger.error(type(exc).__name__, str(exc))
        raise
    finally:
        logger.close()


def _run_mock_pipeline(
    root: Path,
    run_id: str,
    run_dir: Path,
    paths: list[str],
    state: GatewayState,
    state_store: GatewayStateStore,
    logger: RunLogger,
    progress: ProgressLogger,
    failures: list[dict[str, Any]],
) -> dict[str, Any]:
    del root
    progress.step(3, "master")
    start = time.time()
    master_label = "00-master"
    logger.session_started("master", master_label)
    master = TranscriptRecorder(run_dir, run_id, master_label, "master", model="fake-codex")
    master.record("user_prompt", {"message": "Categorize approved MCP fragments."})
    master_session = state.session("master", session_id=master_label, context={"doc_paths": paths, "doc_count": len(paths)})
    state.register_session(master_session)
    state.create_category(master_session, {"prefix": "DOC", "name": "Documentation", "description": "Selected normative documentation."})
    refs = [fragment.temporary_ref for fragment in state.fragments.values()]
    state.assign_fragments(master_session, {"category_id": "DOC", "fragment_refs": refs})
    state_store.initialize(state)
    master.write_streams("", "")
    master.end(_usage("fake-codex", 10, 0, 4, 0), status="completed")
    logger.session_ended("master", master_label, "completed", start, time.time())
    state.validate_all_fragments_assigned()
    logger.pipeline_step_completed(3, "master", start, time.time())

    schedule = plan_transcript_labels(["DOC"], ["DOC-I1"])

    progress.step(4, "generator")
    start = time.time()
    gen_label = schedule.generators["DOC"]
    logger.session_started("generator", gen_label, assigned_category_id="DOC")
    generator = TranscriptRecorder(run_dir, run_id, gen_label, "generator", model="fake-codex", category_id="DOC")
    generator.record("user_prompt", {"message": "Generate artifacts from assigned fragments."})
    gen_session = state.session("generator", session_id=gen_label, category_id="DOC", context={"category_id": "DOC"})
    state.register_session(gen_session)
    fragment_rows = state.list_fragments(gen_session)["fragments"].rows
    first_fragment_id = fragment_rows[0]["fragment_id"]
    batch = _fake_generator_batch("DOC", first_fragment_id)
    receipt = state.submit_artifact(gen_session, {"artifact_kind": "generator_batch", "artifact": batch})
    state_store.initialize(state)
    generator.record("assistant_message", {"receipt_id": receipt["receipt_id"]})
    generator.write_streams("", "")
    generator.end(_usage("fake-codex", 20, 0, 8, 0), status="completed")
    logger.session_ended("generator", gen_label, "completed", start, time.time(), assigned_category_id="DOC")
    logger.pipeline_step_completed(4, "generator", start, time.time())

    progress.step(5, "reviewer")
    start = time.time()
    review_label = schedule.reviewers["DOC-I1"]
    logger.session_started("reviewer", review_label, fragment_allowlist=[first_fragment_id])
    reviewer = TranscriptRecorder(run_dir, run_id, review_label, "reviewer", model="fake-codex", fragment_allowlist=[first_fragment_id])
    reviewer.record("user_prompt", {"message": "Review cited invariant."})
    review_session = state.session(
        "reviewer",
        session_id=review_label,
        fragment_allowlist=[first_fragment_id],
        context={"invariant_id": "DOC-I1", "generator_artifact_id": "DOC"},
    )
    state.register_session(review_session)
    review = {"artifact_id": "DOC-I1", "invariant_id": "DOC-I1", "status": "accepted", "fragment_ids": [first_fragment_id]}
    state.submit_artifact(review_session, {"artifact_kind": "review", "artifact": review})
    state_store.initialize(state)
    reviewer.write_streams("", "")
    reviewer.end(_usage("fake-codex", 8, 0, 3, 0), status="completed")
    logger.session_ended("reviewer", review_label, "completed", start, time.time(), fragment_allowlist=[first_fragment_id])
    logger.pipeline_step_completed(5, "reviewer", start, time.time())

    progress.step(6, "holistic")
    start = time.time()
    holistic_label = schedule.holistic or "03-holistic"
    logger.session_started("holistic", holistic_label, fragment_allowlist=[first_fragment_id])
    holistic = TranscriptRecorder(run_dir, run_id, holistic_label, "holistic", model="fake-codex", fragment_allowlist=[first_fragment_id])
    holistic_session = state.session(
        "holistic",
        session_id=holistic_label,
        fragment_allowlist=[first_fragment_id],
        context={"invariant_ids": ["DOC-I1"], "review_artifact_ids": ["DOC-I1"]},
    )
    state.register_session(holistic_session)
    final = {"artifact_id": "final", "status": "accepted", "fragment_ids": [first_fragment_id], "invariant_ids": ["DOC-I1"]}
    state.submit_artifact(holistic_session, {"artifact_kind": "holistic", "artifact": final})
    state_store.initialize(state)
    holistic.write_streams("", "")
    holistic.end(_usage("fake-codex", 6, 0, 2, 0), status="completed")
    logger.session_ended("holistic", holistic_label, "completed", start, time.time(), fragment_allowlist=[first_fragment_id])
    logger.pipeline_step_completed(6, "holistic", start, time.time())

    return _finalize_run(run_id, run_dir, paths, state, logger, progress, failures)


def _run_live_pipeline(
    root: Path,
    run_id: str,
    run_dir: Path,
    paths: list[str],
    state_store: GatewayStateStore,
    logger: RunLogger,
    progress: ProgressLogger,
    failures: list[dict[str, Any]],
    client: CodexCliClient,
    *,
    doc_patterns: list[str],
) -> dict[str, Any]:
    progress.step(3, "master")
    master_start = time.time()
    with state_store.transaction(write=True) as state:
        if not state.all_fragments_assigned():
            master_session = state.session(
                "master",
                session_id="00-master",
                context={"doc_patterns": doc_patterns, "doc_paths": paths, "doc_count": len(paths)},
            )
            state.register_session(master_session)
    if not state_store.load().all_fragments_assigned():
        _run_codex_session(
            client,
            root,
            run_dir,
            run_id,
            state_store,
            logger,
            "master",
            "00-master",
            _master_prompt(doc_patterns, paths),
            expected_artifact=None,
            selected_doc_paths=paths,
        )
    state = state_store.load()
    state.validate_all_fragments_assigned()
    logger.pipeline_step_completed(3, "master", master_start, time.time())

    category_ids = [category_id for category_id, category in state.categories.items() if category.assignments]
    schedule = plan_transcript_labels(category_ids)

    progress.step(4, "generator")
    generator_start = time.time()
    generator_tasks = []
    with state_store.transaction(write=True) as state:
        for category_id in sorted(category_ids):
            if state.has_artifact("generator_batch", category_id):
                continue
            label = schedule.generators[category_id]
            category = state.categories[category_id]
            session = state.session(
                "generator",
                session_id=label,
                category_id=category_id,
                context={
                    "category_id": category_id,
                    "category_name": category.name,
                    "artifact_kind": "generator_batch",
                    "artifact_id": category_id,
                },
            )
            state.register_session(session)
            generator_tasks.append(
                {
                    "role": "generator",
                    "label": label,
                    "prompt": _generator_prompt(category.name, category_id),
                    "category_id": category_id,
                    "expected_artifact": ("generator_batch", category_id),
                }
            )
    _run_parallel_phase(client, root, run_dir, run_id, state_store, logger, generator_tasks, selected_doc_paths=paths)
    logger.pipeline_step_completed(4, "generator", generator_start, time.time())

    state = state_store.load()
    invariant_contexts: list[dict[str, Any]] = []
    for category_id in sorted(category_ids):
        artifact_payload = state.get_artifact(state.session("master"), {"artifact_kind": "generator_batch", "artifact_id": category_id})
        invariant_contexts.extend(_invariant_contexts(artifact_payload["artifact"], artifact_payload["receipt"]["receipt_id"]))
    if not invariant_contexts:
        raise ValidationError("live generator sessions did not produce invariants")

    invariant_ids = [item["invariant_id"] for item in invariant_contexts]
    schedule = plan_transcript_labels(category_ids, invariant_ids)

    progress.step(5, "reviewer")
    reviewer_start = time.time()
    reviewer_tasks = []
    with state_store.transaction(write=True) as state:
        for context in invariant_contexts:
            invariant_id = context["invariant_id"]
            if state.has_artifact("review", invariant_id):
                continue
            allowlist = context["fragment_ids"]
            label = schedule.reviewers[invariant_id]
            session = state.session(
                "reviewer",
                session_id=label,
                fragment_allowlist=allowlist,
                context={
                    "invariant_id": invariant_id,
                    "claim_id": context.get("claim_id"),
                    "generator_artifact_kind": "generator_batch",
                    "generator_artifact_id": context.get("category_id"),
                    "artifact_kind": "review",
                    "artifact_id": invariant_id,
                },
            )
            state.register_session(session)
            reviewer_tasks.append(
                {
                    "role": "reviewer",
                    "label": label,
                    "prompt": _review_prompt(invariant_id),
                    "fragment_allowlist": allowlist,
                    "expected_artifact": ("review", invariant_id),
                }
            )
    _run_parallel_phase(client, root, run_dir, run_id, state_store, logger, reviewer_tasks, selected_doc_paths=paths)
    logger.pipeline_step_completed(5, "reviewer", reviewer_start, time.time())

    progress.step(6, "holistic")
    holistic_start = time.time()
    holistic_allowlist = sorted({fragment_id for context in invariant_contexts for fragment_id in context["fragment_ids"]})
    holistic_label = schedule.holistic or f"{len(schedule.labels()):02d}-holistic"
    with state_store.transaction(write=True) as state:
        if not state.has_artifact("holistic", "final"):
            holistic_session = state.session(
                "holistic",
                session_id=holistic_label,
                fragment_allowlist=holistic_allowlist,
                context={
                    "invariant_ids": [context["invariant_id"] for context in invariant_contexts],
                    "review_artifact_ids": [context["invariant_id"] for context in invariant_contexts],
                    "artifact_kind": "holistic",
                    "artifact_id": "final",
                },
            )
            state.register_session(holistic_session)
    if not state_store.load().has_artifact("holistic", "final"):
        _run_codex_session(
            client,
            root,
            run_dir,
            run_id,
            state_store,
            logger,
            "holistic",
            holistic_label,
            _holistic_prompt(),
            fragment_allowlist=holistic_allowlist,
            expected_artifact=("holistic", "final"),
            selected_doc_paths=paths,
        )
    logger.pipeline_step_completed(6, "holistic", holistic_start, time.time())

    state = state_store.load()
    return _finalize_run(run_id, run_dir, paths, state, logger, progress, failures)


def _finalize_run(
    run_id: str,
    run_dir: Path,
    paths: list[str],
    state: GatewayState,
    logger: RunLogger,
    progress: ProgressLogger,
    failures: list[dict[str, Any]],
) -> dict[str, Any]:
    progress.step(7, "finalize")
    start = time.time()
    aggregate = aggregate_usage(run_dir)
    manifest = {
        "run_id": run_id,
        "run_dir": str(run_dir),
        "status": "completed",
        "doc_paths": paths,
        "fragments": len(state.fragments),
        "categories": list(state.categories),
        "failures": failures,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }
    write_json_atomic(run_dir / "manifest.json", manifest)
    report = _report(manifest, aggregate, state)
    (run_dir / "report.md").write_text(report, encoding="utf-8")
    logger.pipeline_step_completed(7, "finalize", start, time.time())
    return {"run_id": run_id, "run_dir": str(run_dir), "manifest": manifest, "usage": aggregate}


def _run_parallel_phase(
    client: CodexCliClient,
    root: Path,
    run_dir: Path,
    run_id: str,
    state_store: GatewayStateStore,
    logger: RunLogger,
    tasks: list[Mapping[str, Any]],
    *,
    selected_doc_paths: list[str],
) -> None:
    if not tasks:
        return
    _raise_open_file_limit_for_parallel_phase(len(tasks))
    failures: list[Exception] = []
    with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
        futures = [
            executor.submit(
                _run_codex_session,
                client,
                root,
                run_dir,
                run_id,
                state_store,
                logger,
                task["role"],
                task["label"],
                task["prompt"],
                category_id=task.get("category_id"),
                fragment_allowlist=task.get("fragment_allowlist", ()),
                expected_artifact=task.get("expected_artifact"),
                selected_doc_paths=selected_doc_paths,
            )
            for task in tasks
        ]
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as exc:
                failures.append(exc)
    if failures:
        raise failures[0]


def _raise_open_file_limit_for_parallel_phase(task_count: int) -> None:
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    target = max(soft, 256 + task_count * 64)
    if hard != resource.RLIM_INFINITY:
        target = min(target, hard)
    if target > soft:
        resource.setrlimit(resource.RLIMIT_NOFILE, (target, hard))


def _run_codex_session(
    client: CodexCliClient,
    root: Path,
    run_dir: Path,
    run_id: str,
    state_store: GatewayStateStore,
    logger: RunLogger,
    role: str,
    label: str,
    prompt: str,
    *,
    category_id: str | None = None,
    fragment_allowlist: Iterable[str] = (),
    expected_artifact: tuple[str, str] | None,
    selected_doc_paths: list[str],
) -> None:
    start = time.time()
    allowlist = list(fragment_allowlist)
    logger.session_started(role, label, assigned_category_id=category_id, fragment_allowlist=allowlist)
    recorder = TranscriptRecorder(
        run_dir,
        run_id,
        label,
        role,
        model=getattr(client, "model", None) or "codex-cli",
        category_id=category_id,
        fragment_allowlist=allowlist,
    )
    recorder.record("user_prompt", {"message": prompt})
    workspace = _session_workspace(run_id, label)
    hook_policy_path = _write_session_hook_policy(root, run_dir, run_id, label, selected_doc_paths)
    result: Mapping[str, Any] = {}
    try:
        result = _client_run(
            client,
            prompt,
            cwd=workspace,
            transcript_dir=recorder.dir,
            purpose=label,
            repo_root=root,
            state_path=state_store.state_path,
            session_id=label,
            hook_policy_path=hook_policy_path,
            enabled_tools=_enabled_tools_for(role),
        )
        _apply_legacy_fake_artifact_if_present(result, state_store, label)
        _validate_expected_artifact(state_store, expected_artifact)
        recorder.record("assistant_message", {"mcp_artifact": expected_artifact})
        recorder.write_streams(result.get("stdout", ""), result.get("stderr", ""))
        usage = _usage_from_events(result.get("events", []), getattr(client, "model", None))
        recorder.end(usage, status="completed")
        logger.session_ended(role, label, "completed", start, time.time(), assigned_category_id=category_id, fragment_allowlist=allowlist)
    except Exception as exc:
        recorder.record("error", {"error_type": type(exc).__name__, "message": str(exc)})
        if isinstance(exc, CodexCliError):
            recorder.write_streams(str(exc.context.get("stdout", "")), str(exc.context.get("stderr", "")))
        else:
            recorder.write_streams(str(result.get("stdout", "")), str(result.get("stderr", "")))
        recorder.end(None, status="failed")
        logger.session_ended(role, label, "failed", start, time.time(), assigned_category_id=category_id, fragment_allowlist=allowlist)
        raise


def _client_run(client: CodexCliClient, prompt: str, **kwargs: Any) -> Mapping[str, Any]:
    try:
        return client.run(prompt, **kwargs)
    except TypeError:
        legacy = {
            "cwd": kwargs["cwd"],
            "transcript_dir": kwargs["transcript_dir"],
            "purpose": kwargs["purpose"],
        }
        return client.run(prompt, **legacy)


def _apply_legacy_fake_artifact_if_present(result: Mapping[str, Any], state_store: GatewayStateStore, session_id: str) -> None:
    artifact = result.get("artifact")
    if artifact is None:
        return
    if not isinstance(artifact, Mapping):
        raise ValidationError("Codex session returned a non-object artifact")
    with state_store.transaction(write=True) as state:
        session = state.session_from_id(session_id)
        if session.role == "master":
            _apply_master_plan(state, session, artifact)
        elif session.role == "generator":
            state.submit_artifact(session, {"artifact_kind": "generator_batch", "artifact": artifact})
        elif session.role == "reviewer":
            state.submit_artifact(session, {"artifact_kind": "review", "artifact": artifact})
        elif session.role == "holistic":  # pragma: no branch
            state.submit_artifact(session, {"artifact_kind": "holistic", "artifact": artifact})


def _validate_expected_artifact(state_store: GatewayStateStore, expected_artifact: tuple[str, str] | None) -> None:
    if expected_artifact is None:
        state_store.load().validate_all_fragments_assigned()
        return
    kind, artifact_id = expected_artifact
    if not state_store.load().has_artifact(kind, artifact_id):
        raise ValidationError("Codex session completed without submitting required MCP artifact", artifact_kind=kind, artifact_id=artifact_id)


def _apply_master_plan(state: GatewayState, session: Any, artifact: Mapping[str, Any]) -> None:
    categories = artifact.get("categories")
    if not isinstance(categories, list) or not categories:
        raise ValidationError("master artifact must contain non-empty categories")
    assigned_refs: set[str] = set()
    for category in categories:
        if not isinstance(category, Mapping):
            raise ValidationError("master category entries must be objects")
        state.create_category(
            session,
            {
                "prefix": category.get("prefix"),
                "name": category.get("name"),
                "description": category.get("description"),
            },
        )
        refs = category.get("fragment_refs", [])
        if not isinstance(refs, list):
            raise ValidationError("category fragment_refs must be an array")
        overlap = assigned_refs & set(refs)
        if overlap:
            raise ValidationError("master assigned a fragment more than once", fragment_refs=sorted(overlap))
        assigned_refs.update(refs)
        if refs:
            state.assign_fragments(session, {"category_id": category.get("prefix"), "fragment_refs": refs})
    gen_refs = artifact.get("gen_fragment_refs", [])
    if not isinstance(gen_refs, list):
        raise ValidationError("gen_fragment_refs must be an array")
    overlap = assigned_refs & set(gen_refs)
    if overlap:
        raise ValidationError("master assigned a fragment more than once", fragment_refs=sorted(overlap))
    if gen_refs:
        state.assign_fragments(session, {"category_id": "GEN", "fragment_refs": gen_refs})


def _master_prompt(doc_patterns: Iterable[str], paths: Iterable[str]) -> str:
    selected = list(paths)
    return (
        "You are the specgen master. Use only the specgen MCP server. "
        "Call session.context, then fragment.list, then create categories and assign every temporary ref exactly once. "
        "Final text is ignored; MCP state is authoritative.\n"
        f"--doc patterns: {json.dumps(list(doc_patterns), sort_keys=True)}\n"
        f"selected doc count: {len(selected)}\n"
        f"selected doc paths: {json.dumps(selected, sort_keys=True)}\n"
    )


def _generator_prompt(category_name: str, category_id: str) -> str:
    return (
        f"You are the specgen generator for {category_id} ({category_name}). "
        "Use only the specgen MCP server. Call session.context and fragment.list/read, then submit one generator_batch artifact through artifact.submit. "
        "Use top-level artifact.submit arguments artifact_kind and artifact. "
        "Final text is ignored."
    )


def _review_prompt(invariant_id: str) -> str:
    return (
        f"You are the specgen reviewer for invariant {invariant_id}. "
        "Use only the specgen MCP server. Call session.context, artifact.get with {}, and fragment.list/read, then submit one review artifact through artifact.submit. "
        "Use top-level artifact.submit arguments artifact_kind and artifact. "
        "Final text is ignored."
    )


def _holistic_prompt() -> str:
    return (
        "You are the specgen holistic arbiter. Use only the specgen MCP server. "
        "Call session.context, artifact.get, and fragment.list/read, then submit one holistic artifact with artifact_id final through artifact.submit. "
        "Use top-level artifact.submit arguments artifact_kind and artifact. "
        "Final text is ignored."
    )


def _invariant_contexts(artifact: Mapping[str, Any], receipt_id: str) -> list[dict[str, Any]]:
    contexts: list[dict[str, Any]] = []
    for invariant in artifact.get("invariants", []):
        if not isinstance(invariant, Mapping) or not isinstance(invariant.get("invariant_id"), str):
            continue
        fragment_ids = sorted(_fragment_ids(invariant) or _fragment_ids(artifact))
        contexts.append(
            {
                "invariant_id": invariant["invariant_id"],
                "claim_id": invariant.get("claim_id"),
                "controlled_prose": invariant.get("controlled_prose"),
                "fragment_ids": fragment_ids,
                "receipt_id": receipt_id,
                "category_id": artifact.get("category_id"),
            }
        )
    return contexts


def _fragment_ids(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key == "fragment_ids" and isinstance(item, list):
                for element in item:
                    if isinstance(element, str):
                        found.add(element)
                    else:
                        found |= _fragment_ids(element)
            else:
                found |= _fragment_ids(item)
    elif isinstance(value, list):
        for item in value:
            found |= _fragment_ids(item)
    return found


def _fragment_text_rows(state: GatewayState, fragment_ids: Iterable[str]) -> list[dict[str, str]]:
    rows = []
    for fragment_id in fragment_ids:
        uid = state.final_fragment_to_uid[fragment_id]
        rows.append({"fragment_id": fragment_id, "text": state.fragments[uid].text})
    return rows


def _usage_from_events(events: Iterable[Mapping[str, Any]], model: str | None) -> Mapping[str, Any] | None:
    for event in reversed(list(events)):
        usage = event.get("usage")
        if isinstance(usage, Mapping):
            result = dict(usage)
            result.setdefault("model", model or event.get("model"))
            return result
    return None


def _session_workspace(run_id: str, label: str) -> Path:
    path = Path(tempfile.gettempdir()) / "specgen-codex-workspaces" / run_id / label
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write_session_hook_policy(root: Path, run_dir: Path, run_id: str, label: str, selected_doc_paths: list[str]) -> Path:
    policy = HookPolicy(root, selected_doc_paths, run_id=run_id, allowed_mcp_server="specgen")
    return write_hook_policy(run_dir / "hooks" / f"{label}-pre-tool-use-policy.json", policy)


def _enabled_tools_for(role: str) -> list[str]:
    tools = ["session.context"]
    if role == "master":
        tools.extend(["fragment.list", "category.create", "category.assign_fragments"])
    elif role == "generator":
        tools.extend(["fragment.list", "fragment.read", "artifact.submit"])
    elif role == "reviewer":
        tools.extend(["fragment.list", "fragment.read", "artifact.get", "artifact.submit"])
    elif role == "holistic":
        tools.extend(["fragment.list", "fragment.read", "artifact.get", "artifact.submit"])
    return tools


def resume_run(
    run_dir: str | Path,
    *,
    progress: ProgressLogger | None = None,
    codex_client: CodexCliClient | None = None,
) -> dict[str, Any]:
    progress = progress or ProgressLogger()
    path = Path(run_dir)
    validate_run(path)
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    progress.log(f"[specgen] resume {path}")
    state_path = path / "gateway-state.json"
    if not state_path.exists():
        raise ValidationError("gateway-state.json is missing", path=str(state_path))
    run_id = str(manifest.get("run_id") or path.name)
    root = Path(manifest.get("repo_root") or path.parents[2])
    doc_paths = list(manifest.get("doc_paths") or [])
    doc_patterns = list(manifest.get("doc_patterns") or ("docs/**/*.rst",))
    logger = RunLogger(path, run_id)
    failures = list(manifest.get("failures") or [])
    try:
        return _run_live_pipeline(
            root,
            run_id,
            path,
            doc_paths,
            GatewayStateStore(state_path, artifact_store=MarkdownArtifactStore(path / "artifacts-md")),
            logger,
            progress,
            failures,
            codex_client or CodexCliClient(),
            doc_patterns=doc_patterns,
        )
    finally:
        logger.close()


def dedupe_generator_batches(batches: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    claims: OrderedDict[str, dict[str, Any]] = OrderedDict()
    invariants: OrderedDict[str, dict[str, Any]] = OrderedDict()
    provenance: dict[str, list[str]] = {}
    for batch in batches:
        batch_id = str(batch.get("category_id", "unknown"))
        for item in batch.get("claims", []):
            key = item.get("normalized_claim") or item.get("claim_id")
            if key not in claims:
                claims[key] = dict(item)
                provenance[key] = []
            provenance[key].append(batch_id)
        for item in batch.get("invariants", []):
            key = item.get("controlled_prose") or item.get("invariant_id")
            if key not in invariants:
                invariants[key] = dict(item)
                provenance[key] = []
            provenance[key].append(batch_id)
    return {"claims": list(claims.values()), "invariants": list(invariants.values()), "provenance": provenance}


def _fake_generator_batch(category_id: str, fragment_id: str) -> dict[str, Any]:
    return {
        "category_id": category_id,
        "claims": [{"claim_id": f"{category_id}-C1", "text": "Generated from approved fragments.", "fragment_ids": [fragment_id]}],
        "invariants": [
            {
                "invariant_id": f"{category_id}-I1",
                "claim_id": f"{category_id}-C1",
                "controlled_prose": "Generated invariant.",
                "fragment_ids": [fragment_id],
            }
        ],
    }


def _usage(model: str, input_tokens: int, cached: int, output: int, reasoning: int) -> dict[str, Any]:
    return {
        "model": model,
        "input_tokens": input_tokens,
        "cached_input_tokens": cached,
        "output_tokens": output,
        "reasoning_tokens": reasoning,
    }


def _report(manifest: Mapping[str, Any], aggregate: Mapping[str, Any], state: GatewayState) -> str:
    return (
        "# Specgen Run Report\n\n"
        f"Run: {manifest['run_id']}\n\n"
        f"Status: {manifest['status']}\n\n"
        f"Transcripts: {manifest['run_dir']}/transcripts\n\n"
        "## Fragment Audit Map\n\n"
        f"{_audit_map(state)}\n\n"
        "```\n"
        f"{format_usage_summary(aggregate)}\n"
        "```\n"
    )


def _audit_map(state: GatewayState) -> str:
    rows = []
    for category_id, category in state.categories.items():
        for uid, final_id in category.assignments:
            fragment = state.fragments[uid]
            rows.append((final_id, fragment.source_path, fragment.start_line, fragment.end_line))
    if not rows:
        return "_No final fragments._"
    lines = ["| Fragment ID | Source | Lines |", "| --- | --- | --- |"]
    for final_id, source_path, start_line, end_line in sorted(rows):
        line_range = str(start_line) if start_line == end_line else f"{start_line}-{end_line}"
        lines.append(f"| {final_id} | {source_path} | {line_range} |")
    return "\n".join(lines)


__all__ = [
    "ApprovedFragment",
    "dedupe_generator_batches",
    "resume_run",
    "run_new",
    "validate_generator_batch_citations",
    "validate_run",
]
