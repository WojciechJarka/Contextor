import asyncio
import json
from types import SimpleNamespace

import pytest

from contextor import mcp_server
from contextor.mcp.diagnostics import (
    diagnostics_summary,
    diagnostics_summary_for_completed_job,
    diagnostics_summary_for_state,
    inject_diagnostics_summary,
    syntax_diagnostics_for_path,
)
from contextor.mcp.output_guard import LARGE_OUTPUT_WARNING_BYTES
from contextor.mcp import runtime as mcp_runtime
from contextor.mcp.tools.get_name_collisions import get_name_collisions
import contextor.mcp.tools.get_name_collisions as collision_tool
from contextor.mcp.tools.get_analysis_status import get_analysis_status


def test_atomic_profile_skips_diagnostics_injection(tmp_path, monkeypatch):
    import contextor.mcp.diagnostics as diagnostic_module
    monkeypatch.setattr(diagnostic_module, "diagnostics_summary", lambda _: pytest.fail("diagnostics read"))
    response = json.dumps({"schema": "contextor-atomic-profile/v1", "status": "ok"})
    assert inject_diagnostics_summary(response, tmp_path, "contextor_profile_analysis") == response


def _collision(kind="NAME_COLLISION", identical=False, module="pkg.a"):
    return SimpleNamespace(
        kind=kind,
        message=f"{kind} foo",
        nodes=[module, "pkg.b"],
        artifact_type="function",
        is_identical=identical,
        symbol_details=[],
        code_snippets={module: "def foo():\n    return 1", "pkg.b": "def foo():\n    return 2"},
    )


INVALID_MARKERS = [None, "", "UNKNOWN", "Fresh", True, 7, [], {}]


@pytest.mark.parametrize("marker", INVALID_MARKERS, ids=repr)
@pytest.mark.parametrize(
    ("family", "payload"),
    [("collisions", [_collision()]), ("cycles", [["a", "b", "a"]])],
)
def test_malformed_collision_or_cycle_marker_never_certifies_payload(marker, family, payload):
    state = SimpleNamespace(
        collisions_state="fresh",
        collisions=[_collision()],
        cycles_state="fresh",
        cycles=[["a", "b", "a"]],
    )
    setattr(state, f"{family}_state", marker)
    setattr(state, family, payload)

    summary = diagnostics_summary_for_state(state)
    key = "name_collisions" if family == "collisions" else "cycles"
    assert summary[key]["availability"] == "unavailable"
    assert summary[key]["count"] is None
    assert summary["availability"][key] == "unavailable"


@pytest.mark.parametrize("marker", INVALID_MARKERS, ids=repr)
def test_malformed_syntax_marker_never_materializes_facts(marker):
    state = SimpleNamespace(
        syntax_diagnostics_state=marker,
        syntax_diagnostics_by_path={
            "broken.py": {"status": "checked_with_errors", "errors": [{"message": "bad"}]}
        },
    )
    summary = diagnostics_summary_for_state(state)
    projection = syntax_diagnostics_for_path(state, "broken.py")
    assert summary["syntax_errors"] == {"count": None, "availability": "unavailable"}
    assert projection["status"] == "unavailable"
    assert projection["availability"] == "unavailable"
    assert projection["materialized"] is False
    assert projection["errors"] is None


@pytest.mark.parametrize("marker", INVALID_MARKERS, ids=repr)
def test_name_collision_tool_normalizes_malformed_marker(tmp_path, monkeypatch, marker):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = SimpleNamespace(collisions_state=marker, collisions=[_collision()])
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))
    result = json.loads(get_name_collisions(str(repo)))
    assert result["availability"] == "unavailable"
    assert result["total"] is None
    assert result["details"] == []
    assert result["diagnostics_summary"]["name_collisions"] == {
        "count": None, "critical": None, "warning": None, "info": None,
        "availability": "unavailable",
    }


def test_missing_markers_with_payload_do_not_certify_diagnostics(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = SimpleNamespace(
        collisions=[_collision()],
        cycles=[["a", "b", "a"]],
        syntax_diagnostics_by_path={
            "broken.py": {"status": "checked_with_errors", "errors": [{"message": "bad"}]}
        },
    )
    summary = diagnostics_summary_for_state(state)
    for key in ("name_collisions", "cycles", "syntax_errors"):
        assert summary[key]["availability"] == "unavailable"
        assert summary[key]["count"] is None
    assert syntax_diagnostics_for_path(state, "broken.py")["materialized"] is False
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))
    result = json.loads(get_name_collisions(str(repo)))
    assert result["availability"] == "unavailable"
    assert result["details"] == []


def test_resync_diagnostics_summary_hides_fresh_payloads_without_mutation():
    syntax_facts = {
        "broken.py": {"status": "checked_with_errors", "errors": [{"message": "bad"}]}
    }
    collisions = [_collision()]
    cycles = [["a", "b", "a"]]
    state = SimpleNamespace(
        resync_required=True,
        syntax_diagnostics_state="fresh",
        syntax_diagnostics_by_path=syntax_facts,
        collisions_state="fresh",
        collisions=collisions,
        cycles_state="fresh",
        cycles=cycles,
    )

    summary = diagnostics_summary_for_state(state)

    assert summary["availability"] == {
        "syntax_errors": "stale",
        "name_collisions": "stale",
        "cycles": "stale",
        "soft_dependent_potential_cycles": "stale",
    }
    assert summary["syntax_errors"] == {"count": None, "availability": "stale"}
    assert summary["name_collisions"] == {
        "count": None,
        "critical": None,
        "warning": None,
        "info": None,
        "availability": "stale",
    }
    assert summary["cycles"] == {
        "count": None,
        "availability": "stale",
        "count_semantics": "DFS_BACK_EDGE_PATHS_DEDUP_ROTATION_NOT_ALL_SIMPLE_CYCLES",
    }
    assert summary["attention_required"] is False
    assert state.syntax_diagnostics_by_path is syntax_facts
    assert state.collisions is collisions
    assert state.cycles is cycles

    state.resync_required = False
    recovered = diagnostics_summary_for_state(state)
    assert recovered["availability"] == {
        "syntax_errors": "fresh",
        "name_collisions": "fresh",
        "cycles": "fresh",
        "soft_dependent_potential_cycles": "unavailable",
    }
    assert recovered["syntax_errors"]["count"] == 1
    assert recovered["name_collisions"]["count"] == 1
    assert recovered["cycles"]["count"] == 1
    assert recovered["attention_required"] is True


def test_resync_syntax_path_does_not_materialize_fresh_error_fact():
    facts = {
        "broken.py": {"status": "checked_with_errors", "errors": [{"message": "bad"}]}
    }
    state = SimpleNamespace(
        resync_required=True,
        syntax_diagnostics_state="fresh",
        syntax_diagnostics_by_path=facts,
    )

    result = syntax_diagnostics_for_path(state, "broken.py")

    assert result == {
        "status": "unavailable",
        "availability": "stale",
        "materialized": False,
        "source_path": "broken.py",
        "errors": None,
    }
    assert state.syntax_diagnostics_by_path is facts

    state.resync_required = False
    recovered = syntax_diagnostics_for_path(state, "broken.py")
    assert recovered["status"] == "checked_with_errors"
    assert recovered["availability"] == "fresh"
    assert recovered["materialized"] is True
    assert recovered["errors"] == [{"message": "bad"}]


def test_get_name_collisions_hides_fresh_details_during_resync(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    collisions = [_collision()]
    state = SimpleNamespace(
        resync_required=True,
        collisions_state="fresh",
        collisions=collisions,
        syntax_diagnostics_state="fresh",
        syntax_diagnostics_by_path={
            "broken.py": {"status": "checked_with_errors", "errors": [{"message": "bad"}]}
        },
        cycles_state="fresh",
        cycles=[["a", "b", "a"]],
    )
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))

    result = json.loads(get_name_collisions(str(repo), representation="named"))

    assert result["availability"] == "stale"
    assert result["total"] is None
    assert result["matched"] is None
    assert result["details"] == []
    assert result["returned"] == 0
    assert result["diagnostics_summary"]["availability"] == {
        "syntax_errors": "stale",
        "name_collisions": "stale",
        "cycles": "stale",
        "soft_dependent_potential_cycles": "stale",
    }
    assert result["diagnostics_summary"]["name_collisions"]["count"] is None
    assert state.collisions is collisions

    state.resync_required = False
    recovered = json.loads(get_name_collisions(str(repo), representation="named"))
    assert recovered["availability"] == "fresh"
    assert recovered["total"] == 1
    assert len(recovered["details"]) == 1


def test_diagnostics_summary_does_not_fabricate_unavailable_counts():
    summary = diagnostics_summary_for_state(SimpleNamespace(
        collisions_state="deferred", cycles_state="unavailable", collisions=None, cycles=None
    ))
    assert summary["name_collisions"]["count"] is None
    assert summary["cycles"]["count"] is None
    assert summary["availability"]["name_collisions"] == "deferred"


def test_cycle_count_semantics_is_additive_across_availability_states():
    expected = "DFS_BACK_EDGE_PATHS_DEDUP_ROTATION_NOT_ALL_SIMPLE_CYCLES"
    fresh = diagnostics_summary_for_state(SimpleNamespace(
        cycles_state="fresh",
        cycles=[["a", "b", "a"]],
        collisions_state="fresh",
        collisions=[],
    ))
    stale_state = SimpleNamespace(
        resync_required=True,
        cycles_state="fresh",
        cycles=[["a", "b", "a"]],
        collisions_state="fresh",
        collisions=[],
    )
    stale = diagnostics_summary_for_state(stale_state)
    deferred = diagnostics_summary_for_state(SimpleNamespace(
        cycles_state="deferred",
        cycles=None,
        collisions_state="deferred",
        collisions=None,
    ))
    unavailable = diagnostics_summary_for_state(SimpleNamespace(
        cycles_state="invalid",
        cycles=[["a", "b", "a"]],
        collisions_state="invalid",
        collisions=[],
    ))

    assert fresh["cycles"] == {
        "count": 1,
        "availability": "fresh",
        "count_semantics": expected,
    }
    assert stale["cycles"] == {
        "count": None,
        "availability": "stale",
        "count_semantics": expected,
    }
    assert deferred["cycles"]["count"] is None
    assert deferred["cycles"]["availability"] == "deferred"
    assert deferred["cycles"]["count_semantics"] == expected
    assert unavailable["cycles"]["count"] is None
    assert unavailable["cycles"]["availability"] == "unavailable"
    assert unavailable["cycles"]["count_semantics"] == expected
    assert fresh["attention_required"] is True


def test_get_name_collisions_filters_without_invented_ids(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = SimpleNamespace(
        collisions_state="fresh", collisions=[_collision(), _collision("IDENTICAL_DEFINITION_DUPLICATE", True, "pkg.c")],
        cycles_state="fresh", cycles=[], summary_data={}
    )
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))
    first = json.loads(get_name_collisions(str(repo), conflicting_only=True))
    second = json.loads(get_name_collisions(str(repo), conflicting_only=True))
    assert first["matched"] == 1
    assert "collision_id" not in first["details"][0]
    assert first["conflicting"] == 1


def test_attention_required_tracks_each_available_family():
    clean = SimpleNamespace(collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[])
    assert diagnostics_summary_for_state(clean)["attention_required"] is False
    result = diagnostics_summary_for_state(clean)
    assert result["syntax_errors"] == {"count": None, "availability": "unavailable"}
    syntax_result = diagnostics_summary_for_completed_job(result, {"status": "completed", "operation": "project", "skipped_python_files": [{"reason": "not valid Python"}]})
    assert syntax_result["syntax_errors"] == {"count": 1, "availability": "fresh"}
    assert syntax_result["attention_required"] is True
    zero_result = diagnostics_summary_for_completed_job(result, {"status": "completed", "operation": "project", "skipped_python_files": []})
    assert zero_result["syntax_errors"] == {"count": 0, "availability": "fresh"}
    assert zero_result["attention_required"] is False
    assert diagnostics_summary_for_state(SimpleNamespace(collisions_state="fresh", collisions=[_collision()], cycles_state="fresh", cycles=[]))["attention_required"] is True
    assert diagnostics_summary_for_state(SimpleNamespace(collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[["a", "b", "a"]]))["attention_required"] is True


def test_current_syntax_summary_counts_only_materialized_error_facts():
    state = SimpleNamespace(
        syntax_diagnostics_state="fresh",
        syntax_diagnostics_by_path={
            "valid.py": {"status": "checked_and_none", "errors": []},
            "broken.py": {"status": "checked_with_errors", "errors": [{"message": "bad"}]},
            "other.py": {"status": "checked_with_errors", "errors": [{"message": "bad"}]},
        },
        collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[],
    )

    summary = diagnostics_summary_for_state(state)

    assert summary["syntax_errors"] == {"count": 2, "availability": "fresh"}
    assert summary["attention_required"] is True


def test_current_syntax_summary_materialized_zero_is_not_unavailable():
    state = SimpleNamespace(
        syntax_diagnostics_state="fresh",
        syntax_diagnostics_by_path={"valid.py": {"status": "checked_and_none", "errors": []}},
        collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[],
    )

    summary = diagnostics_summary_for_state(state)

    assert summary["syntax_errors"] == {"count": 0, "availability": "fresh"}
    assert summary["attention_required"] is False


def test_current_syntax_summary_unmaterialized_families_never_fabricate_zero():
    for family_state in ("not_materialized", "deferred"):
        state = SimpleNamespace(
            syntax_diagnostics_state=family_state,
            syntax_diagnostics_by_path={},
            collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[],
        )

        summary = diagnostics_summary_for_state(state)

        assert summary["syntax_errors"] == {"count": None, "availability": family_state}


def test_historical_job_does_not_promote_global_syntax_freshness(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = SimpleNamespace(collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[])
    monkeypatch.setitem(mcp_runtime._live_engines, str(repo.resolve()), SimpleNamespace(state=state))
    monkeypatch.setattr("contextor.mcp.analysis_jobs._latest_analysis_job", lambda _root: {"status": "completed", "skipped_python_files": [{"reason": "not valid Python"}]})
    summary = diagnostics_summary(repo)
    assert summary["syntax_errors"] == {"count": None, "availability": "unavailable"}
    assert diagnostics_summary_for_completed_job(summary, {"status": "completed", "operation": "project", "skipped_python_files": [{"reason": "not valid Python"}]})["syntax_errors"] == {"count": 1, "availability": "fresh"}


def test_analysis_status_uses_only_the_exact_completed_project_job_for_syntax(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / ".contextor" / "analysis_jobs").mkdir(parents=True)
    job_id = "a" * 32
    (repo / ".contextor" / "analysis_jobs" / f"{job_id}.json").write_text(json.dumps({
        "job_id": job_id, "operation": "project", "repo_path": str(repo), "status": "completed",
        "skipped_python_files": [{"reason": "not valid Python"}], "live_publish_status": "success",
    }), encoding="utf-8")
    state = SimpleNamespace(collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[])
    monkeypatch.setitem(mcp_runtime._live_engines, str(repo.resolve()), SimpleNamespace(state=state))
    result = json.loads(get_analysis_status(str(repo), job_id))
    assert result["diagnostics_summary"]["syntax_errors"] == {"count": 1, "availability": "fresh"}


def test_completed_job_keeps_resync_stale_summary_identity():
    state = SimpleNamespace(
        resync_required=True,
        syntax_diagnostics_state="fresh",
        syntax_diagnostics_by_path={"broken.py": {"status": "checked_with_errors"}},
        collisions_state="fresh",
        collisions=[_collision()],
        cycles_state="fresh",
        cycles=[["a", "b", "a"]],
    )
    summary = diagnostics_summary_for_state(state)
    result = diagnostics_summary_for_completed_job(
        summary,
        {"status": "completed", "operation": "project", "skipped_python_files": [{"reason": "not valid Python"}]},
    )

    assert result is summary
    assert result["syntax_errors"] == {"count": None, "availability": "stale"}
    assert result["availability"]["syntax_errors"] == "stale"
    assert result["name_collisions"]["availability"] == "stale"
    assert result["cycles"]["availability"] == "stale"
    assert result["attention_required"] is False


@pytest.mark.parametrize("stale_field", ["syntax_errors", "availability"])
def test_completed_job_fail_closes_either_stale_syntax_marker(stale_field):
    summary = diagnostics_summary_for_state(SimpleNamespace(
        syntax_diagnostics_state="fresh", syntax_diagnostics_by_path={},
        collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[],
    ))
    if stale_field == "syntax_errors":
        summary["syntax_errors"] = {"count": None, "availability": "stale"}
    else:
        summary["availability"]["syntax_errors"] = "stale"

    result = diagnostics_summary_for_completed_job(
        summary,
        {"status": "completed", "operation": "project", "skipped_python_files": [{"reason": "not valid Python"}]},
    )
    assert result is summary


def test_completed_job_without_skipped_list_keeps_summary_identity():
    summary = diagnostics_summary_for_state(SimpleNamespace())
    assert diagnostics_summary_for_completed_job(
        summary, {"status": "completed", "operation": "project"}
    ) is summary


@pytest.mark.parametrize("skipped, expected", [([], 0), ([{"reason": "not valid Python"}], 1)])
def test_completed_job_nonstale_enrichment_preserves_other_families(skipped, expected):
    summary = diagnostics_summary_for_state(SimpleNamespace(
        syntax_diagnostics_state="fresh", syntax_diagnostics_by_path={},
        collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[],
    ))
    result = diagnostics_summary_for_completed_job(
        summary, {"status": "completed", "operation": "project", "skipped_python_files": skipped},
    )
    assert result["syntax_errors"] == {"count": expected, "availability": "fresh"}
    assert result["availability"]["syntax_errors"] == "fresh"
    assert result["attention_required"] is bool(expected)
    assert result["name_collisions"] is summary["name_collisions"]
    assert result["cycles"] is summary["cycles"]
    assert result["availability"]["name_collisions"] == summary["availability"]["name_collisions"]
    assert result["availability"]["cycles"] == summary["availability"]["cycles"]


def test_analysis_status_keeps_resync_stale_syntax_publicly(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / ".contextor" / "analysis_jobs").mkdir(parents=True)
    job_id = "b" * 32
    (repo / ".contextor" / "analysis_jobs" / f"{job_id}.json").write_text(json.dumps({
        "job_id": job_id, "operation": "project", "repo_path": str(repo), "status": "completed",
        "skipped_python_files": [{"reason": "not valid Python"}], "live_publish_status": "success",
    }), encoding="utf-8")
    state = SimpleNamespace(
        resync_required=True,
        syntax_diagnostics_state="fresh", syntax_diagnostics_by_path={"broken.py": {"status": "checked_with_errors"}},
        collisions_state="fresh", collisions=[_collision()], cycles_state="fresh", cycles=[["a", "b", "a"]],
    )
    monkeypatch.setitem(mcp_runtime._live_engines, str(repo.resolve()), SimpleNamespace(state=state))

    result = json.loads(get_analysis_status(str(repo), job_id))
    summary = result["diagnostics_summary"]
    assert summary["syntax_errors"] == {"count": None, "availability": "stale"}
    assert summary["availability"]["syntax_errors"] == "stale"
    assert summary["attention_required"] is False
    assert result["diagnostics_attention_required"] is False


def test_wrapper_injects_health_for_analytical_not_found(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = SimpleNamespace(collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[])
    monkeypatch.setitem(mcp_runtime._live_engines, str(repo.resolve()), SimpleNamespace(state=state))
    wrapped = mcp_server._instrument_mcp_tool(lambda repo_path: json.dumps({"status": "not_found", "repo_path": repo_path}), "synthetic_query")
    result = json.loads(asyncio.run(wrapped(str(repo))))
    assert "diagnostics_summary" in result


def test_wrapper_applies_shared_guard_after_diagnostics_injection(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = SimpleNamespace(collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[])
    monkeypatch.setitem(mcp_runtime._live_engines, str(repo.resolve()), SimpleNamespace(state=state))
    before = LARGE_OUTPUT_WARNING_BYTES - 40
    wrapped = mcp_server._instrument_mcp_tool(lambda repo_path: json.dumps({"status": "ok", "payload": "x" * before}), "synthetic_query")
    raw = asyncio.run(wrapped(str(repo)))
    assert len(raw.encode("utf-8")) <= LARGE_OUTPUT_WARNING_BYTES
    result = json.loads(raw)
    assert "diagnostics_summary" in result
    assert result["status"] == "confirmation_required"
    large = mcp_server._instrument_mcp_tool(lambda repo_path, allow_large_output=False: json.dumps({"status": "ok", "payload": "x" * (LARGE_OUTPUT_WARNING_BYTES + 100)}), "synthetic_query")
    bounded_raw = asyncio.run(large(str(repo)))
    assert len(bounded_raw.encode("utf-8")) <= LARGE_OUTPUT_WARNING_BYTES
    bounded = json.loads(bounded_raw)
    assert "diagnostics_summary" in bounded
    unbounded_raw = asyncio.run(large(str(repo), allow_large_output=True))
    assert len(unbounded_raw.encode("utf-8")) > LARGE_OUTPUT_WARNING_BYTES
    unbounded = json.loads(unbounded_raw)
    assert "diagnostics_summary" in unbounded
    pre_injection = json.dumps({"status": "ok", "payload": "x" * before})
    post_injection = inject_diagnostics_summary(pre_injection, repo, "synthetic_query", allow_large_output=True)
    assert len(pre_injection.encode("utf-8")) < LARGE_OUTPUT_WARNING_BYTES
    assert len(post_injection.encode("utf-8")) > LARGE_OUTPUT_WARNING_BYTES


def test_get_name_collisions_indexed_representation_is_bounded(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    errors = [_collision(module=f"pkg.mod{i}") for i in range(30)]
    state = SimpleNamespace(collisions_state="fresh", collisions=errors, cycles_state="fresh", cycles=[], summary_data={})
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))
    result = json.loads(get_name_collisions(str(repo), representation="indexed", limit=3))
    assert result["returned"] == 3
    assert result["truncated"] is True
    assert all("conflicting_code" not in item for item in result["details"])


def test_always_on_collision_health_uses_len_without_iteration():
    class LenOnly:
        def __len__(self):
            return 7

        def __iter__(self):
            raise AssertionError("collision sequence iterated")

    result = diagnostics_summary_for_state(SimpleNamespace(
        collisions_state="fresh", collisions=LenOnly(), cycles_state="fresh", cycles=[]
    ))
    assert result["name_collisions"]["count"] == 7
    assert result["name_collisions"]["critical"] is None
    assert result["name_collisions"]["warning"] is None
    assert result["name_collisions"]["info"] is None
    assert result["attention_required"] is True


def test_name_collisions_paging_and_deterministic_result_indices(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    errors = [_collision(module=f"pkg.mod{i:04d}") for i in range(45)]
    state = SimpleNamespace(collisions_state="fresh", collisions=errors, cycles_state="fresh", cycles=[])
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))
    page1 = json.loads(get_name_collisions(str(repo), representation="indexed", offset=0, limit=20))
    page2 = json.loads(get_name_collisions(str(repo), representation="indexed", offset=20, limit=20))
    final = json.loads(get_name_collisions(str(repo), representation="indexed", offset=40, limit=20))
    assert page1["matched"] == 45
    assert [d["result_index"] for d in page1["details"]] == list(range(20))
    assert [d["result_index"] for d in page2["details"]] == list(range(20, 40))
    assert not ({d["result_index"] for d in page1["details"]} & {d["result_index"] for d in page2["details"]})
    assert page1["next_offset"] == 20 and page1["has_more"] is True
    assert page2["next_offset"] == 40 and page2["has_more"] is True
    assert final["has_more"] is False and final["next_offset"] is None
    assert final["returned"] == 5
    for result in (page1, page2, final):
        if result["has_more"]:
            assert result["returned"] > 0
            assert result["next_offset"] > result["offset"]


def test_name_collisions_paging_validation_and_summary_shape(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = SimpleNamespace(collisions_state="fresh", collisions=[_collision()], cycles_state="fresh", cycles=[])
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))
    assert json.loads(get_name_collisions(str(repo), offset=-1))["error"] == "offset must be >= 0"
    assert json.loads(get_name_collisions(str(repo), limit=-1))["error"] == "limit must be > 0 or null"
    assert json.loads(get_name_collisions(str(repo), limit=0))["error"] == "limit must be > 0 or null"
    beyond = json.loads(get_name_collisions(str(repo), representation="indexed", offset=9, limit=2))
    assert beyond["details"] == [] and beyond["returned"] == 0 and beyond["next_offset"] is None
    summary = json.loads(get_name_collisions(str(repo), representation="summary", limit=20))
    assert summary["matched"] == 1
    assert summary["returned"] == 0
    assert summary["details"] == []
    assert summary["has_more"] is False
    assert summary["next_offset"] is None
    assert summary["truncated"] is True


def test_auto_large_fixture_materializes_only_requested_page(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    errors = []
    for i in range(1000):
        error = _collision(module=f"pkg.mod{i:04d}")
        error.code_snippets = {"a": "x" * 4000}
        errors.append(error)
    state = SimpleNamespace(collisions_state="fresh", collisions=errors, cycles_state="fresh", cycles=[])
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))
    original = collision_tool._detail
    calls = []

    def counted(error, representation, **kwargs):
        if representation in {"named", "bounded"}:
            calls.append(error)
        return original(error, representation, **kwargs)

    monkeypatch.setattr(collision_tool, "_detail", counted)
    raw = get_name_collisions(str(repo), representation="auto", offset=0, limit=20)
    result = json.loads(raw)
    assert result["matched"] == 1000
    assert result["returned"] <= 20
    assert len(calls) <= 20
    assert len(raw.encode("utf-8")) <= LARGE_OUTPUT_WARNING_BYTES
    assert result["representation"] == "indexed"


def test_named_zero_fit_returns_confirmation_required_without_stalled_page(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    error = _collision()
    error.code_snippets = {"pkg.a": "x" * (LARGE_OUTPUT_WARNING_BYTES * 2)}
    state = SimpleNamespace(collisions_state="fresh", collisions=[error], cycles_state="fresh", cycles=[])
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))
    raw = get_name_collisions(
        str(repo), representation="named", offset=0, limit=1, allow_large_output=False
    )
    result = json.loads(raw)
    assert result["status"] == "confirmation_required"
    assert not (result.get("has_more") is True and result.get("next_offset") == 0)
    assert len(raw.encode("utf-8")) <= LARGE_OUTPUT_WARNING_BYTES


def test_wrapper_retry_guidance_matches_tool_signature(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    state = SimpleNamespace(collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[])
    monkeypatch.setitem(mcp_runtime._live_engines, str(repo.resolve()), SimpleNamespace(state=state))
    oversized = json.dumps({"status": "ok", "payload": "x" * (LARGE_OUTPUT_WARNING_BYTES + 100)})
    with_allow = mcp_server._instrument_mcp_tool(lambda repo_path, allow_large_output=False: oversized, "with_allow")
    without_allow = mcp_server._instrument_mcp_tool(lambda repo_path: oversized, "without_allow")
    assert "allow_large_output" in asyncio.run(with_allow(str(repo)))
    assert "allow_large_output" not in asyncio.run(without_allow(str(repo)))


def test_cheap_filters_run_before_severity_and_severity_filter_survives(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    errors = [_collision(module=f"other.mod{i}") for i in range(100)]
    errors.extend(_collision(module="target.module") for _ in range(7))
    state = SimpleNamespace(collisions_state="fresh", collisions=errors, cycles_state="fresh", cycles=[])
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: SimpleNamespace(state=state))
    original = collision_tool._severity
    calls = []

    def counted(error):
        calls.append(error)
        return original(error)

    monkeypatch.setattr(collision_tool, "_severity", counted)
    result = json.loads(get_name_collisions(str(repo), module="target.module", severity="warning"))
    assert result["matched"] == 7
    assert len(calls) == 7


def test_registered_name_collision_tool_and_shared_summary_wrapper():
    assert "get_name_collisions" in mcp_server.REGISTERED_MCP_TOOL_NAMES
    assert len(mcp_server.REGISTERED_MCP_TOOL_NAMES) == 29


def test_wrapper_diagnostics_exception_cannot_replace_successful_tool_result(
    tmp_path,
    monkeypatch,
):
    repo = tmp_path / "repo"
    repo.mkdir()

    def fail_diagnostics(_root):
        raise StopIteration(
            "synthetic exhausted diagnostics transport"
        )

    monkeypatch.setattr(
        "contextor.mcp.diagnostics.diagnostics_summary",
        fail_diagnostics,
    )

    wrapped = mcp_server._instrument_mcp_tool(
        lambda repo_path: json.dumps(
            {
                "status": "ok",
                "repo_path": repo_path,
                "value": 42,
            }
        ),
        "synthetic_query",
    )

    result = json.loads(
        asyncio.run(wrapped(
            str(repo)
        ))
    )

    assert result["status"] == "ok"
    assert result["value"] == 42
    assert result["diagnostics_summary"]["availability"] == {
        "syntax_errors": "unavailable",
        "name_collisions": "unavailable",
        "cycles": "unavailable",
        "soft_dependent_potential_cycles": "unavailable",
    }
    assert result["diagnostics_attention_required"] is False
