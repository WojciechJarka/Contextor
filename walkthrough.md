# R01-I2-I1E — exact layer scope resolution

## PHYSICAL_LAYER_RESOLUTION

CODE_PATH_PROVED: `get_layer_isolation` rozwiązuje istniejący fizyczny katalog warstwy z jawnej ścieżki absolutnej/względnej lub z jednoznacznego dotted selector. `_dotted_layer_candidates` bada tylko kombinacje komponentów selektora od root, nie skanuje całego repozytorium. Scope raportu pochodzi z pełnej ścieżki targetu, a basename pozostaje etykietą prezentacyjną. Odczyt dedicated report używa `report_io_path`, `data_source` pozostaje ścieżką logiczną.

## AMBIGUITY_WITNESSES

CONTRACT_PROVED: `pkg.a.b` przy czterech możliwych drzewach katalogów zwraca `ambiguous_layer_scope` z pełną listą kandydatów; jawne ścieżki każdego z nich wybierają odpowiedni raport. Brak fizycznego katalogu zwraca `layer_scope_not_found`; target poza repo zwraca `invalid_layer_scope`. Literalny katalog `a.b` działa, gdy dotted selector ma dokładnie jednego kandydata.

## MANUAL_AUTOMATIC_LOOKUP

CONTRACT_PROVED: resolver próbuje current `layer` dla dokładnego targetu, następnie current `automatic_layer`. Test potwierdza automatic przy braku manual oraz pierwszeństwo manual po jego zapisie. Wynik dedicated report zawiera `layer_path` i `report_scope`.

## LIVE_FALLBACK_SCOPE_LIMIT

CODE_PATH_PROVED: LIVE fallback pozostaje dla jednoznacznego dotted scope bez literalnych kropek w komponentach fizycznej ścieżki. Dla `pkg/a.b` bez dedicated report zwraca `layer_report_unavailable`, `reason=live_layer_scope_not_proven` i suggested_action przed pobraniem engine. Test wymusza błąd, gdyby engine został pobrany. Algorytm boundary edges, dependency types, evidence_scope, bounds i fields pozostał niezmieniony; istniejący test LIVE fallback przeszedł.

## FULL_SUMMARY_SCOPE_ISOLATION

CONTRACT_PROVED: fallback FULL summary jest dopuszczony tylko dla dokładnego katalogu top-level. Zagnieżdżone `pkg/core` nie otrzymuje wpisu `core` z layer_index. Jeden zgodny wpis top-level zwraca dane z `layer_path` i `data_source`; duplikaty zwracają `ambiguous_layer_summary`.

## PRESERVED_SEMANTIC_CONTRACTS

`_resolve_cluster_ids`, registry acquisition, `read_registries`, `_LAYER_ORDER`, classification violations, clusters, compact, bounds i fields nie były zmienione. Trzy dotychczasowe testy compact evidence zachowują asercje kolekcji; ich fixtures tworzą fizyczny katalog i mock przyjmuje nowe keyword arguments. Dwa testy starej wspólnej przestrzeni zastąpiono testami repo-scoped lookup i braku current report. Dokumentacja publicznego narzędzia opisuje nowe statusy i reguły fallbacku; JSON jest poprawny.

## TEST_RESULTS

Projektowy CPython 3.15.2: wskazany subset `-k` → 21 passed, 139 deselected, 2 ostrzeżenia zależności w 7.42 s. Niezależny pełny `tests/test_mcp_layer_report_paths.py tests/test_mcp_report_paths.py` → 25 passed w 4.68 s. `git diff --check` dla zmienionych plików bez błędów. Bez produkcyjnego FULL, restartu, stagingu, commitu i push.

## REMAINING_LIMITATIONS

Runtime MCP nie został przeładowany ani zweryfikowany. GUI, CLI i profiler nie były migrowane. Ten etap nie rozstrzyga osobnych kontraktów identyfikatorów klastrów i evidence_scope poza zachowaniem istniejącego kodu.

## EXACT_DIFFS

FILES_CHANGED:
- contextor/mcp/docs/get_layer_isolation.json
- contextor/mcp/tools/get_layer_isolation.py
- tests/mcp/tools/test_compact_evidence_contract.py
- tests/test_mcp_regressions.py
- tests/test_mcp_layer_report_paths.py

FULL_DIFF:

```diff
diff --git a/contextor/mcp/docs/get_layer_isolation.json b/contextor/mcp/docs/get_layer_isolation.json
index ce41323..b38b9fb 100644
--- a/contextor/mcp/docs/get_layer_isolation.json
+++ b/contextor/mcp/docs/get_layer_isolation.json
@@ -6,17 +6,23 @@
   ],
   "parameters": [
     "repo_path (string, required): canonical repository root.",
-    "layer_name (string, required): target architectural layer name or path selector (accepts dotted layer names and nested layer paths).",
+    "layer_name (string, required): physical layer directory, expressed as an absolute repository-contained path, repository-relative path, or unambiguous dotted selector. Ambiguous dotted selectors require an explicit path.",
     "max_clusters (integer or null, default 8): maximum number of cluster entries to return; pass null for unlimited clusters.",
     "max_boundary_violations (integer or null, default 10): maximum number of boundary violations to return; pass null for unlimited violations.",
     "compact (boolean, default true): when true, returns up to 3 bounded evidence items per non-empty collection with total, truncated, and expand metadata; set to false for full items.",
     "fields (array of strings or null, default null): optional projection list of top-level keys to return; null returns the full response."
   ],
   "behavior": [
-    "1. Uses a dedicated layer report when present and otherwise derives bounded boundary evidence from canonical LIVE state.\n2. Clusters and boundary violations are independently bounded by max_clusters and max_boundary_violations.\n3. Collections always expose total and truncated metadata with expand instructions.\n4. Preserves full requested layer identity without imposing artificial hierarchy changes."
+    "1. Resolves an existing repository-contained layer directory. Reads the manual current report for that exact scope, then the automatic current report for the same scope. If neither exists, canonical LIVE boundary evidence is used only when the dotted scope is unambiguous and contains no literal dotted directory components. FULL summary fallback is restricted to the exact top-level directory.\n2. Clusters and boundary violations are independently bounded by max_clusters and max_boundary_violations.\n3. Collections always expose total and truncated metadata with expand instructions.\n4. Preserves full requested layer identity without imposing artificial hierarchy changes."
   ],
   "freshness": [],
-  "errors": [],
+  "errors": [
+    "invalid_layer_scope: invalid or external layer path.",
+    "layer_scope_not_found: no matching physical directory.",
+    "ambiguous_layer_scope: multiple directories match the dotted selector; use an explicit path.",
+    "layer_report_unavailable: no suitable report or permitted fallback.",
+    "ambiguous_layer_summary: duplicate entries for the selected top-level directory."
+  ],
   "usage_notes": [
     "LLM use: call before moving modules or changing layer boundaries. Resolve a\ntruncated tail only when the planned edit touches that omitted evidence."
   ],
diff --git a/contextor/mcp/tools/get_layer_isolation.py b/contextor/mcp/tools/get_layer_isolation.py
index f52fa82..5d85c5f 100644
--- a/contextor/mcp/tools/get_layer_isolation.py
+++ b/contextor/mcp/tools/get_layer_isolation.py
@@ -1,5 +1,6 @@
 import json
 from pathlib import Path
+from contextor.core.paths import report_io_path
 
 from contextor.core.report_query import registry_maps_from_state
 from contextor.mcp import query_helpers
@@ -7,6 +8,66 @@ from contextor.mcp import runtime as mcp_runtime
 from contextor.mcp import report_helpers
 
 
+def _dotted_layer_candidates(root: Path, selector: str) -> tuple[Path, ...]:
+    """Resolve existing directories without guessing dot separators."""
+    parts = selector.split(".")
+    pending = [(root, 0)]
+    visited = set()
+    matches = set()
+    while pending:
+        parent, offset = pending.pop()
+        state = (parent, offset)
+        if state in visited:
+            continue
+        visited.add(state)
+        if offset == len(parts):
+            matches.add(parent)
+            continue
+        for end in range(offset + 1, len(parts) + 1):
+            component = ".".join(parts[offset:end])
+            if component in {"", ".", ".."}:
+                continue
+            candidate = parent / component
+            if not report_io_path(candidate).is_dir():
+                continue
+            resolved = candidate.resolve()
+            if not resolved.is_relative_to(root):
+                continue
+            pending.append((resolved, end))
+    return tuple(sorted(matches, key=lambda path: path.as_posix()))
+
+
+def _resolve_layer_candidates(root: Path, selector: str) -> tuple[Path, ...]:
+    """Resolve a physical layer directory or its dotted selector."""
+    raw = selector.strip()
+    if not raw:
+        raise ValueError("Layer selector cannot be empty")
+    candidate = Path(raw).expanduser()
+    explicit_path = (
+        candidate.is_absolute()
+        or bool(candidate.anchor)
+        or "/" in raw
+        or "\\" in raw
+        or raw in {".", ".."}
+    )
+    if explicit_path:
+        if candidate.anchor and not candidate.is_absolute():
+            raise ValueError("Layer path must be absolute or repository-relative")
+        if not candidate.is_absolute():
+            candidate = root / candidate
+        resolved = candidate.resolve()
+        if not resolved.is_relative_to(root):
+            raise ValueError("Layer path is outside the repository")
+        if not report_io_path(resolved).is_dir():
+            return ()
+        return (resolved,)
+    return _dotted_layer_candidates(root, raw)
+
+
+def _layer_resolution_error(status: str, selector: str, **details) -> str:
+    return json.dumps({"status": status, "layer": selector, **details}, indent=2, ensure_ascii=False)
+
+
 def _resolve_cluster_ids(
     cluster: dict,
     module_names: dict,
@@ -35,20 +96,38 @@ def get_layer_isolation(
     fields: list[str] | None = None,
 ) -> str:
     root = Path(repo_path).expanduser().resolve()
-    repo_name = root.name
-
-    raw_layer = str(layer_name).strip().replace("\\", "/").strip("/")
-    candidate = Path(raw_layer).expanduser()
-    if candidate.is_absolute():
-        try:
-            raw_layer = candidate.resolve().relative_to(root).as_posix()
-        except ValueError:
-            return f"Error: Layer path '{candidate}' is outside the repository."
-    requested_layer = raw_layer.replace("/", ".")
-    normalized_layer_name = requested_layer.rsplit(".", 1)[-1]
-
-    ga_path = report_helpers.get_canonical_report(root, f"{repo_name}_{normalized_layer_name}_graph_analytics.json")
+    try:
+        candidates = _resolve_layer_candidates(root, layer_name)
+    except (OSError, ValueError, RuntimeError) as exc:
+        return _layer_resolution_error("invalid_layer_scope", layer_name, reason=str(exc))
+    if not candidates:
+        return _layer_resolution_error("layer_scope_not_found", layer_name)
+    if len(candidates) != 1:
+        return _layer_resolution_error(
+            "ambiguous_layer_scope", layer_name,
+            candidates=[path.relative_to(root).as_posix() for path in candidates],
+        )
+    layer_target = candidates[0]
+    relative = layer_target.relative_to(root)
+    layer_path = relative.as_posix()
+    requested_layer = ".".join(relative.parts) or "."
+    normalized_layer_name = layer_target.name
+    report_scope = "layer"
+    ga_path = report_helpers.get_canonical_report(root, "graph_analytics.json", scope=report_scope, target=layer_target)
+    if ga_path is None:
+        report_scope = "automatic_layer"
+        ga_path = report_helpers.get_canonical_report(root, "graph_analytics.json", scope=report_scope, target=layer_target)
     if not ga_path:
+        if (
+            not relative.parts
+            or any("." in part for part in relative.parts)
+            or len(_dotted_layer_candidates(root, requested_layer)) != 1
+        ):
+            return _layer_resolution_error(
+                "layer_report_unavailable", layer_name, layer_path=layer_path,
+                reason="live_layer_scope_not_proven",
+                suggested_action={"tool": "analyze_layer", "repo_path": str(root), "layer_path": str(layer_target)},
+            )
         engine = mcp_runtime.get_or_init_engine(root)
         if engine and engine.state.dependency_graph:
             graph = engine.state.dependency_graph
@@ -121,6 +200,7 @@ def get_layer_isolation(
                 result = {
                     "layer": requested_layer,
                     "report_layer": normalized_layer_name,
+                    "layer_path": layer_path,
                     "data_source": "live_canonical_graph",
                     "module_count": len(layer_modules),
                     "clusters": cluster_view,
@@ -140,24 +220,34 @@ def get_layer_isolation(
                         )
                     result = {field: result[field] for field in fields}
                 return json.dumps(result, indent=2)
-        summary_path = report_helpers.get_canonical_report(root, f"{repo_name}_summary.json")
-        if not summary_path:
+        if len(relative.parts) != 1:
+            return _layer_resolution_error(
+                "layer_report_unavailable", layer_name, layer_path=layer_path,
+                reason="no_dedicated_report_or_live_layer_evidence",
+            )
+        summary_path = report_helpers.get_canonical_report(root, "summary.json")
+        if summary_path is None:
             return f"Error: No layer report found for '{normalized_layer_name}' and no global summary found."
         try:
-            summary = json.loads(summary_path.read_text(encoding="utf-8"))
-            for layer in summary.get("layer_index", []):
-                if layer.get("layer") == normalized_layer_name:
-                    return json.dumps(layer, indent=2)
-            return (
-                f"Layer '{requested_layer}' has no dedicated report and is not "
-                "present in the global top-level layer index. Run analyze_layer "
-                "for this nested layer first."
+            summary = json.loads(report_io_path(summary_path).read_text(encoding="utf-8"))
+            matches = [layer for layer in summary.get("layer_index", []) if layer.get("layer") == layer_path]
+            if len(matches) > 1:
+                return _layer_resolution_error(
+                    "ambiguous_layer_summary", layer_name, layer_path=layer_path,
+                    data_source=str(summary_path),
+                )
+            if len(matches) == 1:
+                result = {**matches[0], "layer_path": layer_path, "data_source": str(summary_path)}
+                return json.dumps(result, indent=2)
+            return _layer_resolution_error(
+                "layer_report_unavailable", layer_name, layer_path=layer_path,
+                reason="layer_not_in_global_top_level_index",
             )
         except Exception as e:
             return f"Error reading fallback layer info: {e}"
 
     try:
-        ga = json.loads(ga_path.read_text(encoding="utf-8"))
+        ga = json.loads(report_io_path(ga_path).read_text(encoding="utf-8"))
         engine = None
         try:
             engine = mcp_runtime.get_or_init_engine(root)
@@ -257,6 +347,8 @@ def get_layer_isolation(
         result = {
             "layer": requested_layer,
             "report_layer": normalized_layer_name,
+            "layer_path": layer_path,
+            "report_scope": report_scope,
             "data_source": str(ga_path),
             "module_count": ga.get("module_count", 0),
             "clusters": cluster_collection,
diff --git a/tests/mcp/tools/test_compact_evidence_contract.py b/tests/mcp/tools/test_compact_evidence_contract.py
index 3c47862..336a057 100644
--- a/tests/mcp/tools/test_compact_evidence_contract.py
+++ b/tests/mcp/tools/test_compact_evidence_contract.py
@@ -233,6 +233,7 @@ def test_compact_evidence_contract__report_diff_layers_include_evidence(tmp_path
 
 def test_compact_evidence_contract__layer_isolation_collections_include_evidence(tmp_path, monkeypatch):
     from contextor.mcp import report_helpers
+    (tmp_path / "adapter").mkdir()
 
     # adapter is rank 6, ui is rank 1 -> adapter calling ui is a violation
     ga_file = tmp_path / "testrepo_adapter_graph_analytics.json"
@@ -257,7 +258,7 @@ def test_compact_evidence_contract__layer_isolation_collections_include_evidence
         "dependency_type_breakdown": {"hard": 4},
     }
     ga_file.write_text(json.dumps(ga_payload), encoding="utf-8")
-    monkeypatch.setattr(report_helpers, "get_canonical_report", lambda root, name: ga_file)
+    monkeypatch.setattr(report_helpers, "get_canonical_report", lambda root, name, **kwargs: ga_file)
     monkeypatch.setattr(
         query_helpers,
         "read_registries",
@@ -290,6 +291,7 @@ def test_compact_evidence_contract__layer_isolation_collections_include_evidence
 
 def test_compact_evidence_contract__layer_isolation_report_noncompact_shape_unchanged(tmp_path, monkeypatch):
     from contextor.mcp import report_helpers
+    (tmp_path / "adapter").mkdir()
 
     ga_file = tmp_path / "testrepo_adapter_graph_analytics.json"
     ga_payload = {
@@ -311,7 +313,7 @@ def test_compact_evidence_contract__layer_isolation_report_noncompact_shape_unch
         "dependency_type_breakdown": {"hard": 4},
     }
     ga_file.write_text(json.dumps(ga_payload), encoding="utf-8")
-    monkeypatch.setattr(report_helpers, "get_canonical_report", lambda root, name: ga_file)
+    monkeypatch.setattr(report_helpers, "get_canonical_report", lambda root, name, **kwargs: ga_file)
     monkeypatch.setattr(
         query_helpers,
         "read_registries",
@@ -350,6 +352,7 @@ def test_compact_evidence_contract__layer_isolation_report_noncompact_shape_unch
 
 def test_compact_evidence_contract__layer_isolation_live_fallback_preserves_evidence_scope(tmp_path, monkeypatch):
     from contextor.mcp import report_helpers
+    (tmp_path / "adapter").mkdir()
 
     class Graph:
         hard_edges = {
@@ -364,7 +367,7 @@ def test_compact_evidence_contract__layer_isolation_live_fallback_preserves_evid
     class Engine:
         state = State()
 
-    monkeypatch.setattr(report_helpers, "get_canonical_report", lambda root, name: None)
+    monkeypatch.setattr(report_helpers, "get_canonical_report", lambda root, name, **kwargs: None)
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda root: Engine())
 
     # 1. Compact live fallback
diff --git a/tests/test_mcp_regressions.py b/tests/test_mcp_regressions.py
index 49e853b..fe91517 100644
--- a/tests/test_mcp_regressions.py
+++ b/tests/test_mcp_regressions.py
@@ -3680,6 +3680,8 @@ def test_module_context_compact_max_items_none_caps_evidence_to_three(
 def test_layer_isolation_addresses_nested_dotted_and_path_layers(
     tmp_path, monkeypatch, query
 ):
+    target = tmp_path / "contextor" / "core" / "reporting_engine"
+    target.mkdir(parents=True)
     report = tmp_path / "nested_graph.json"
     report.write_text(
         json.dumps(
@@ -3695,9 +3697,9 @@ def test_layer_isolation_addresses_nested_dotted_and_path_layers(
     )
     requested = []
 
-    def canonical(_root, filename):
-        requested.append(filename)
-        return report if filename.endswith("_reporting_engine_graph_analytics.json") else None
+    def canonical(_root, filename, *, scope="full", target=None):
+        requested.append((filename, scope, target))
+        return report if filename == "graph_analytics.json" and scope == "layer" else None
 
     monkeypatch.setattr(report_helpers, "get_canonical_report", canonical)
     monkeypatch.setattr(query_helpers, "read_registries",
@@ -3708,60 +3710,44 @@ def test_layer_isolation_addresses_nested_dotted_and_path_layers(
         asyncio.run(mcp_server.get_layer_isolation.fn(str(tmp_path), query))
     )
 
-    assert requested == [
-        f"{tmp_path.name}_reporting_engine_graph_analytics.json"
-    ]
+    assert requested == [("graph_analytics.json", "layer", target)]
     assert result["layer"] == "contextor.core.reporting_engine"
     assert result["report_layer"] == "reporting_engine"
+    assert result["layer_path"] == "contextor/core/reporting_engine"
+    assert result["report_scope"] == "layer"
     assert result["module_count"] == 2
 
 
-def test_layer_isolation_reads_report_from_shared_output_dir(tmp_path, monkeypatch):
-    repo = tmp_path / "sample_repo"
-    repo.mkdir()
-    reports = tmp_path / "shared_reports"
-    reports.mkdir()
-    report = reports / "sample_repo_package_graph_analytics.json"
-    report.write_text(
-        json.dumps(
-            {
-                "module_count": 1,
-                "modules": {},
-                "module_dependency_matrix": {},
-                "shared_usage_clusters": [],
-                "dependency_type_breakdown": {},
-            }
-        ),
-        encoding="utf-8",
-    )
-    monkeypatch.setattr(report_helpers, "resolve_output_dir", lambda: reports)
-    monkeypatch.setattr(query_helpers, "read_registries",
-        lambda _root: ({}, {}, {}, {}),
-    )
-
-    result = json.loads(
-        asyncio.run(mcp_server.get_layer_isolation.fn(str(repo), "package"))
-    )
-
+def test_layer_isolation_reads_repository_scoped_report(isolated_dirs, monkeypatch):
+    from contextor.core.paths import atomic_write, current_report_dir, report_io_path
+    from contextor.core.repository_identity import ensure_repository_identity
+    repo = isolated_dirs / "sample_repo"
+    target = repo / "package"
+    target.mkdir(parents=True)
+    ensure_repository_identity(repo)
+    report = current_report_dir(repo, "layer", target) / "graph_analytics.json"
+    atomic_write(report_io_path(report), json.dumps({
+        "module_count": 1, "modules": {}, "module_dependency_matrix": {},
+        "shared_usage_clusters": [], "dependency_type_breakdown": {},
+    }))
+    monkeypatch.setattr(query_helpers, "read_registries", lambda _root: ({}, {}, {}, {}))
+    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
+    result = json.loads(asyncio.run(mcp_server.get_layer_isolation.fn(str(repo), "package")))
     assert result["module_count"] == 1
     assert result["data_source"] == str(report)
+    assert result["layer_path"] == "package"
+    assert result["report_scope"] == "layer"
     assert not (repo / "output").exists()
 
 
-def test_layer_isolation_handles_missing_shared_output_dir(tmp_path, monkeypatch):
-    repo = tmp_path / "sample_repo"
-    repo.mkdir()
-    monkeypatch.setattr(
-        report_helpers,
-        "resolve_output_dir",
-        lambda: tmp_path / "missing_reports",
-    )
-
+def test_layer_isolation_handles_missing_repository_output(isolated_dirs, monkeypatch):
+    from contextor.core.repository_identity import ensure_repository_identity
+    repo = isolated_dirs / "sample_repo"
+    (repo / "package").mkdir(parents=True)
+    ensure_repository_identity(repo)
+    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
     result = asyncio.run(mcp_server.get_layer_isolation.fn(str(repo), "package"))
-
-    assert result == (
-        "Error: No layer report found for 'package' and no global summary found."
-    )
+    assert result == "Error: No layer report found for 'package' and no global summary found."
 
 
 def test_symbol_implementation_previews_costs_and_fetches_complete_ast_symbols(
diff --git a/tests/test_mcp_layer_report_paths.py b/tests/test_mcp_layer_report_paths.py
new file mode 100644
index 0000000..3b507ae
--- /dev/null
+++ b/tests/test_mcp_layer_report_paths.py
@@ -0,0 +1,152 @@
+import json
+
+import pytest
+
+from contextor.core.paths import atomic_write, current_report_dir, report_io_path
+from contextor.core.repository_identity import ensure_repository_identity
+from contextor.mcp import query_helpers
+from contextor.mcp import runtime as mcp_runtime
+from contextor.mcp.tools.get_layer_isolation import get_layer_isolation
+
+
+@pytest.fixture
+def repo(isolated_dirs, monkeypatch):
+    root = isolated_dirs / "repo"
+    root.mkdir()
+    ensure_repository_identity(root)
+    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
+    monkeypatch.setattr(query_helpers, "read_registries", lambda _root: ({}, {}, {}, {}))
+    return root.resolve()
+
+
+def _write_layer_report(root, target, count, scope="layer"):
+    path = current_report_dir(root, scope, target) / "graph_analytics.json"
+    atomic_write(report_io_path(path), json.dumps({
+        "module_count": count, "modules": {}, "module_dependency_matrix": {},
+        "shared_usage_clusters": [], "dependency_type_breakdown": {},
+    }))
+    return path
+
+
+def _write_summary(root, entries):
+    path = current_report_dir(root) / "summary.json"
+    atomic_write(report_io_path(path), json.dumps({"layer_index": entries}))
+    return path
+
+
+def _read(root, selector):
+    return json.loads(get_layer_isolation(str(root), selector))
+
+
+def test_same_basename_nested_layers_do_not_collide(repo):
+    first, second = repo / "pkg" / "a" / "core", repo / "pkg" / "b" / "core"
+    first.mkdir(parents=True)
+    second.mkdir(parents=True)
+    first_report = _write_layer_report(repo, first, 3)
+    second_report = _write_layer_report(repo, second, 7)
+    for target, path, count in ((first, first_report, 3), (second, second_report, 7)):
+        relative = target.relative_to(repo)
+        for selector in (str(target), relative.as_posix(), ".".join(relative.parts)):
+            result = _read(repo, selector)
+            assert result["module_count"] == count
+            assert result["layer_path"] == relative.as_posix()
+            assert result["data_source"] == str(path)
+            assert result["report_scope"] == "layer"
+
+
+def test_ambiguous_dotted_selector_is_not_guessed(repo):
+    targets = (repo / "pkg" / "a" / "b", repo / "pkg" / "a.b", repo / "pkg.a" / "b", repo / "pkg.a.b")
+    for count, target in enumerate(targets, start=1):
+        target.mkdir(parents=True)
+        _write_layer_report(repo, target, count)
+    result = _read(repo, "pkg.a.b")
+    assert result["status"] == "ambiguous_layer_scope"
+    assert set(result["candidates"]) == {target.relative_to(repo).as_posix() for target in targets}
+    assert "module_count" not in result
+    for count, target in enumerate(targets, start=1):
+        result = _read(repo, str(target))
+        assert result["module_count"] == count
+        assert result["layer_path"] == target.relative_to(repo).as_posix()
+
+
+def test_unambiguous_literal_dotted_directory(repo):
+    target = repo / "pkg" / "a.b"
+    target.mkdir(parents=True)
+    path = _write_layer_report(repo, target, 4)
+    result = _read(repo, "pkg.a.b")
+    assert result["layer_path"] == "pkg/a.b"
+    assert result["module_count"] == 4
+    assert result["data_source"] == str(path)
+
+
+def test_manual_report_precedes_automatic_report(repo):
+    target = repo / "pkg"
+    target.mkdir()
+    automatic = _write_layer_report(repo, target, 8, scope="automatic_layer")
+    result = _read(repo, "pkg")
+    assert result["module_count"] == 8
+    assert result["report_scope"] == "automatic_layer"
+    assert result["data_source"] == str(automatic)
+    manual = _write_layer_report(repo, target, 3)
+    result = _read(repo, "pkg")
+    assert result["module_count"] == 3
+    assert result["report_scope"] == "layer"
+    assert result["data_source"] == str(manual)
+
+
+def test_missing_dedicated_nested_layer_never_uses_top_level(repo):
+    target = repo / "pkg" / "core"
+    target.mkdir(parents=True)
+    (repo / "core").mkdir()
+    _write_summary(repo, [{"layer": "core", "module_count": 99}])
+    result = _read(repo, "pkg/core")
+    assert result["status"] == "layer_report_unavailable"
+    assert result["layer_path"] == "pkg/core"
+    assert "module_count" not in result
+
+
+def test_exact_top_level_summary_fallback(repo):
+    (repo / "core").mkdir()
+    path = _write_summary(repo, [{"layer": "core", "module_count": 9}])
+    result = _read(repo, "core")
+    assert result["layer"] == "core"
+    assert result["layer_path"] == "core"
+    assert result["module_count"] == 9
+    assert result["data_source"] == str(path)
+
+
+def test_ambiguous_summary_is_not_selected(repo):
+    (repo / "core").mkdir()
+    _write_summary(repo, [{"layer": "core", "module_count": 3}, {"layer": "core", "module_count": 7}])
+    result = _read(repo, "core")
+    assert result["status"] == "ambiguous_layer_summary"
+    assert "module_count" not in result
+
+
+def test_literal_dotted_scope_does_not_use_unproven_live_prefix(repo, monkeypatch):
+    target = repo / "pkg" / "a.b"
+    target.mkdir(parents=True)
+    def forbidden(*args, **kwargs):
+        pytest.fail("Unproven physical scope queried LIVE fallback")
+    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", forbidden)
+    result = _read(repo, "pkg/a.b")
+    assert result["status"] == "layer_report_unavailable"
+    assert result["reason"] == "live_layer_scope_not_proven"
+    assert result["layer_path"] == "pkg/a.b"
+    assert "module_count" not in result
+
+
+def test_outside_layer_is_rejected(repo):
+    outside = repo.parent / "outside"
+    outside.mkdir()
+    for selector in (str(outside), "../outside"):
+        result = _read(repo, selector)
+        assert result["status"] == "invalid_layer_scope"
+        assert "module_count" not in result
+
+
+def test_missing_layer_is_not_guessed_by_basename(repo):
+    (repo / "pkg" / "core").mkdir(parents=True)
+    result = _read(repo, "core")
+    assert result["status"] == "layer_scope_not_found"
+    assert "module_count" not in result
```
