import json

import pytest

from contextor.core.paths import atomic_write, current_report_dir, report_io_path
from contextor.core.repository_identity import ensure_repository_identity
from contextor.mcp import query_helpers
from contextor.mcp import runtime as mcp_runtime
from contextor.mcp.tools.get_layer_isolation import get_layer_isolation


@pytest.fixture
def repo(isolated_dirs, monkeypatch):
    root = isolated_dirs / "repo"
    root.mkdir()
    ensure_repository_identity(root)
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
    monkeypatch.setattr(query_helpers, "read_registries", lambda _root: ({}, {}, {}, {}))
    return root.resolve()


def _write_layer_report(root, target, count, scope="layer"):
    path = current_report_dir(root, scope, target) / "graph_analytics.json"
    atomic_write(report_io_path(path), json.dumps({
        "module_count": count, "modules": {}, "module_dependency_matrix": {},
        "shared_usage_clusters": [], "dependency_type_breakdown": {},
    }))
    return path


def _write_summary(root, entries):
    path = current_report_dir(root) / "summary.json"
    atomic_write(report_io_path(path), json.dumps({"layer_index": entries}))
    return path


def _read(root, selector):
    return json.loads(get_layer_isolation(str(root), selector))


def test_same_basename_nested_layers_do_not_collide(repo):
    first, second = repo / "pkg" / "a" / "core", repo / "pkg" / "b" / "core"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    first_report = _write_layer_report(repo, first, 3)
    second_report = _write_layer_report(repo, second, 7)
    for target, path, count in ((first, first_report, 3), (second, second_report, 7)):
        relative = target.relative_to(repo)
        for selector in (str(target), relative.as_posix(), ".".join(relative.parts)):
            result = _read(repo, selector)
            assert result["module_count"] == count
            assert result["layer_path"] == relative.as_posix()
            assert result["data_source"] == str(path)
            assert result["report_scope"] == "layer"


def test_ambiguous_dotted_selector_is_not_guessed(repo):
    targets = (repo / "pkg" / "a" / "b", repo / "pkg" / "a.b", repo / "pkg.a" / "b", repo / "pkg.a.b")
    for count, target in enumerate(targets, start=1):
        target.mkdir(parents=True)
        _write_layer_report(repo, target, count)
    result = _read(repo, "pkg.a.b")
    assert result["status"] == "ambiguous_layer_scope"
    assert set(result["candidates"]) == {target.relative_to(repo).as_posix() for target in targets}
    assert "module_count" not in result
    for count, target in enumerate(targets, start=1):
        result = _read(repo, str(target))
        assert result["module_count"] == count
        assert result["layer_path"] == target.relative_to(repo).as_posix()


def test_unambiguous_literal_dotted_directory(repo):
    target = repo / "pkg" / "a.b"
    target.mkdir(parents=True)
    path = _write_layer_report(repo, target, 4)
    result = _read(repo, "pkg.a.b")
    assert result["layer_path"] == "pkg/a.b"
    assert result["module_count"] == 4
    assert result["data_source"] == str(path)


def test_manual_report_precedes_automatic_report(repo):
    target = repo / "pkg"
    target.mkdir()
    automatic = _write_layer_report(repo, target, 8, scope="automatic_layer")
    result = _read(repo, "pkg")
    assert result["module_count"] == 8
    assert result["report_scope"] == "automatic_layer"
    assert result["data_source"] == str(automatic)
    manual = _write_layer_report(repo, target, 3)
    result = _read(repo, "pkg")
    assert result["module_count"] == 3
    assert result["report_scope"] == "layer"
    assert result["data_source"] == str(manual)


def test_missing_dedicated_nested_layer_never_uses_top_level(repo):
    target = repo / "pkg" / "core"
    target.mkdir(parents=True)
    (repo / "core").mkdir()
    _write_summary(repo, [{"layer": "core", "module_count": 99}])
    result = _read(repo, "pkg/core")
    assert result["status"] == "layer_report_unavailable"
    assert result["layer_path"] == "pkg/core"
    assert "module_count" not in result


def test_exact_top_level_summary_fallback(repo):
    (repo / "core").mkdir()
    path = _write_summary(repo, [{"layer": "core", "module_count": 9}])
    result = _read(repo, "core")
    assert result["layer"] == "core"
    assert result["layer_path"] == "core"
    assert result["module_count"] == 9
    assert result["data_source"] == str(path)


def test_ambiguous_summary_is_not_selected(repo):
    (repo / "core").mkdir()
    _write_summary(repo, [{"layer": "core", "module_count": 3}, {"layer": "core", "module_count": 7}])
    result = _read(repo, "core")
    assert result["status"] == "ambiguous_layer_summary"
    assert "module_count" not in result


def test_literal_dotted_scope_does_not_use_unproven_live_prefix(repo, monkeypatch):
    target = repo / "pkg" / "a.b"
    target.mkdir(parents=True)
    def forbidden(*args, **kwargs):
        pytest.fail("Unproven physical scope queried LIVE fallback")
    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", forbidden)
    result = _read(repo, "pkg/a.b")
    assert result["status"] == "layer_report_unavailable"
    assert result["reason"] == "live_layer_scope_not_proven"
    assert result["layer_path"] == "pkg/a.b"
    assert "module_count" not in result


def test_outside_layer_is_rejected(repo):
    outside = repo.parent / "outside"
    outside.mkdir()
    for selector in (str(outside), "../outside"):
        result = _read(repo, selector)
        assert result["status"] == "invalid_layer_scope"
        assert "module_count" not in result


def test_missing_layer_is_not_guessed_by_basename(repo):
    (repo / "pkg" / "core").mkdir(parents=True)
    result = _read(repo, "core")
    assert result["status"] == "layer_scope_not_found"
    assert "module_count" not in result
