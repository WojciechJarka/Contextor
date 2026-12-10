# R01-I1-R3 — targeted implementation correction

## FIXED_PROJECTION

DIRECT_EVIDENCE: gałąź `representation is None` wpisuje `report_identity` i `source_report_digest` przed walidacją i projekcją `fields`; po projekcji dołącza je ponownie. `allowed_fields=set(result)`. Parametryzowane testy obejmują 4 reprezentacje × 4 warianty `fields` i potwierdzają poprawny JSON oraz obie metadane.

## RESTORED_REGRESSION_COVERAGE

CODE_PATH_PROVED: rzeczywisty związany raport historyczny v4 zastąpił niezwiązane fixtures v3 w odtworzonych scenariuszach MCP. Zachowano kompletne bloki i zagnieżdżone metadane, public API z dunder, bounded/unbounded selection, evidence_limit=0/None/ujemny, parametry i wykonywalność retry, walidację representation, pierwszeństwo representation nad resolve_indices, parity named/indexed, odmienną kolejność nazw i ID, auto poniżej/powyżej progu, zgodność długości candidate bytes z retry, auto bez artifacts, ponowną negocjację po rozszerzeniu evidence oraz scope mismatch failsafe. Zmienione zgodnie z v4: brak `resolve_via=lookup_index_entries`; obowiązkowe metadane identity; odmowa admission dla nieznanych ID; brak fallback do bieżącego registry. W GUI zachowano public selection, zero-consumer artifact, pełny zagnieżdżony blok i kompletne przepisywanie. Dawne oczekiwania pomijania nieznanych ID są sprzeczne z admission v4.

## GUI_METADATA

DIRECT_EVIDENCE: obie projekcje GUI opisują zweryfikowany raport schema-v4 i historyczny indeks. Poprawiono docstring i komentarz o `index_dictionary.json`; semantyka selekcji pozostaje dotychczasowa.

## ACTUAL_GC_WITNESS

CONTRACT_PROVED: test potwierdza obecność badanych ID w recovery po `sync_with_workspace(set(), set())`, wywołuje GC z limitami 0 i po transakcji potwierdza brak ID w aktywnych mapach oraz recovery. Historyczny odczyt zachowuje pierwotne mapowania.

## INDEPENDENT_NEGATIVE_TESTS

CONTRACT_PROVED: dwa repozytoria mają te same tekstowe ID, lecz różne nazwy modułu i artefaktu. Test podstawienia indeksu tworzy dwa różne prawdziwe katalogi w tym samym repo i oczekuje `report_digest_mismatch` po podmianie samego `index_digest`. Niezależny test readera wstawia istniejący, semantycznie błędny definer ID i oblicza SHA-256 bez `_report_digest`; reader odmawia `artifact_definer_identity_mismatch`.

## PRODUCER_ADMISSION

CODE_PATH_PROVED: testy produkcyjnych FULL i layer odczytują current i snapshot przez `read_bound_report`, więc weryfikują admission obu zapisów oraz zgodność dokumentów. Usunięto zduplikowany blok asercji FULL.

## TEST_RESULTS

Projektowy CPython 3.15.2: 117 passed, 2 ostrzeżenia zależności w celowanym zbiorze `test_report_identity.py`, `test_indexed_report_query.py`, `test_gui_parser_indexed.py`, `test_extract_indexed_report_context.py`, FULL/layer producer i MCP docs contract. Po dodaniu końcowego GUI testu: 68 passed, 2 ostrzeżenia zależności dla trzech zmienionych modułów testowych. `git diff --check -- contextor tests` bez błędów. Nie uruchomiono pełnego suite, produkcyjnego FULL ani restartu MCP.

## REMAINING_LIMITATIONS

UNKNOWN: aktywny runtime MCP nie został przeładowany, więc ten etap nie certyfikuje LIVE. Nie wykonywano stagingu, commitu ani push.

## FILES_CHANGED

- contextor/mcp/tools/extract_indexed_report_context.py
- contextor/ui/gui_parser.py
- tests/mcp/tools/test_extract_indexed_report_context.py
- tests/test_gui_parser_indexed.py
- tests/test_pipeline.py
- tests/test_report_identity.py
- tests/test_repository_identity_initialization.py

## EXACT_DIFFS / FULL_DIFF

```diff
diff --git a/contextor/mcp/tools/extract_indexed_report_context.py b/contextor/mcp/tools/extract_indexed_report_context.py
index 46f4f53..7f4d221 100644
--- a/contextor/mcp/tools/extract_indexed_report_context.py
+++ b/contextor/mcp/tools/extract_indexed_report_context.py
@@ -122,8 +122,10 @@ def extract_indexed_report_context(
                     },
                 }
 
+            result["report_identity"] = report["report_identity"]
+            result["source_report_digest"] = report["report_digest"]
             if fields is not None:
-                allowed_fields = set(result) | {"report_identity", "source_report_digest"}
+                allowed_fields = set(result)
                 unknown_fields = sorted(set(fields) - allowed_fields)
                 if unknown_fields:
                     return json.dumps({
diff --git a/contextor/ui/gui_parser.py b/contextor/ui/gui_parser.py
index aa51d49..2432ece 100644
--- a/contextor/ui/gui_parser.py
+++ b/contextor/ui/gui_parser.py
@@ -38,7 +38,7 @@ def find_contextor_registry(repo_path):
 
 
 def rewrite_index_to_text(json_path, repo_path, output_dir="output"):
-    """Rewrite a complete compact report through the shared active/recovery validator."""
+    """Rewrite a verified compact report with its historical index."""
 
     if not os.path.exists(json_path):
         raise FileNotFoundError(f"File {json_path} does not exist.")
@@ -55,8 +55,8 @@ def rewrite_index_to_text(json_path, repo_path, output_dir="output"):
     rewritten_data = {
         "_format_version": "4_text",
         "_format_note": (
-            "Rewritten from schema v3 using persistent identity registries "
-            "and recovery dictionaries."
+            "Named projection of a verified schema-v4 compact "
+            "artifact report using its historical index."
         ),
         "report_header": data.get("report_header", {}),
         "runtime": data.get("runtime", {}),
@@ -102,9 +102,7 @@ def rewrite_index_to_text(json_path, repo_path, output_dir="output"):
     return output_path
 
 # ==========================================================
-# WARNING: INDEXED DEPENDENCY
-# This parser expects a Compact Artifacts Report (schema v3) 
-# and requires an associated index_dictionary.json.
+# This parser requires a verified schema-v4 compact report and its historical index.
 # ==========================================================
 def parse_and_filter_json(json_path, search_term, repo_path, output_dir="output", public_api_only=False):
     """Select complete indexed artifact blocks and save their resolved text form."""
@@ -128,7 +126,10 @@ def parse_and_filter_json(json_path, search_term, repo_path, output_dir="output"
 
     parsed_data = {
         "_format_version": "4_text",
-        "_format_note": data.get("_format_note", ""),
+        "_format_note": (
+            "Filtered named projection of a verified schema-v4 "
+            "compact artifact report using its historical index."
+        ),
         "report_header": data.get("report_header", {}),
         "runtime": data.get("runtime", {}),
         "debug_info": data.get("debug_info", {}),
diff --git a/tests/mcp/tools/test_extract_indexed_report_context.py b/tests/mcp/tools/test_extract_indexed_report_context.py
index 031f6fe..be0aa8c 100644
--- a/tests/mcp/tools/test_extract_indexed_report_context.py
+++ b/tests/mcp/tools/test_extract_indexed_report_context.py
@@ -2,11 +2,167 @@ import json
 import hashlib
 from types import SimpleNamespace
 
+import pytest
+
 from contextor.core.report_identity import _canonical_bytes, _report_digest, bind_compact_artifact_report
 from contextor.mcp.tools.extract_indexed_report_context import extract_indexed_report_context
 from tests.test_report_identity import bound_report
 
 
+@pytest.mark.parametrize("representation", [None, "named", "indexed", "auto"])
+@pytest.mark.parametrize("fields", [["report_identity"], ["source_report_digest"], ["report_identity", "source_report_digest"], []])
+def test_identity_fields_projection_is_total(tmp_path, representation, fields):
+    report, path, _, _, _ = bound_report(tmp_path / "repo")
+    result = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
+        representation=representation, fields=fields,
+    ))
+    assert result["report_identity"] == report["report_identity"]
+    assert result["source_report_digest"] == report["report_digest"]
+
+
+def _bound_selection(tmp_path, *, large=False):
+    report, path, registry, module_id, _ = bound_report(tmp_path / "repo")
+    names = [f"consumer.module_{i:03d}" for i in range(60 if large else 5)]
+    artifacts = ["pkg::zeta", "pkg::alpha", "pkg::_helper", "pkg::__enter__"]
+    with registry.transaction():
+        registry.sync_with_workspace({"pkg", *names}, set(artifacts))
+        ids = [registry.get_module_id(name) for name in names]
+        blocks = {}
+        for name in artifacts:
+            artifact_id = registry.get_artifact_id(name)
+            blocks[artifact_id] = {
+                "artifact_id": artifact_id, "definer_module": module_id,
+                "consumer_module_indices": ids if name == "pkg::zeta" else [],
+                "consumer_count": len(ids) if name == "pkg::zeta" else 0,
+                "nested": {"text": "complete }, block"},
+            }
+        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
+        raw["_format_version"] = "3"
+        raw["artifacts"] = blocks
+        raw["artifact_count"] = len(blocks)
+        paths = {"pkg": SimpleNamespace(path="pkg.py")}
+        paths.update({name: SimpleNamespace(path=f"consumer/{i:03d}.py") for i, name in enumerate(names)})
+        bound = bind_compact_artifact_report(raw, registry, paths)
+    path.write_bytes(_canonical_bytes(bound))
+    return bound, path, registry, names
+
+
+def _extract(path, **kwargs):
+    return json.loads(extract_indexed_report_context(
+        repo_path=str(path.parent), query="pkg.py", report_path=str(path), **kwargs,
+    ))
+
+
+def test_restored_full_blocks_public_api_and_selection(tmp_path):
+    report, path, _, _ = _bound_selection(tmp_path)
+    all_result = _extract(path, evidence_limit=None, max_items=None)
+    assert len(all_result["artifacts"]) == 4
+    assert all(block["nested"]["text"] == "complete }, block" for block in all_result["artifacts"].values())
+    assert all_result["report_identity"] == report["report_identity"]
+    public = _extract(path, public_api_only=True, max_items=None)
+    assert set(public["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::__enter__"}
+    bounded = _extract(path, max_items=1)
+    assert bounded["artifact_count"] == 1
+    assert bounded["total_artifact_count"] == 4
+    assert bounded["truncated"] is True
+    assert len(_extract(path, max_items=None)["artifacts"]) == 4
+
+
+def test_restored_evidence_and_executable_retries(tmp_path):
+    _, path, _, names = _bound_selection(tmp_path)
+    default = _extract(path)
+    item = default["artifacts"]["pkg::zeta"]
+    assert item["consumer_modules"] == names[:3]
+    assert item["consumer_count"] == len(names)
+    assert item["consumer_modules_truncated"] is True
+    assert default["artifacts"]["pkg::alpha"]["consumer_modules_truncated"] is False
+    for limit in (0, -1):
+        zero = _extract(path, evidence_limit=limit)
+        assert zero["artifacts"]["pkg::zeta"]["consumer_modules"] == []
+        assert zero["artifacts"]["pkg::zeta"]["consumer_modules_truncated"] is True
+    full = _extract(path, evidence_limit=None)
+    assert full["artifacts"]["pkg::zeta"]["consumer_modules"] == names
+    assert "expand" not in full
+    assert "expand" not in _extract(path, fields=["resolution"])
+    assert "expand" in _extract(path, fields=["artifacts"])
+    custom = _extract(path, resolve_indices=False, public_api_only=True, max_items=4, fields=["artifacts"], evidence_limit=1)
+    for retry_name, expected_max in (("retry_with_full_evidence", 4), ("retry_fully_lossless", None)):
+        retry = custom["expand"][retry_name]
+        assert retry == {"query": "pkg.py", "report_path": str(path), "resolve_indices": False,
+                         "public_api_only": True, "max_items": expected_max, "fields": ["artifacts"], "evidence_limit": None}
+        result = _extract(path, **{k: v for k, v in retry.items() if k not in {"query", "report_path"}})
+        assert result["artifacts"]
+
+
+def test_restored_representation_selection_and_auto_candidates(tmp_path):
+    report, path, _, _ = _bound_selection(tmp_path, large=True)
+    invalid = _extract(path, representation="xml")
+    assert invalid["allowed_representations"] == ["auto", "indexed", "named"]
+    legacy = _extract(path, representation=None)
+    assert "representation" not in legacy
+    assert legacy["source_report_digest"] == report["report_digest"]
+    named = _extract(path, representation="named", resolve_indices=False, max_items=2)
+    indexed = _extract(path, representation="indexed", resolve_indices=True, max_items=2)
+    assert named["representation"] == "named"
+    assert indexed["representation"] == "indexed"
+    assert "resolve_via" not in indexed
+    assert [v["artifact_id"] for v in named["artifacts"].values()] == [v["artifact_id"] for v in indexed["artifacts"].values()]
+    legacy_first = next(iter(_extract(path, max_items=1)["artifacts"].values()))["artifact_id"]
+    indexed_first = next(iter(_extract(path, representation="indexed", max_items=1)["artifacts"].values()))["artifact_id"]
+    assert legacy_first != indexed_first
+    small = _extract(path, representation="auto", max_items=1, evidence_limit=0)
+    assert small["representation"] == "named"
+    assert small["requested_representation"] == "auto"
+    decision = _extract(path, representation="auto", max_items=None, evidence_limit=None)
+    assert decision["status"] == "representation_decision_required"
+    assert "artifacts" not in decision
+    assert decision["sizes"]["bytes_saved"] >= 512
+    for mode in ("named", "indexed"):
+        options = decision["options"][mode]
+        result_bytes = extract_indexed_report_context(
+            repo_path=str(path.parent), **options,
+        ).encode("utf-8")
+        assert len(result_bytes) == decision["sizes"][f"{mode}_bytes"]
+    no_artifacts = _extract(path, representation="auto", fields=["resolution", "total_artifact_count"])
+    assert no_artifacts["representation"] == "named"
+    assert "artifacts" not in no_artifacts
+    assert no_artifacts["total_artifact_count"] == 4
+
+
+def test_restored_auto_retry_renegotiates_and_scope_mismatch_fails_safe(tmp_path, monkeypatch):
+    _, path, _, _ = _bound_selection(tmp_path, large=True)
+    capped = _extract(path, representation="auto", max_items=None, evidence_limit=0)
+    assert capped["representation"] == "named"
+    assert capped["expand"]["retry_with_full_evidence"]["representation"] == "auto"
+    retry = json.loads(extract_indexed_report_context(repo_path=str(path.parent), **capped["expand"]["retry_with_full_evidence"]))
+    assert retry["status"] == "representation_decision_required"
+    for mode in ("named", "indexed"):
+        explicit = _extract(path, representation=mode, max_items=None, evidence_limit=1)
+        assert explicit["expand"]["retry_with_full_evidence"]["representation"] == mode
+        expanded = json.loads(extract_indexed_report_context(repo_path=str(path.parent), **explicit["expand"]["retry_with_full_evidence"]))
+        assert expanded["representation"] == mode
+        assert "expand" not in expanded
+    from contextor.core import report_query
+    original = report_query.rewrite_selected_indices
+    calls = 0
+
+    def mismatch(blocks, catalog, resolve_names=True):
+        nonlocal calls
+        rewritten, diagnostics = original(blocks, catalog, resolve_names=resolve_names)
+        if not resolve_names:
+            calls += 1
+            if calls == 2:
+                rewritten = dict(list(rewritten.items())[:1])
+        return rewritten, diagnostics
+
+    monkeypatch.setattr(report_query, "rewrite_selected_indices", mismatch)
+    fallback = _extract(path, representation="auto", max_items=None, evidence_limit=None)
+    assert fallback["representation"] == "named"
+    assert fallback["requested_representation"] == "auto"
+    assert fallback["artifact_count"] == 4
+
+
 def test_historical_named_indexed_parity_without_live_registry(tmp_path, monkeypatch):
     report, path, registry, _, artifact_id = bound_report(tmp_path / "repo")
     with registry.transaction():
diff --git a/tests/test_gui_parser_indexed.py b/tests/test_gui_parser_indexed.py
index ee60f69..f312168 100644
--- a/tests/test_gui_parser_indexed.py
+++ b/tests/test_gui_parser_indexed.py
@@ -5,6 +5,7 @@ import pytest
 from contextor.core.report_identity import ReportIdentityError
 from contextor.ui import gui_parser
 from tests.test_report_identity import bound_report
+from tests.mcp.tools.test_extract_indexed_report_context import _bound_selection
 
 
 def test_gui_consumers_use_the_historical_report_and_preserve_source_identity(tmp_path):
@@ -25,6 +26,8 @@ def test_gui_consumers_use_the_historical_report_and_preserve_source_identity(tm
         assert result["source_report_digest"] == report["report_digest"]
         assert "pkg::run" in result["artifacts"]
         assert result["artifacts"]["pkg::run"]["artifact_id"] == artifact_id
+    assert rewritten["_format_note"] == "Named projection of a verified schema-v4 compact artifact report using its historical index."
+    assert filtered["_format_note"] == "Filtered named projection of a verified schema-v4 compact artifact report using its historical index."
 
 
 @pytest.mark.parametrize("consumer", ["rewrite", "filter"])
@@ -37,3 +40,19 @@ def test_gui_consumers_reject_raw_duplicate_keys(tmp_path, consumer):
             gui_parser.rewrite_index_to_text(str(path), str(tmp_path / "repo"))
         else:
             gui_parser.parse_and_filter_json(str(path), "pkg.py", str(tmp_path / "repo"))
+
+
+def test_gui_public_selection_matches_core_and_preserves_complete_blocks(tmp_path):
+    report, path, _, _ = _bound_selection(tmp_path)
+    saved_path = gui_parser.parse_and_filter_json(
+        str(path), "pkg.py", str(path.parent), output_dir=str(tmp_path / "output"), public_api_only=True,
+    )
+    saved = json.loads(open(saved_path, encoding="utf-8").read())
+    assert set(saved["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::__enter__"}
+    assert saved["artifacts"]["pkg::alpha"]["consumer_modules"] == []
+    assert saved["artifacts"]["pkg::zeta"]["nested"]["text"] == "complete }, block"
+    assert saved["query_resolution"]["status"] == "matched"
+    rewritten_path = gui_parser.rewrite_index_to_text(str(path), str(path.parent), output_dir=str(tmp_path / "output"))
+    rewritten = json.loads(open(rewritten_path, encoding="utf-8").read())
+    assert set(rewritten["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::_helper", "pkg::__enter__"}
+    assert rewritten["report_identity"] == report["report_identity"]
diff --git a/tests/test_pipeline.py b/tests/test_pipeline.py
index 8acc8ed..9f22ed3 100644
--- a/tests/test_pipeline.py
+++ b/tests/test_pipeline.py
@@ -140,14 +140,9 @@ def test_first_global_run_writes_canonical_and_timestamped_snapshot(
     assert len(snapshots) == 1
     assert (snapshots[0] / f"{repo_name}_summary.json").is_file()
     assert (snapshots[0] / f"{repo_name}_summary.md").is_file()
-    current_compact = json.loads((output / f"{repo_name}_artifacts_compact.json").read_text(encoding="utf-8"))
-    snapshot_compact = json.loads((snapshots[0] / f"{repo_name}_artifacts_compact.json").read_text(encoding="utf-8"))
-    assert current_compact == snapshot_compact
-    assert current_compact["_format_version"] == "4"
-    assert current_compact["report_identity"]["report_id"]
-    assert current_compact["report_digest"]
-    current_compact = json.loads((output / f"{repo_name}_artifacts_compact.json").read_text(encoding="utf-8"))
-    snapshot_compact = json.loads((snapshots[0] / f"{repo_name}_artifacts_compact.json").read_text(encoding="utf-8"))
+    from contextor.core.report_identity import read_bound_report
+    current_compact, _ = read_bound_report(output / f"{repo_name}_artifacts_compact.json", sample_repo)
+    snapshot_compact, _ = read_bound_report(snapshots[0] / f"{repo_name}_artifacts_compact.json", sample_repo)
     assert current_compact == snapshot_compact
     assert current_compact["_format_version"] == "4"
     assert current_compact["report_identity"]["report_id"]
diff --git a/tests/test_report_identity.py b/tests/test_report_identity.py
index 927bcef..b9a61f9 100644
--- a/tests/test_report_identity.py
+++ b/tests/test_report_identity.py
@@ -21,15 +21,15 @@ from contextor.core.reporting_engine.formatting import save_json
 from contextor.core.reporting_layer.artifact_usage_report_compact import save_compact_artifact_report
 
 
-def bound_report(root: Path, symbol: str = "run"):
+def bound_report(root: Path, symbol: str = "run", module_name: str = "pkg"):
     root.mkdir(parents=True, exist_ok=True)
     source = root / "pkg.py"
     source.write_text("def run(): pass\n", encoding="utf-8")
     registry = PersistentIdentityRegistry(str(root))
     with registry.transaction():
-        registry.sync_with_workspace({"pkg"}, {f"pkg::{symbol}"})
-        module_id = registry.get_module_id("pkg")
-        artifact_id = registry.get_artifact_id(f"pkg::{symbol}")
+        registry.sync_with_workspace({module_name}, {f"{module_name}::{symbol}"})
+        module_id = registry.get_module_id(module_name)
+        artifact_id = registry.get_artifact_id(f"{module_name}::{symbol}")
         raw = {
             "_format_version": "3",
             "runtime": {},
@@ -52,7 +52,7 @@ def bound_report(root: Path, symbol: str = "run"):
             "core_extraction_candidates": [],
         }
         report = bind_compact_artifact_report(
-            raw, registry, {"pkg": SimpleNamespace(path="pkg.py")}
+            raw, registry, {module_name: SimpleNamespace(path="pkg.py")}
         )
     path = root / "report.json"
     path.write_bytes(_canonical_bytes(report))
@@ -61,12 +61,21 @@ def bound_report(root: Path, symbol: str = "run"):
 
 def test_cross_repository_and_historical_registry_mutation(tmp_path):
     a, path_a, registry_a, module_id, artifact_id = bound_report(tmp_path / "a" / "same")
-    _, _, _, _, _ = bound_report(tmp_path / "b" / "same", "other")
+    _, _, registry_b, module_id_b, artifact_id_b = bound_report(tmp_path / "b" / "same", "other", "other_module")
+    assert (module_id, artifact_id) == (module_id_b, artifact_id_b)
+    assert registry_a._state["module_registry"]["id_to_path"][module_id] != registry_b._state["module_registry"]["id_to_path"][module_id_b]
+    assert registry_a._state["artifact_registry"]["id_to_path"][artifact_id] != registry_b._state["artifact_registry"]["id_to_path"][artifact_id_b]
     with pytest.raises(ReportIdentityError, match="report_repository_mismatch"):
         read_bound_report(path_a, tmp_path / "b" / "same")
     with registry_a.transaction():
         registry_a.sync_with_workspace(set(), set())
-        registry_a.run_garbage_collector()
+        assert module_id in registry_a._state["module_recovery"]
+        assert artifact_id in registry_a._state["artifact_recovery"]
+        registry_a.run_garbage_collector(max_module_recovery_bytes=0, max_artifact_recovery_bytes=0)
+    assert module_id not in registry_a._state["module_recovery"]
+    assert artifact_id not in registry_a._state["artifact_recovery"]
+    assert module_id not in registry_a._state["module_registry"]["id_to_path"]
+    assert artifact_id not in registry_a._state["artifact_registry"]["id_to_path"]
     loaded, catalog = read_bound_report(path_a, tmp_path / "a" / "same")
     assert loaded == a
     assert catalog.modules[module_id] == "pkg"
@@ -118,14 +127,17 @@ def test_body_and_binding_mutation(tmp_path):
 def test_same_repo_binding_substitution_and_index_digest_mutation(tmp_path):
     first, path, registry, _, _ = bound_report(tmp_path / "repo")
     with registry.transaction():
+        registry.sync_with_workspace({"pkg", "other"}, {"pkg::run"})
         different_body = copy.deepcopy(first)
         different_body["_format_version"] = "3"
         next(iter(different_body["artifacts"].values()))["consumer_count"] = 2
-        second = bind_compact_artifact_report(
-            different_body,
-            registry,
-            {"pkg": SimpleNamespace(path="pkg.py")},
-        )
+        second = bind_compact_artifact_report(different_body, registry, {"pkg": SimpleNamespace(path="pkg.py")})
+    assert first["report_identity"]["index_digest"] != second["report_identity"]["index_digest"]
+    bad = copy.deepcopy(first)
+    bad["report_identity"]["index_digest"] = second["report_identity"]["index_digest"]
+    path.write_bytes(_canonical_bytes(bad))
+    with pytest.raises(ReportIdentityError, match="report_digest_mismatch"):
+        read_bound_report(path, tmp_path / "repo")
     for copied_digest in (False, True):
         bad = copy.deepcopy(first)
         bad["report_identity"] = second["report_identity"]
@@ -168,6 +180,23 @@ def test_existing_wrong_definer_is_rejected_with_valid_digest(tmp_path):
             bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})
 
 
+def test_reader_rejects_existing_wrong_definer_with_independent_digest(tmp_path):
+    report, path, registry, _, artifact_id = bound_report(tmp_path / "repo")
+    with registry.transaction():
+        registry.sync_with_workspace({"pkg", "other"}, {"pkg::run"})
+        other_id = registry.get_module_id("other")
+        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
+        raw["_format_version"] = "3"
+        report = bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})
+    report["artifacts"][artifact_id]["definer_module"] = other_id
+    unsigned = {k: v for k, v in report.items() if k != "report_digest"}
+    serialized = json.dumps(unsigned, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
+    report["report_digest"] = hashlib.sha256(serialized).hexdigest()
+    path.write_bytes(_canonical_bytes(report))
+    with pytest.raises(ReportIdentityError, match="artifact_definer_identity_mismatch"):
+        read_bound_report(path, tmp_path / "repo")
+
+
 @pytest.mark.parametrize("raw", [
     b'{"x":1,"x":2}',
     b'{"report_identity":{"x":1,"x":2}}',
diff --git a/tests/test_repository_identity_initialization.py b/tests/test_repository_identity_initialization.py
index 74f78e0..35ddb06 100644
--- a/tests/test_repository_identity_initialization.py
+++ b/tests/test_repository_identity_initialization.py
@@ -80,10 +80,11 @@ def test_successful_layer_analysis_keeps_root_identity_and_populates_dictionarie
     )
     assert "core.alpha" in modules["path_to_id"]
     output = isolated_dirs / "output"
-    current = json.loads((output / f"{sample_repo.name}_core_artifacts_compact.json").read_text(encoding="utf-8"))
+    from contextor.core.report_identity import read_bound_report
+    current, _ = read_bound_report(output / f"{sample_repo.name}_core_artifacts_compact.json", sample_repo)
     snapshots = list(output.glob(f"{sample_repo.name}_*/{sample_repo.name}_core_artifacts_compact.json"))
     assert len(snapshots) == 1
-    snapshot = json.loads(snapshots[0].read_text(encoding="utf-8"))
+    snapshot, _ = read_bound_report(snapshots[0], sample_repo)
     assert current == snapshot
     assert current["_format_version"] == "4"
     assert current["report_identity"]["report_id"]
```
