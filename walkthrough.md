# A11-I2-I1 — DIRECT CALL TEST MIGRATION

## MIGRATION_IMPLEMENTATION

Zmieniono wyłącznie wywołania w dwunastu wskazanych modułach testowych. Synchroniczne `.fn()` wywoływane z funkcji synchronicznych są uruchamiane przez `asyncio.run`; pięć wywołań `get_analysis_status.fn` w asynchronicznych `scenario()` używa `await`. Trzy uprzednio poprawne wywołania narzędzi async przez `await` lub `asyncio.run` pozostały bez zmian. Dodano `import asyncio` tylko tam, gdzie go brakowało.

Wywołania synchronicznych helperów `_read_architecture`, `_local_update` i `_run_real_mcp_project_job` zachowują synchroniczny kontrakt i wykonują opakowane `.fn()` przez `asyncio.run`. Bezpośrednie wywołania wrapperów `_instrument_mcp_tool` w `test_live_activity_status.py` i `test_mcp_diagnostics.py` również są uruchamiane przez `asyncio.run`.

Kod produkcyjny nie został zmieniony.

## MIGRATED_CALL_SITES

| Plik | `mcp_server.*.fn()` | Bezpośrednie wywołania wrappera instrumentera |
| --- | ---: | ---: |
| `tests/mcp/tools/test_get_project_architecture_full_reports.py` | 11 | 0 |
| `tests/test_canonical_state_contract.py` | 3 | 0 |
| `tests/test_desktop_mcp_canonical_parity.py` | 2 | 0 |
| `tests/test_desktop_mcp_live_incremental_parity.py` | 1 | 0 |
| `tests/test_incremental_local_metrics.py` | 3 | 0 |
| `tests/test_live_e2e_corrections.py` | 21 | 0 |
| `tests/test_live_state_ipc.py` | 3 | 0 |
| `tests/test_mcp_documentation.py` | 5 | 0 |
| `tests/test_mcp_incremental_hydration.py` | 3 | 0 |
| `tests/test_mcp_regressions.py` | 192 | 0 |
| `tests/test_live_activity_status.py` | 0 | 6 |
| `tests/test_mcp_diagnostics.py` | 0 | 7 |
| **Razem** | **244** | **13** |

W `test_mcp_regressions.py` pięć nieawaitowanych wywołań `get_analysis_status.fn` w coroutine `scenario()` zostało zmienionych na `await`; wywołania `.fn` w synchronicznych helperach i testach używają `asyncio.run`. W `test_live_activity_status.py::test_explicit_inactive_repo_never_falls_through_to_other_active_repo` wywołanie ma wymaganą postać `assert asyncio.run(wrapped(repo_path=str(repo_b))) == "ok"` w układzie wielowierszowym.

## REMAINING_UNAWAITED_CALLS

Read-only kontrola AST wszystkich dwunastu zmienionych modułów: **0** nieawaitowanych i nieopakowanych wywołań `mcp_server.*.fn()`. Kontrola wywołań wrapperów zwróconych przez `_instrument_mcp_tool` w dwóch właściwych modułach: **0** nieopakowanych wywołań (6 w `test_live_activity_status.py`, 7 w `test_mcp_diagnostics.py`).

Po migracji kontrola AST sklasyfikowała 244 wywołania `mcp_server.*.fn()` jako 234 objęte `asyncio.run` oraz 10 objętych `await`; wśród tych 10 jest pięć wcześniej poprawnie awaitowanych `analyze_project.fn` i pięć zmigrowanych `get_analysis_status.fn`.

## FALSE_POSITIVE_CORRECTION

`test_rootless_positional_string_is_not_repository_path` w `test_live_activity_status.py` tworzy wrapper, lecz go nie wywołuje; nie zmieniono tego testu. Wywołania `wrapped`, `large`, `with_allow` i `without_allow` w `test_mcp_diagnostics.py` zostały objęte zmianą tylko tam, gdzie w danym teście zmienna jest wynikiem `_instrument_mcp_tool`. W teście nieaktywnego repozytorium pozostawiono asercję braku zdarzeń `MCP_CALL` dla `repo_a`.

## PRESERVED_ASSERTIONS

Zachowano istniejące argumenty, payloady, fixture, monkeypatch, asercje domenowe, kolejność względem odczytu telemetry i publikacji LIVE, testy introspekcji `.fn`, `FunctionTool.run` oraz test rzeczywistego dispatchu A11-I1. Jedyną dodatkową asercją jest wymagane sprawdzenie wyniku `"ok"` w teście jawnie wskazanym w korekcie. Nie dodano skip ani xfail.

## TARGETED_TEST_RESULTS

Interpreter: projektowy `.venv\Scripts\python.exe`, CPython 3.15.2. Uruchomiona dokładnie wskazana grupa dwunastu modułów oraz `tests/mcp/test_mcp_dispatch_concurrency.py` i `tests/test_mcp_transport_output.py`.

Wynik: **608 passed, 2 warnings in 255.74s**. Ostrzeżenia to deprecations Authlib: `authlib.jose` oraz warstwy `httpx` w zależnościach.

## REGRESSION_FAILURES

Brak.

## FILES_CHANGED

- `tests/mcp/tools/test_get_project_architecture_full_reports.py`
- `tests/test_canonical_state_contract.py`
- `tests/test_desktop_mcp_canonical_parity.py`
- `tests/test_desktop_mcp_live_incremental_parity.py`
- `tests/test_incremental_local_metrics.py`
- `tests/test_live_e2e_corrections.py`
- `tests/test_live_state_ipc.py`
- `tests/test_mcp_documentation.py`
- `tests/test_mcp_incremental_hydration.py`
- `tests/test_mcp_regressions.py`
- `tests/test_live_activity_status.py`
- `tests/test_mcp_diagnostics.py`

`walkthrough.md` jest raportem wymaganym przez instrukcje repozytorium i nie jest liczony jako plik źródłowy zmiany.

## FULL_DIFFS

Poniżej pełne diffs bieżącej migracji dwunastu plików względem stanu bazowego:

```diff
diff --git a/tests/mcp/tools/test_get_project_architecture_full_reports.py b/tests/mcp/tools/test_get_project_architecture_full_reports.py
index a9a747d..38472e2 100644
--- a/tests/mcp/tools/test_get_project_architecture_full_reports.py
+++ b/tests/mcp/tools/test_get_project_architecture_full_reports.py
@@ -1,3 +1,4 @@
+import asyncio
 import importlib
 import json
 from copy import deepcopy
@@ -158,7 +159,7 @@ def _historical_report():
 
 
 def _read_architecture(tmp_path, **kwargs):
-    return json.loads(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path), **kwargs))
+    return json.loads(asyncio.run(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path), **kwargs)))
 
 
 def test_get_project_architecture_returns_lossless_global_report_bundle_under_50k(
@@ -169,9 +170,9 @@ def test_get_project_architecture_returns_lossless_global_report_bundle_under_50
     _install_runtime(tmp_path, monkeypatch, reports)
 
     result = json.loads(
-        mcp_server.get_project_architecture.fn(
+        asyncio.run(mcp_server.get_project_architecture.fn(
             repo_path=str(tmp_path),
-        )
+        ))
     )
 
     assert result["status"] == "ok"
@@ -199,7 +200,7 @@ def test_get_project_architecture_normalizes_malformed_public_family(tmp_path, m
     engine.state.cycles_state = "pretend_fresh"
     monkeypatch.setattr(architecture_tool.query_helpers, "build_state_freshness", build_state_freshness)
 
-    result = json.loads(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path)))
+    result = json.loads(asyncio.run(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path))))
 
     assert result["status"] == "ok"
     freshness = result["live_state"]["state_freshness"]
@@ -219,7 +220,7 @@ def test_project_architecture_overlay_distinguishes_untrusted_from_lkg(tmp_path,
         build_state_freshness,
     )
 
-    result = json.loads(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path)))
+    result = json.loads(asyncio.run(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path))))
 
     live = result["live_state"]
     assert live["parse_stale_modules"]["pkg.mod"]["state"] == "unavailable"
@@ -236,13 +237,13 @@ def test_project_architecture_overlay_keeps_stale_and_resync_contract(tmp_path,
     engine = architecture_tool.mcp_runtime.get_or_init_engine(tmp_path)
     engine.state.module_parse_freshness = {"pkg.mod": {"state": "stale"}}
 
-    stale = json.loads(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path)))
+    stale = json.loads(asyncio.run(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path))))
     assert stale["live_state"]["state_freshness"]["canonical_state"] == "stale"
     assert stale["live_state"]["parse_stale_modules"]["pkg.mod"]["provenance"] == "last_known_good"
 
     engine.state.module_parse_freshness = {"pkg.mod": {"state": "unknown"}}
     engine.state.resync_required = True
-    resync = json.loads(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path)))
+    resync = json.loads(asyncio.run(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path))))
     assert resync["live_state"]["state_freshness"]["canonical_state"] == "stale"
     assert resync["live_state"]["parse_stale_modules"]["pkg.mod"]["state"] == "unavailable"
 
@@ -259,9 +260,9 @@ def test_get_project_architecture_preflights_over_50k_and_reports_section_sizes(
     _install_runtime(tmp_path, monkeypatch, reports)
 
     result = json.loads(
-        mcp_server.get_project_architecture.fn(
+        asyncio.run(mcp_server.get_project_architecture.fn(
             repo_path=str(tmp_path),
-        )
+        ))
     )
 
     assert result["status"] == "confirmation_required"
@@ -290,10 +291,10 @@ def test_get_project_architecture_fields_narrow_before_large_retrieval(
     _install_runtime(tmp_path, monkeypatch, reports)
 
     result = json.loads(
-        mcp_server.get_project_architecture.fn(
+        asyncio.run(mcp_server.get_project_architecture.fn(
             repo_path=str(tmp_path),
             fields=["summary", "report_diff"],
-        )
+        ))
     )
 
     assert result["status"] == "ok"
@@ -322,11 +323,11 @@ def test_get_project_architecture_allow_large_output_returns_exact_selected_repo
     _install_runtime(tmp_path, monkeypatch, reports)
 
     result = json.loads(
-        mcp_server.get_project_architecture.fn(
+        asyncio.run(mcp_server.get_project_architecture.fn(
             repo_path=str(tmp_path),
             fields=["graph_analytics"],
             allow_large_output=True,
-        )
+        ))
     )
 
     assert result["status"] == "ok"
@@ -344,10 +345,10 @@ def test_get_project_architecture_missing_reports_are_explicit_and_unknown_field
     _install_runtime(tmp_path, monkeypatch, reports)
 
     result = json.loads(
-        mcp_server.get_project_architecture.fn(
+        asyncio.run(mcp_server.get_project_architecture.fn(
             repo_path=str(tmp_path),
             fields=["summary", "structure"],
-        )
+        ))
     )
 
     assert result["status"] == "partial"
@@ -356,10 +357,10 @@ def test_get_project_architecture_missing_reports_are_explicit_and_unknown_field
     assert result["reports"]["structure"]["state"] == "unavailable"
 
     invalid = json.loads(
-        mcp_server.get_project_architecture.fn(
+        asyncio.run(mcp_server.get_project_architecture.fn(
             repo_path=str(tmp_path),
             fields=["does_not_exist"],
-        )
+        ))
     )
     assert invalid["status"] == "error"
     assert invalid["error"] == "unsupported_fields"
diff --git a/tests/test_canonical_state_contract.py b/tests/test_canonical_state_contract.py
index d8ae405..b2a2159 100644
--- a/tests/test_canonical_state_contract.py
+++ b/tests/test_canonical_state_contract.py
@@ -1,5 +1,6 @@
 """Focused tests for the versioned canonical-state projection contract."""
 
+import asyncio
 import json
 from types import SimpleNamespace
 
@@ -256,16 +257,16 @@ def test_mcp_describe_and_query_tools_share_the_contract(tmp_path, monkeypatch):
         lambda _root: engine,
     )
 
-    described = json.loads(mcp_server.describe_canonical_state.fn())
+    described = json.loads(asyncio.run(mcp_server.describe_canonical_state.fn()))
     queried = json.loads(
-        mcp_server.query_canonical_projection.fn(
+        asyncio.run(mcp_server.query_canonical_projection.fn(
             str(tmp_path),
             _request(
                 "modules",
                 filters=[{"field": "import_count", "operator": "gt", "value": 0}],
                 select=["module_name", "import_count"],
             ),
-        )
+        ))
     )
 
     assert described["schema_version"] == queried["schema_version"] == "1.0"
@@ -289,9 +290,9 @@ def test_mcp_projection_returns_structured_unavailable_state(tmp_path, monkeypat
     )
 
     result = json.loads(
-        mcp_server.query_canonical_projection.fn(
+        asyncio.run(mcp_server.query_canonical_projection.fn(
             str(tmp_path), _request("modules")
-        )
+        ))
     )
 
     assert result["status"] == "error"
diff --git a/tests/test_desktop_mcp_canonical_parity.py b/tests/test_desktop_mcp_canonical_parity.py
index b00e88f..c560a9e 100644
--- a/tests/test_desktop_mcp_canonical_parity.py
+++ b/tests/test_desktop_mcp_canonical_parity.py
@@ -755,7 +755,7 @@ def _run_real_mcp_project_job(root: Path) -> dict:
     worker = None
     final_job = None
     while time.monotonic() < deadline:
-        current = json.loads(mcp_server.get_analysis_status.fn(str(root), job_id))
+        current = json.loads(asyncio.run(mcp_server.get_analysis_status.fn(str(root), job_id)))
         assert current.get("job_id") == job_id
         assert current.get("operation") == "project"
         with analysis_jobs._analysis_job_lock:
diff --git a/tests/test_desktop_mcp_live_incremental_parity.py b/tests/test_desktop_mcp_live_incremental_parity.py
index 5cc1099..6adeda6 100644
--- a/tests/test_desktop_mcp_live_incremental_parity.py
+++ b/tests/test_desktop_mcp_live_incremental_parity.py
@@ -2,6 +2,7 @@
 
 from __future__ import annotations
 
+import asyncio
 import copy
 import hashlib
 import json
@@ -353,11 +354,11 @@ def test_real_desktop_watcher_and_public_mcp_incremental_match_fresh_full(
                 import contextor.core.live_state as live_state
                 scoped.setattr(live_state, "connect", lambda target: client if Path(target).resolve() == root else None)
                 public = json.loads(
-                    mcp_server.update_file.fn(
+                    asyncio.run(mcp_server.update_file.fn(
                         repo_path=str(root),
                         file_path=str(init),
                         compact=False,
-                    )
+                    ))
                 )
             assert public["status"] == "UPDATED", public
             assert public["live_state_persisted"] is True
diff --git a/tests/test_incremental_local_metrics.py b/tests/test_incremental_local_metrics.py
index d90ea96..531819c 100644
--- a/tests/test_incremental_local_metrics.py
+++ b/tests/test_incremental_local_metrics.py
@@ -1,3 +1,4 @@
+import asyncio
 import json
 import pytest
 from pathlib import Path
@@ -438,7 +439,7 @@ def test_stage2c_add_module_with_hard_import_macro_metrics(tmp_path, monkeypatch
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine)
 
     resp_consumer = json.loads(
-        mcp_server.get_module_context.fn(repo_path=str(tmp_path), module_name="consumer")
+        asyncio.run(mcp_server.get_module_context.fn(repo_path=str(tmp_path), module_name="consumer"))
     )
     assert resp_consumer["metrics"]["fan_in"] == 0
     assert resp_consumer["metrics"]["fan_out"] == 1
@@ -607,14 +608,14 @@ def test_stage2c_get_module_context_behavior_preserved(tmp_path, monkeypatch):
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine)
 
     resp_provider = json.loads(
-        mcp_server.get_module_context.fn(repo_path=str(tmp_path), module_name="provider")
+        asyncio.run(mcp_server.get_module_context.fn(repo_path=str(tmp_path), module_name="provider"))
     )
     assert resp_provider["metrics"]["fan_in"] == 0
     assert resp_provider["metrics"]["fan_out"] == 1
     assert resp_provider["degree_metrics_source"] == "live_canonical_graph"
 
     resp_target = json.loads(
-        mcp_server.get_module_context.fn(repo_path=str(tmp_path), module_name="target")
+        asyncio.run(mcp_server.get_module_context.fn(repo_path=str(tmp_path), module_name="target"))
     )
     assert resp_target["metrics"]["fan_in"] == 1
     assert resp_target["metrics"]["fan_out"] == 0
diff --git a/tests/test_live_activity_status.py b/tests/test_live_activity_status.py
index 2f5f948..cf6d084 100644
--- a/tests/test_live_activity_status.py
+++ b/tests/test_live_activity_status.py
@@ -21,6 +21,7 @@ Covers all concrete correctness and evidence requirements:
 18. Desktop vs MCP full analysis publication equivalence
 """
 
+import asyncio
 import inspect
 import queue
 import threading
@@ -449,7 +450,9 @@ def test_explicit_inactive_repo_never_falls_through_to_other_active_repo(live_se
         return "ok"
 
     wrapped = _instrument_mcp_tool(dummy_tool, "dummy_tool")
-    wrapped(repo_path=str(repo_b))
+    assert asyncio.run(
+        wrapped(repo_path=str(repo_b))
+    ) == "ok"
 
     # Repo A must receive ZERO MCP_CALL events
     events_a = client_a.get_events(after_seq=0, category="MCP_CALL")["events"]
@@ -500,7 +503,7 @@ def test_rootless_tool_emits_once_to_each_active_repository(tmp_path, monkeypatc
             return "docs"
 
         wrapped = _instrument_mcp_tool(doc_tool, "get_mcp_documentation")
-        wrapped()
+        asyncio.run(wrapped())
 
         events_a = client_a.get_events(after_seq=0, category="MCP_CALL")["events"]
         events_b = client_b.get_events(after_seq=0, category="MCP_CALL")["events"]
@@ -856,7 +859,7 @@ def test_central_mcp_wrapper_read_only_success(live_server_instance, monkeypatch
 
     wrapped = _instrument_mcp_tool(mock_search_artifacts, "search_artifacts")
 
-    res = wrapped(repo_path=".", query="test")
+    res = asyncio.run(wrapped(repo_path=".", query="test"))
     assert res == {"results": ["item_1", "item_2"]}
 
     events = client.get_events(after_seq=0, category="MCP_CALL")["events"]
@@ -880,7 +883,7 @@ def test_central_mcp_wrapper_failure_reraises_and_logs(live_server_instance, mon
     wrapped = _instrument_mcp_tool(failing_tool, "get_module_context")
 
     with pytest.raises(ValueError, match="Simulated tool crash"):
-        wrapped(repo_path=".")
+        asyncio.run(wrapped(repo_path="."))
 
     events = client.get_events(after_seq=0, category="MCP_CALL")["events"]
     assert len(events) == 1
@@ -900,7 +903,7 @@ def test_mcp_analyze_project_wrapper_and_canonical_publish_equivalence(live_serv
         return {"status": "job_started"}
 
     wrapped = _instrument_mcp_tool(dummy_analyze, "analyze_project")
-    wrapped(repo_path=".")
+    asyncio.run(wrapped(repo_path="."))
 
     state = SimpleNamespace(modules={"pkg": object()}, revision=2)
     client.publish(state, origin="mcp_analysis")
@@ -937,7 +940,7 @@ def test_all_29_registered_mcp_tools_telemetry_against_fastmcp_registry(monkeypa
             return {"status": "ok"}
 
         wrapped = _instrument_mcp_tool(dummy_fn, tool_name)
-        res = wrapped(repo_path=".")
+        res = asyncio.run(wrapped(repo_path="."))
         assert res == {"status": "ok"}
         assert len(calls_emitted) == 1
         assert calls_emitted[0] == (tool_name, True, None)
diff --git a/tests/test_live_e2e_corrections.py b/tests/test_live_e2e_corrections.py
index 51e7b70..dfbe88b 100644
--- a/tests/test_live_e2e_corrections.py
+++ b/tests/test_live_e2e_corrections.py
@@ -1,3 +1,4 @@
+import asyncio
 import json
 from dataclasses import replace
 from types import SimpleNamespace
@@ -439,22 +440,22 @@ def test_affected_mcp_queries_fail_closed_on_parse_stale_state(
     )
 
     calls = [
-        ("module", lambda: mcp_server.get_module_context.fn(str(tmp_path), "provider")),
-        ("file", lambda: mcp_server.get_file_edit_context.fn(
+        ("module", lambda: asyncio.run(mcp_server.get_module_context.fn(str(tmp_path), "provider"))),
+        ("file", lambda: asyncio.run(mcp_server.get_file_edit_context.fn(
             str(tmp_path), "provider.py"
-        )),
-        ("minimal", lambda: mcp_server.get_file_edit_context.fn(
+        ))),
+        ("minimal", lambda: asyncio.run(mcp_server.get_file_edit_context.fn(
             str(tmp_path), target="provider", mode="minimal"
-        )),
-        ("artifacts", lambda: mcp_server.get_artifacts_for_module.fn(
+        ))),
+        ("artifacts", lambda: asyncio.run(mcp_server.get_artifacts_for_module.fn(
             str(tmp_path), "provider"
-        )),
-        ("lookup", lambda: mcp_server.lookup_artifact_by_symbol.fn(
+        ))),
+        ("lookup", lambda: asyncio.run(mcp_server.lookup_artifact_by_symbol.fn(
             str(tmp_path), "helper"
-        )),
-        ("blast", lambda: mcp_server.get_artifact_blast_radius.fn(
+        ))),
+        ("blast", lambda: asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             str(tmp_path), "provider::helper"
-        )),
+        ))),
     ]
 
     for name, call in calls:
@@ -483,9 +484,9 @@ def test_canonical_projections_reject_stale_module_facts(tmp_path, monkeypatch):
 
     for root in ("modules", "artifacts", "dependencies"):
         result = json.loads(
-            mcp_server.query_canonical_projection.fn(
+            asyncio.run(mcp_server.query_canonical_projection.fn(
                 str(tmp_path), {**base, "root": root}
-            )
+            ))
         )
         assert result["status"] == "stale"
         assert result["available"] is False
@@ -518,14 +519,14 @@ def test_minimal_valid_syntax_error_query_repair_query_flow(
     )
 
     valid = json.loads(
-        mcp_server.get_module_context.fn(str(tmp_path), "provider")
+        asyncio.run(mcp_server.get_module_context.fn(str(tmp_path), "provider"))
     )
     assert valid["dependency_data_source"] == "live_canonical_graph"
 
     source.write_text("def helper(\n")
     assert engine.update_file(str(source)).status == "SYNTAX_ERROR"
     stale = json.loads(
-        mcp_server.get_module_context.fn(str(tmp_path), "provider")
+        asyncio.run(mcp_server.get_module_context.fn(str(tmp_path), "provider"))
     )
     assert stale["status"] == "stale"
     assert stale["provenance"] == "last_known_good"
@@ -533,7 +534,7 @@ def test_minimal_valid_syntax_error_query_repair_query_flow(
     source.write_text("def helper(value: int) -> int:\n    return value + 1\n")
     assert engine.update_file(str(source)).status == "RECOVERED"
     recovered = json.loads(
-        mcp_server.get_module_context.fn(str(tmp_path), "provider")
+        asyncio.run(mcp_server.get_module_context.fn(str(tmp_path), "provider"))
     )
     assert recovered["dependency_data_source"] == "live_canonical_graph"
     assert "status" not in recovered
@@ -564,7 +565,7 @@ def test_live_events_retries_same_owner_and_preserves_journal(
     monkeypatch.setattr(live_runtime, "_read_endpoint", lambda _root, **_kwargs: endpoint)
     monkeypatch.setattr(live_runtime.time, "sleep", lambda _delay: None)
 
-    result = json.loads(mcp_server.get_live_events.fn(str(tmp_path)))
+    result = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(tmp_path))))
 
     assert result["status"] == "ok"
     assert result["revision"] == 42
@@ -580,11 +581,11 @@ def test_live_events_distinguishes_transient_owner_from_absence(
     monkeypatch.setattr(live_runtime, "_read_endpoint", lambda _root, **_kwargs: endpoint)
     monkeypatch.setattr(live_runtime, "_is_pid_alive", lambda _pid: True)
 
-    transient = json.loads(mcp_server.get_live_events.fn(str(tmp_path)))
+    transient = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(tmp_path))))
     assert transient["status"] == "transient_connection_failure"
 
     monkeypatch.setattr(live_runtime, "_read_endpoint", lambda _root, **_kwargs: None)
-    absent = json.loads(mcp_server.get_live_events.fn(str(tmp_path)))
+    absent = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(tmp_path))))
     assert absent["status"] == "no_live_service"
 
 
@@ -953,19 +954,19 @@ def test_global_search_and_static_context_do_not_leak_parse_stale_truth(
     )
 
     architecture = json.loads(
-        mcp_server.get_project_architecture.fn(str(tmp_path))
+        asyncio.run(mcp_server.get_project_architecture.fn(str(tmp_path)))
     )
     search = json.loads(
-        mcp_server.search_artifacts.fn(str(tmp_path), "helper")
+        asyncio.run(mcp_server.search_artifacts.fn(str(tmp_path), "helper"))
     )
     implementation = json.loads(
-        mcp_server.get_symbol_implementation.fn(
+        asyncio.run(mcp_server.get_symbol_implementation.fn(
             str(tmp_path),
             "helper",
             ["provider.py"],
             mode="fetch",
             include=["static_context"],
-        )
+        ))
     )
 
     assert architecture["status"] == "partial"
@@ -1109,7 +1110,7 @@ def test_matching_owner_retry_success_preserves_revision_and_journal(
     monkeypatch.setattr(live_runtime, "_read_endpoint", lambda _root, **_kwargs: endpoint)
     monkeypatch.setattr(live_runtime.time, "sleep", lambda _delay: None)
 
-    result = json.loads(mcp_server.get_live_events.fn(str(tmp_path)))
+    result = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(tmp_path))))
 
     assert result["status"] == "ok"
     assert result["revision"] == 77
@@ -1139,15 +1140,15 @@ def test_get_live_events_adapter_after_revision_validation(tmp_path, monkeypatch
 
     # 1. Non-integer and bool cursors return invalid_after_revision without exception
     for invalid in ["1", 1.5, True, False, [1], {"a": 1}]:
-        res = json.loads(mcp_server.get_live_events.fn(str(tmp_path), after_revision=invalid))
+        res = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(tmp_path), after_revision=invalid)))
         assert res == {"status": "error", "error": "invalid_after_revision"}
 
     # 2. Valid integer cursors (0, -1, -999) are passed through to client
-    res_zero = json.loads(mcp_server.get_live_events.fn(str(tmp_path), after_revision=0))
+    res_zero = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(tmp_path), after_revision=0)))
     assert res_zero["status"] == "ok"
 
-    res_neg = json.loads(mcp_server.get_live_events.fn(str(tmp_path), after_revision=-1))
+    res_neg = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(tmp_path), after_revision=-1)))
     assert res_neg["status"] == "ok"
 
-    res_neg999 = json.loads(mcp_server.get_live_events.fn(str(tmp_path), after_revision=-999))
+    res_neg999 = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(tmp_path), after_revision=-999)))
     assert res_neg999["status"] == "ok"
diff --git a/tests/test_live_state_ipc.py b/tests/test_live_state_ipc.py
index cbb73a8..3bb59e0 100644
--- a/tests/test_live_state_ipc.py
+++ b/tests/test_live_state_ipc.py
@@ -1,3 +1,4 @@
+import asyncio
 import json
 import os
 import subprocess
@@ -2065,7 +2066,7 @@ def test_endpoint_before_authority_replay_exposes_valid_pending_live_feed(tmp_pa
     assert endpoint_file(repo).exists()
     assert replay_entered.is_set()
 
-    pending = json.loads(mcp_server.get_live_events.fn(str(repo)))
+    pending = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(repo))))
     assert pending["status"] == "ok"
     assert pending.get("continuity") in {None, "not_requested", "continuous"}
 
@@ -2073,7 +2074,7 @@ def test_endpoint_before_authority_replay_exposes_valid_pending_live_feed(tmp_pa
     deadline = time.monotonic() + 5.0
     completed = None
     while time.monotonic() < deadline:
-        completed = json.loads(mcp_server.get_live_events.fn(str(repo)))
+        completed = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(repo))))
         authority_events = [event for event in completed.get("events", []) if event.get("category") == "AUTHORITY"]
         if authority_events:
             break
@@ -2088,7 +2089,7 @@ def test_endpoint_before_authority_replay_exposes_valid_pending_live_feed(tmp_pa
     assert client is not None
     deadline = time.monotonic() + 5.0
     while time.monotonic() < deadline and "RUNTIME_AUTHORITY_READY" not in _authority_event_types(runtime_logs_dir()):
-        completed = json.loads(mcp_server.get_live_events.fn(str(repo)))
+        completed = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(repo))))
         time.sleep(0.02)
     assert "RUNTIME_AUTHORITY_READY" in _authority_event_types(runtime_logs_dir())
     assert client.request("shutdown").get("status") == "ok"
diff --git a/tests/test_mcp_diagnostics.py b/tests/test_mcp_diagnostics.py
index b04d364..71125e9 100644
--- a/tests/test_mcp_diagnostics.py
+++ b/tests/test_mcp_diagnostics.py
@@ -1,3 +1,4 @@
+import asyncio
 import json
 from types import SimpleNamespace
 
@@ -492,7 +493,7 @@ def test_wrapper_injects_health_for_analytical_not_found(tmp_path, monkeypatch):
     state = SimpleNamespace(collisions_state="fresh", collisions=[], cycles_state="fresh", cycles=[])
     monkeypatch.setitem(mcp_runtime._live_engines, str(repo.resolve()), SimpleNamespace(state=state))
     wrapped = mcp_server._instrument_mcp_tool(lambda repo_path: json.dumps({"status": "not_found", "repo_path": repo_path}), "synthetic_query")
-    result = json.loads(wrapped(str(repo)))
+    result = json.loads(asyncio.run(wrapped(str(repo))))
     assert "diagnostics_summary" in result
 
 
@@ -503,17 +504,17 @@ def test_wrapper_applies_shared_guard_after_diagnostics_injection(tmp_path, monk
     monkeypatch.setitem(mcp_runtime._live_engines, str(repo.resolve()), SimpleNamespace(state=state))
     before = LARGE_OUTPUT_WARNING_BYTES - 40
     wrapped = mcp_server._instrument_mcp_tool(lambda repo_path: json.dumps({"status": "ok", "payload": "x" * before}), "synthetic_query")
-    raw = wrapped(str(repo))
+    raw = asyncio.run(wrapped(str(repo)))
     assert len(raw.encode("utf-8")) <= LARGE_OUTPUT_WARNING_BYTES
     result = json.loads(raw)
     assert "diagnostics_summary" in result
     assert result["status"] == "confirmation_required"
     large = mcp_server._instrument_mcp_tool(lambda repo_path, allow_large_output=False: json.dumps({"status": "ok", "payload": "x" * (LARGE_OUTPUT_WARNING_BYTES + 100)}), "synthetic_query")
-    bounded_raw = large(str(repo))
+    bounded_raw = asyncio.run(large(str(repo)))
     assert len(bounded_raw.encode("utf-8")) <= LARGE_OUTPUT_WARNING_BYTES
     bounded = json.loads(bounded_raw)
     assert "diagnostics_summary" in bounded
-    unbounded_raw = large(str(repo), allow_large_output=True)
+    unbounded_raw = asyncio.run(large(str(repo), allow_large_output=True))
     assert len(unbounded_raw.encode("utf-8")) > LARGE_OUTPUT_WARNING_BYTES
     unbounded = json.loads(unbounded_raw)
     assert "diagnostics_summary" in unbounded
@@ -647,8 +648,8 @@ def test_wrapper_retry_guidance_matches_tool_signature(tmp_path, monkeypatch):
     oversized = json.dumps({"status": "ok", "payload": "x" * (LARGE_OUTPUT_WARNING_BYTES + 100)})
     with_allow = mcp_server._instrument_mcp_tool(lambda repo_path, allow_large_output=False: oversized, "with_allow")
     without_allow = mcp_server._instrument_mcp_tool(lambda repo_path: oversized, "without_allow")
-    assert "allow_large_output" in with_allow(str(repo))
-    assert "allow_large_output" not in without_allow(str(repo))
+    assert "allow_large_output" in asyncio.run(with_allow(str(repo)))
+    assert "allow_large_output" not in asyncio.run(without_allow(str(repo)))
 
 
 def test_cheap_filters_run_before_severity_and_severity_filter_survives(tmp_path, monkeypatch):
@@ -705,9 +706,9 @@ def test_wrapper_diagnostics_exception_cannot_replace_successful_tool_result(
     )
 
     result = json.loads(
-        wrapped(
+        asyncio.run(wrapped(
             str(repo)
-        )
+        ))
     )
 
     assert result["status"] == "ok"
diff --git a/tests/test_mcp_documentation.py b/tests/test_mcp_documentation.py
index 546f8db..3096c28 100644
--- a/tests/test_mcp_documentation.py
+++ b/tests/test_mcp_documentation.py
@@ -1,3 +1,4 @@
+import asyncio
 import inspect
 import json
 from pathlib import Path
@@ -87,7 +88,7 @@ def test_documentation_default_returns_only_index(monkeypatch):
         return original(path)
 
     monkeypatch.setattr(documentation, "_read_json", tracked)
-    result = json.loads(mcp_server.get_mcp_documentation.fn())
+    result = json.loads(asyncio.run(mcp_server.get_mcp_documentation.fn()))
 
     assert result["version"]
     assert len(result["tools"]) == 29
@@ -107,7 +108,7 @@ def test_get_project_architecture_catalog_version_and_semantics():
     assert documentation.validate_documentation_catalog() == index
 
     response = json.loads(
-        mcp_server.get_mcp_documentation.fn(tool="get_project_architecture")
+        asyncio.run(mcp_server.get_mcp_documentation.fn(tool="get_project_architecture"))
     )
     assert response["version"] == index["version"]
     assert list(response["tools"]) == ["get_project_architecture"]
@@ -185,10 +186,10 @@ def test_single_tool_and_section_filters_load_only_selected_document(monkeypatch
 
     monkeypatch.setattr(documentation, "_read_json", tracked)
     result = json.loads(
-        mcp_server.get_mcp_documentation.fn(
+        asyncio.run(mcp_server.get_mcp_documentation.fn(
             tool="get_file_edit_context",
             sections=["parameters", "freshness", "errors"],
-        )
+        ))
     )
 
     assert list(result["tools"]) == ["get_file_edit_context"]
@@ -205,14 +206,14 @@ def test_single_tool_and_section_filters_load_only_selected_document(monkeypatch
 
 
 def test_explicit_multi_tool_filter_is_deterministic():
-    first = mcp_server.get_mcp_documentation.fn(
+    first = asyncio.run(mcp_server.get_mcp_documentation.fn(
         tools=["get_module_context", "analyze_project"],
         sections=["purpose"],
-    )
-    second = mcp_server.get_mcp_documentation.fn(
+    ))
+    second = asyncio.run(mcp_server.get_mcp_documentation.fn(
         tools=["analyze_project", "get_module_context"],
         sections=["purpose"],
-    )
+    ))
 
     assert first == second
     assert list(json.loads(first)["tools"]) == [
diff --git a/tests/test_mcp_incremental_hydration.py b/tests/test_mcp_incremental_hydration.py
index 87d3002..78eee53 100644
--- a/tests/test_mcp_incremental_hydration.py
+++ b/tests/test_mcp_incremental_hydration.py
@@ -1,5 +1,6 @@
 """End-to-end MCP test for incremental state persistence and live context hydration."""
 
+import asyncio
 import json
 from copy import copy, deepcopy
 import os
@@ -93,7 +94,7 @@ def _build_local_fallback_engine(tmp_path, monkeypatch, source):
 
 def _local_update(repo, provider):
     return json.loads(
-        mcp_server.update_file.fn(repo_path=str(repo), file_path=str(provider))
+        asyncio.run(mcp_server.update_file.fn(repo_path=str(repo), file_path=str(provider)))
     )
 
 
@@ -2031,7 +2032,7 @@ def test_update_persist_restart_hydrate_keeps_live_reverse_context(tmp_path, mon
     consumer = repo / "consumer.py"
     consumer.write_text("from provider import run\nrun()\n", encoding="utf-8")
     update = json.loads(
-        mcp_server.update_file.fn(repo_path=str(repo), file_path=str(consumer))
+        asyncio.run(mcp_server.update_file.fn(repo_path=str(repo), file_path=str(consumer)))
     )
     assert update["status"] == "UPDATED"
     assert update["live_state_persisted"] is True
@@ -2045,9 +2046,9 @@ def test_update_persist_restart_hydrate_keeps_live_reverse_context(tmp_path, mon
         hydrated.state.modules,
     )
     context = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(repo), file_path="provider.py", compact=False
-        )
+        ))
     )
 
     assert context["consumers"]["items"] == [
diff --git a/tests/test_mcp_regressions.py b/tests/test_mcp_regressions.py
index fef1019..23c1862 100644
--- a/tests/test_mcp_regressions.py
+++ b/tests/test_mcp_regressions.py
@@ -624,11 +624,11 @@ def test_consumer_queries_fail_closed_when_artifact_consumption_is_not_fresh(
     )
     _patch_empty_registries(monkeypatch)
 
-    artifacts = mcp_server.get_artifacts_for_module.fn(
+    artifacts = asyncio.run(mcp_server.get_artifacts_for_module.fn(
         str(tmp_path), "provider", include_consumers=True
-    )
-    lookup = mcp_server.lookup_artifact_by_symbol.fn(str(tmp_path), "foo")
-    blast = mcp_server.get_artifact_blast_radius.fn(str(tmp_path), "provider::foo")
+    ))
+    lookup = asyncio.run(mcp_server.lookup_artifact_by_symbol.fn(str(tmp_path), "foo"))
+    blast = asyncio.run(mcp_server.get_artifact_blast_radius.fn(str(tmp_path), "provider::foo"))
 
     assert "unavailable or stale" in artifacts
     assert "unavailable or stale" in lookup
@@ -657,9 +657,9 @@ def test_own_symbols_excludes_legacy_category_symbols_from_artifact_queries(
     assert query_helpers.canonical_symbol_catalog(state.artifacts["provider"]) == {
         "foo": "function"
     }
-    artifacts = mcp_server.get_artifacts_for_module.fn(str(tmp_path), "provider")
-    lookup = mcp_server.lookup_artifact_by_symbol.fn(str(tmp_path), "legacy_old")
-    blast = mcp_server.get_artifact_blast_radius.fn(str(tmp_path), "legacy_old")
+    artifacts = asyncio.run(mcp_server.get_artifacts_for_module.fn(str(tmp_path), "provider"))
+    lookup = asyncio.run(mcp_server.lookup_artifact_by_symbol.fn(str(tmp_path), "legacy_old"))
+    blast = asyncio.run(mcp_server.get_artifact_blast_radius.fn(str(tmp_path), "legacy_old"))
 
     assert "legacy_old" not in artifacts
     assert "No current artifacts" in lookup
@@ -699,11 +699,11 @@ def test_stale_topology_is_not_presented_in_file_edit_context_after_incremental_
     _patch_empty_registries(monkeypatch)
 
     edit_context = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(tmp_path),
             file_path="provider.py",
             compact=False,
-        )
+        ))
     )
 
     assert edit_context["risk_score"] is None
@@ -727,9 +727,9 @@ def test_minimal_file_context_fails_closed_without_usable_live_graph(
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root, *, _defer_migration=False: None)
     missing = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(tmp_path), target="1/1", mode="minimal"
-        )
+        ))
     )
 
     state = RepositoryAnalysisState(modules={"provider": object()})
@@ -737,9 +737,9 @@ def test_minimal_file_context_fails_closed_without_usable_live_graph(
         mcp_runtime, "get_or_init_engine", lambda _root, *, _defer_migration=False: SimpleNamespace(state=state)
     )
     missing_graph = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(tmp_path), target="1/1", mode="minimal"
-        )
+        ))
     )
 
     assert missing["status"] == "unavailable"
@@ -759,7 +759,7 @@ def test_module_context_fails_closed_when_canonical_graph_is_missing(
         lambda _root: ({"provider": "1/1"}, {"1/1": "provider"}, {}, {}),
     )
 
-    result = mcp_server.get_module_context.fn(str(tmp_path), "provider")
+    result = asyncio.run(mcp_server.get_module_context.fn(str(tmp_path), "provider"))
 
     assert "dependency graph is unavailable" in result
     assert "live_canonical_graph" not in result
@@ -793,7 +793,7 @@ def test_project_architecture_does_not_reconstruct_reports_from_cached_live_anal
     )
 
     result = json.loads(
-        mcp_server.get_project_architecture.fn(str(tmp_path))
+        asyncio.run(mcp_server.get_project_architecture.fn(str(tmp_path)))
     )
 
     assert result["status"] == "partial"
@@ -819,7 +819,7 @@ def test_lookup_returns_symbol_facts_when_consumers_are_stale(tmp_path, monkeypa
     )
     _patch_empty_registries(monkeypatch)
 
-    result = json.loads(mcp_server.lookup_artifact_by_symbol.fn(str(tmp_path), "foo"))
+    result = json.loads(asyncio.run(mcp_server.lookup_artifact_by_symbol.fn(str(tmp_path), "foo")))
     artifact = result["artifacts"]["provider::foo"]
 
     assert artifact["full_name"] == "provider::foo"
@@ -846,10 +846,10 @@ def test_blast_radius_rejects_ambiguous_textual_leaf(tmp_path, monkeypatch):
     _patch_empty_registries(monkeypatch)
 
     ambiguous = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(str(tmp_path), "foo")
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(str(tmp_path), "foo"))
     )
     exact = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(str(tmp_path), "alpha::foo")
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(str(tmp_path), "alpha::foo"))
     )
 
     assert ambiguous["error"] == "Ambiguous canonical artifact identity."
@@ -878,9 +878,9 @@ def test_full_file_context_public_api_uses_canonical_symbol_domain(
     _patch_empty_registries(monkeypatch)
 
     result = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(tmp_path), file_path="provider.py", compact=False
-        )
+        ))
     )
 
     assert result["public_api"]["items"] == {"provider::foo": "provider::foo"}
@@ -911,19 +911,19 @@ def test_live_first_tools_other_than_project_architecture_work_without_any_saved
     )
 
     blast = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(str(repo), "pkg.module::api", compact=False)
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(str(repo), "pkg.module::api", compact=False))
     )
     edit = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             str(repo), "pkg/module.py", compact=False, max_items=10
-        )
+        ))
     )
-    module = json.loads(mcp_server.get_module_context.fn(str(repo), "pkg.module"))
+    module = json.loads(asyncio.run(mcp_server.get_module_context.fn(str(repo), "pkg.module")))
     artifacts = json.loads(
-        mcp_server.get_artifacts_for_module.fn(str(repo), "pkg.module", compact=False)
+        asyncio.run(mcp_server.get_artifacts_for_module.fn(str(repo), "pkg.module", compact=False))
     )
     lookup = json.loads(
-        mcp_server.lookup_artifact_by_symbol.fn(str(repo), "api", compact=False)
+        asyncio.run(mcp_server.lookup_artifact_by_symbol.fn(str(repo), "api", compact=False))
     )
 
     assert blast["data_source"] == "live_canonical_state"
@@ -971,7 +971,7 @@ def test_analysis_endpoint_returns_reusable_job_and_pollable_completion(
         assert second["job_id"] == first["job_id"]
         assert second["reused"] is True
         running = json.loads(
-            mcp_server.get_analysis_status.fn(str(repo), first["job_id"])
+            await mcp_server.get_analysis_status.fn(str(repo), first["job_id"])
         )
         assert running["status"] in {"queued", "running"}
 
@@ -980,7 +980,7 @@ def test_analysis_endpoint_returns_reusable_job_and_pollable_completion(
         task.join(timeout=5)
         assert not task.is_alive()
         completed = json.loads(
-            mcp_server.get_analysis_status.fn(str(repo), first["job_id"])
+            await mcp_server.get_analysis_status.fn(str(repo), first["job_id"])
         )
         assert completed["status"] == "completed"
         assert completed["error"] is None
@@ -1009,7 +1009,7 @@ def test_analysis_job_persists_failure_for_later_polling(tmp_path, monkeypatch):
         task.join(timeout=5)
         assert not task.is_alive()
         failed = json.loads(
-            mcp_server.get_analysis_status.fn(str(repo), accepted["job_id"])
+            await mcp_server.get_analysis_status.fn(str(repo), accepted["job_id"])
         )
         assert failed["status"] == "failed"
         assert "simulated analysis failure" in failed["error"]
@@ -1050,7 +1050,7 @@ def test_analysis_job_preserves_live_publish_timeout_status(tmp_path, monkeypatc
         assert not task.is_alive()
 
         completed = json.loads(
-            mcp_server.get_analysis_status.fn(str(repo), accepted["job_id"])
+            await mcp_server.get_analysis_status.fn(str(repo), accepted["job_id"])
         )
         assert completed["status"] == "completed"
         assert completed["live_publish_status"] == "timed_out"
@@ -1091,7 +1091,7 @@ def test_analysis_status_marks_previous_server_job_interrupted(tmp_path, monkeyp
         },
     )
 
-    result = json.loads(mcp_server.get_analysis_status.fn(str(repo), job_id))
+    result = json.loads(asyncio.run(mcp_server.get_analysis_status.fn(str(repo), job_id)))
 
     assert result["status"] == "interrupted"
     assert result["error"] == "owner_process_changed"
@@ -1390,7 +1390,7 @@ def test_analysis_status_bounds_and_exposes_skipped_python_files(tmp_path):
     )
 
     bounded = json.loads(
-        mcp_server.get_analysis_status.fn(str(repo), job_id, max_skipped_files=1)
+        asyncio.run(mcp_server.get_analysis_status.fn(str(repo), job_id, max_skipped_files=1))
     )
     collection = bounded["analysis_coverage"]["skipped_python_files"]
     assert collection["total"] == 3
@@ -1401,7 +1401,7 @@ def test_analysis_status_bounds_and_exposes_skipped_python_files(tmp_path):
     assert collection["items"][0]["column_number"] == 5
 
     unbounded = json.loads(
-        mcp_server.get_analysis_status.fn(str(repo), job_id, max_skipped_files=None)
+        asyncio.run(mcp_server.get_analysis_status.fn(str(repo), job_id, max_skipped_files=None))
     )
     all_items = unbounded["analysis_coverage"]["skipped_python_files"]
     assert all_items["truncated"] is False
@@ -1465,7 +1465,7 @@ def test_analysis_status_exposes_latest_worker_progress(tmp_path, monkeypatch):
         accepted = json.loads(await mcp_server.analyze_project.fn(str(repo)))
         await asyncio.to_thread(progress_written.wait)
         running = json.loads(
-            mcp_server.get_analysis_status.fn(str(repo), accepted["job_id"])
+            await mcp_server.get_analysis_status.fn(str(repo), accepted["job_id"])
         )
         assert running["status"] == "running"
         assert running["message"] == "Indexing 42 modules..."
@@ -1525,14 +1525,14 @@ def test_get_analysis_status_large_output_preflight_gate(tmp_path):
     analysis_jobs._write_analysis_job(repo, job_payload)
 
     # 1. Default max_skipped_files=10 -> small output below threshold -> returns normally
-    raw_default = mcp_server.get_analysis_status.fn(str(repo), job_id)
+    raw_default = asyncio.run(mcp_server.get_analysis_status.fn(str(repo), job_id))
     res_default = json.loads(raw_default)
     assert res_default["status"] == "completed"
     assert len(res_default["analysis_coverage"]["skipped_python_files"]["items"]) == 10
     assert len(raw_default.encode("utf-8")) < 15360
 
     # 2. Unlimited max_skipped_files=None with allow_large_output=False -> auto-bounded
-    raw_warn = mcp_server.get_analysis_status.fn(str(repo), job_id, max_skipped_files=None)
+    raw_warn = asyncio.run(mcp_server.get_analysis_status.fn(str(repo), job_id, max_skipped_files=None))
     warn = json.loads(raw_warn)
     assert warn["status"] == "completed"
     assert "_output" in warn
@@ -1544,7 +1544,7 @@ def test_get_analysis_status_large_output_preflight_gate(tmp_path):
     assert len(raw_warn.encode("utf-8")) <= 15360
 
     # 3. Unlimited max_skipped_files=None with allow_large_output=True -> full status
-    raw_override = mcp_server.get_analysis_status.fn(str(repo), job_id, max_skipped_files=None, allow_large_output=True)
+    raw_override = asyncio.run(mcp_server.get_analysis_status.fn(str(repo), job_id, max_skipped_files=None, allow_large_output=True))
     override = json.loads(raw_override)
     assert override["status"] == "completed"
     assert len(override["analysis_coverage"]["skipped_python_files"]["items"]) == 250
@@ -1567,10 +1567,10 @@ def test_lookup_index_entries_distinguishes_active_recovery_and_missing(
     )
 
     result = json.loads(
-        mcp_server.lookup_index_entries.fn(
+        asyncio.run(mcp_server.lookup_index_entries.fn(
             repo_path=str(tmp_path),
             ids=["1/1", "2/1", "A1/1", "a2/1", "999/1"],
-        )
+        ))
     )
 
     assert result["1/1"] == {"name": "pkg.active", "status": "active"}
@@ -1597,10 +1597,10 @@ def test_lookup_index_entries_large_output_preflight_gate(tmp_path, monkeypatch)
     ids_with_dup = ids + ["0/1", "1/1"]
 
     # 1. Above threshold with default allow_large_output=False -> auto-bounded prefix with _output metadata
-    raw_warn = mcp_server.lookup_index_entries.fn(
+    raw_warn = asyncio.run(mcp_server.lookup_index_entries.fn(
         repo_path=str(tmp_path),
         ids=ids_with_dup,
-    )
+    ))
     warn = json.loads(raw_warn)
     assert "_output" in warn
     assert warn["_output"]["auto_bounded"] is True
@@ -1611,11 +1611,11 @@ def test_lookup_index_entries_large_output_preflight_gate(tmp_path, monkeypatch)
     assert len(raw_warn.encode("utf-8")) <= 15360
 
     # 2. Above threshold with allow_large_output=True -> full normal mapping
-    raw_override = mcp_server.lookup_index_entries.fn(
+    raw_override = asyncio.run(mcp_server.lookup_index_entries.fn(
         repo_path=str(tmp_path),
         ids=ids_with_dup,
         allow_large_output=True,
-    )
+    ))
     override = json.loads(raw_override)
     assert "_output" not in override
     assert len(override) == 200
@@ -1624,19 +1624,19 @@ def test_lookup_index_entries_large_output_preflight_gate(tmp_path, monkeypatch)
 
     # 3. Below threshold (<15 KiB) with allow_large_output=False -> normal mapping directly
     small_ids = ["0/1", "1/1", "2/1"]
-    raw_small_def = mcp_server.lookup_index_entries.fn(
+    raw_small_def = asyncio.run(mcp_server.lookup_index_entries.fn(
         repo_path=str(tmp_path),
         ids=small_ids,
-    )
+    ))
     small_def = json.loads(raw_small_def)
     assert "status" not in small_def
 
     # 4. Below threshold with allow_large_output=True is semantically identical
-    raw_small_override = mcp_server.lookup_index_entries.fn(
+    raw_small_override = asyncio.run(mcp_server.lookup_index_entries.fn(
         repo_path=str(tmp_path),
         ids=small_ids,
         allow_large_output=True,
-    )
+    ))
     small_override = json.loads(raw_small_override)
     assert small_def == small_override
 
@@ -1670,11 +1670,11 @@ def test_extract_indexed_report_context_returns_every_shared_resolver_block(tmp_
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
 
-    raw = mcp_server.extract_indexed_report_context.fn(
+    raw = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="pkg/cli.py",
         report_path=str(report_path),
-    )
+    ))
     result = json.loads(raw)
     expected = query_indexed_report(report, "pkg/cli.py", catalog, repo_root=str(tmp_path))
 
@@ -1687,18 +1687,18 @@ def test_extract_indexed_report_context_returns_every_shared_resolver_block(tmp_
     assert result["truncated"] is False
     assert result["artifacts"]["main::main"]["nested"]["text"] == "complete }, block"
 
-    bounded = json.loads(mcp_server.extract_indexed_report_context.fn(
+    bounded = json.loads(asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path), query="pkg/cli.py", report_path=str(report_path),
         max_items=1, fields=["artifacts", "artifact_count", "total_artifact_count", "truncated"],
-    ))
+    )))
     assert bounded["artifact_count"] == 1
     assert bounded["total_artifact_count"] == 2
     assert bounded["truncated"] is True
 
-    unbounded = json.loads(mcp_server.extract_indexed_report_context.fn(
+    unbounded = json.loads(asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path), query="pkg/cli.py", report_path=str(report_path),
         max_items=None, fields=["artifacts", "truncated"],
-    ))
+    )))
     assert len(unbounded["artifacts"]) == 2
     assert unbounded["truncated"] is False
 
@@ -1733,17 +1733,17 @@ def test_extract_indexed_report_context_can_filter_to_public_api(tmp_path, monke
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
 
     all_artifacts = json.loads(
-        mcp_server.extract_indexed_report_context.fn(
+        asyncio.run(mcp_server.extract_indexed_report_context.fn(
             repo_path=str(tmp_path), query="pkg/cli.py", report_path=str(report_path)
-        )
+        ))
     )
     public_only = json.loads(
-        mcp_server.extract_indexed_report_context.fn(
+        asyncio.run(mcp_server.extract_indexed_report_context.fn(
             repo_path=str(tmp_path),
             query="pkg/cli.py",
             report_path=str(report_path),
             public_api_only=True,
-        )
+        ))
     )
 
     assert set(all_artifacts["artifacts"]) == {
@@ -1798,11 +1798,11 @@ def test_extract_indexed_report_context_nested_progressive_disclosure(tmp_path,
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
 
     # 1. Default Resolved (cap 3)
-    raw_default = mcp_server.extract_indexed_report_context.fn(
+    raw_default = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
-    )
+    ))
     res_default = json.loads(raw_default)
     art1 = res_default["artifacts"]["main::service"]
     assert art1["consumer_count"] == 5
@@ -1838,12 +1838,12 @@ def test_extract_indexed_report_context_nested_progressive_disclosure(tmp_path,
     }
 
     # 2. Default Indexed (cap 3)
-    raw_indexed = mcp_server.extract_indexed_report_context.fn(
+    raw_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         resolve_indices=False,
-    )
+    ))
     res_indexed = json.loads(raw_indexed)
     art1_idx = res_indexed["artifacts"]["A1/1"]
     assert art1_idx["consumer_count"] == 5
@@ -1853,12 +1853,12 @@ def test_extract_indexed_report_context_nested_progressive_disclosure(tmp_path,
     assert [catalog.modules[m] for m in art1_idx["consumer_module_indices"]] == art1["consumer_modules"]
 
     # 3. evidence_limit = 0
-    raw_zero = mcp_server.extract_indexed_report_context.fn(
+    raw_zero = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         evidence_limit=0,
-    )
+    ))
     res_zero = json.loads(raw_zero)
     assert res_zero["artifacts"]["main::service"]["consumer_modules"] == []
     assert res_zero["artifacts"]["main::service"]["consumer_count"] == 5
@@ -1866,25 +1866,25 @@ def test_extract_indexed_report_context_nested_progressive_disclosure(tmp_path,
     assert res_zero["artifacts"]["main::isolated"]["consumer_modules_truncated"] is False
 
     # 4. evidence_limit = None (lossless evidence)
-    raw_full = mcp_server.extract_indexed_report_context.fn(
+    raw_full = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         evidence_limit=None,
-    )
+    ))
     res_full = json.loads(raw_full)
     assert len(res_full["artifacts"]["main::service"]["consumer_modules"]) == 5
     assert res_full["artifacts"]["main::service"]["consumer_modules_truncated"] is False
     assert "expand" not in res_full
 
     # 5. Fully lossless: max_items=None, evidence_limit=None
-    raw_lossless = mcp_server.extract_indexed_report_context.fn(
+    raw_lossless = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         max_items=None,
         evidence_limit=None,
-    )
+    ))
     res_lossless = json.loads(raw_lossless)
     assert res_lossless["artifact_count"] == 2
     assert len(res_lossless["artifacts"]["main::service"]["consumer_modules"]) == 5
@@ -1892,42 +1892,42 @@ def test_extract_indexed_report_context_nested_progressive_disclosure(tmp_path,
     assert "expand" not in res_lossless
 
     # 6. fields excluding artifacts => no expand descriptor
-    raw_fields_no_art = mcp_server.extract_indexed_report_context.fn(
+    raw_fields_no_art = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         fields=["resolution", "total_artifact_count"],
-    )
+    ))
     res_fields_no_art = json.loads(raw_fields_no_art)
     assert "expand" not in res_fields_no_art
     assert "artifacts" not in res_fields_no_art
     assert res_fields_no_art["total_artifact_count"] == 2
 
     # 7. fields including artifacts => expand descriptor is attached
-    raw_fields_with_art = mcp_server.extract_indexed_report_context.fn(
+    raw_fields_with_art = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         fields=["artifacts", "artifact_count"],
-    )
+    ))
     res_fields_with_art = json.loads(raw_fields_with_art)
     assert "expand" in res_fields_with_art
     assert "artifacts" in res_fields_with_art
 
     # 8. negative evidence_limit (Contextor convention: safe_limit = max(0, limit))
-    raw_neg = mcp_server.extract_indexed_report_context.fn(
+    raw_neg = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         evidence_limit=-1,
-    )
+    ))
     res_neg = json.loads(raw_neg)
     assert res_neg["artifacts"]["main::service"]["consumer_modules"] == []
     assert res_neg["artifacts"]["main::service"]["consumer_count"] == 5
     assert res_neg["artifacts"]["main::service"]["consumer_modules_truncated"] is True
 
     # 9. Non-default parameter preservation in expand retry descriptors
-    raw_nondefault = mcp_server.extract_indexed_report_context.fn(
+    raw_nondefault = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
@@ -1935,7 +1935,7 @@ def test_extract_indexed_report_context_nested_progressive_disclosure(tmp_path,
         public_api_only=True,
         max_items=1,
         fields=["artifacts", "artifact_count"],
-    )
+    ))
     res_nondefault = json.loads(raw_nondefault)
     assert "expand" in res_nondefault
     exp_nd = res_nondefault["expand"]
@@ -2027,24 +2027,24 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
 
     # 1. Invalid representation -> Fail-closed error
-    raw_invalid = mcp_server.extract_indexed_report_context.fn(
+    raw_invalid = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         representation="xml",
-    )
+    ))
     res_invalid = json.loads(raw_invalid)
     assert "error" in res_invalid
     assert res_invalid["representation"] == "xml"
     assert res_invalid["allowed_representations"] == ["auto", "indexed", "named"]
 
     # 2. Legacy representation=None -> 100% legacy A12.3 behavior (no protocol metadata)
-    raw_legacy = mcp_server.extract_indexed_report_context.fn(
+    raw_legacy = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         representation=None,
-    )
+    ))
     res_legacy = json.loads(raw_legacy)
     assert "representation" not in res_legacy
     assert "resolve_via" not in res_legacy
@@ -2052,24 +2052,24 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
     assert "main::art_ten" in res_legacy["artifacts"]
 
     # 3. Explicit representation="named" -> Protocol metadata attached
-    raw_named = mcp_server.extract_indexed_report_context.fn(
+    raw_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         representation="named",
-    )
+    ))
     res_named = json.loads(raw_named)
     assert res_named["representation"] == "named"
     assert "resolve_via" not in res_named
     assert "main::art_ten" in res_named["artifacts"]
 
     # 4. Explicit representation="indexed" -> Protocol metadata attached
-    raw_indexed = mcp_server.extract_indexed_report_context.fn(
+    raw_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         representation="indexed",
-    )
+    ))
     res_indexed = json.loads(raw_indexed)
     assert res_indexed["representation"] == "indexed"
     assert res_indexed["resolve_via"] == "lookup_index_entries"
@@ -2077,45 +2077,45 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
 
     # 5. Deterministic Precedence over resolve_indices
     # representation="named" with resolve_indices=False -> resolved named
-    raw_prec_named = mcp_server.extract_indexed_report_context.fn(
+    raw_prec_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         resolve_indices=False,
         representation="named",
-    )
+    ))
     res_prec_named = json.loads(raw_prec_named)
     assert res_prec_named["representation"] == "named"
     assert "main::art_ten" in res_prec_named["artifacts"]
 
     # representation="indexed" with resolve_indices=True -> indexed
-    raw_prec_indexed = mcp_server.extract_indexed_report_context.fn(
+    raw_prec_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         resolve_indices=True,
         representation="indexed",
-    )
+    ))
     res_prec_indexed = json.loads(raw_prec_indexed)
     assert res_prec_indexed["representation"] == "indexed"
     assert res_prec_indexed["resolve_via"] == "lookup_index_entries"
     assert "A10/1" in res_prec_indexed["artifacts"]
 
     # 6. S2 Canonical Selection Parity between explicit named and indexed when truncated
-    raw_named_cap2 = mcp_server.extract_indexed_report_context.fn(
+    raw_named_cap2 = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         max_items=2,
         representation="named",
-    )
-    raw_indexed_cap2 = mcp_server.extract_indexed_report_context.fn(
+    ))
+    raw_indexed_cap2 = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         max_items=2,
         representation="indexed",
-    )
+    ))
     res_named_cap2 = json.loads(raw_named_cap2)
     res_indexed_cap2 = json.loads(raw_indexed_cap2)
     named_ids = [entry["artifact_id"] for entry in res_named_cap2["artifacts"].values()]
@@ -2123,14 +2123,14 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
     assert named_ids == indexed_ids == ["A10/1", "A20/1"]
 
     # 7. Auto Below Threshold (SMALL payload saves < 512 B) -> Direct Named Result
-    raw_auto_small = mcp_server.extract_indexed_report_context.fn(
+    raw_auto_small = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         max_items=1,
         evidence_limit=1,
         representation="auto",
-    )
+    ))
     res_auto_small = json.loads(raw_auto_small)
     assert res_auto_small["representation"] == "named"
     assert res_auto_small["requested_representation"] == "auto"
@@ -2172,13 +2172,13 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
         lambda *_args, **_kwargs: large_catalog,
     )
 
-    raw_auto_large = mcp_server.extract_indexed_report_context.fn(
+    raw_auto_large = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="large_main.py",
         report_path=str(large_report_path),
         evidence_limit=80,
         representation="auto",
-    )
+    ))
     res_auto_large = json.loads(raw_auto_large)
     assert res_auto_large["status"] == "representation_decision_required"
     assert res_auto_large["requested_representation"] == "auto"
@@ -2201,25 +2201,25 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
     named_retry_kwargs = dict(res_auto_large["options"]["named"])
     indexed_retry_kwargs = dict(res_auto_large["options"]["indexed"])
 
-    raw_named_exec = mcp_server.extract_indexed_report_context.fn(
+    raw_named_exec = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path), **named_retry_kwargs
-    )
-    raw_indexed_exec = mcp_server.extract_indexed_report_context.fn(
+    ))
+    raw_indexed_exec = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path), **indexed_retry_kwargs
-    )
+    ))
 
     assert len(raw_named_exec.encode("utf-8")) == res_auto_large["sizes"]["named_bytes"]
     assert len(raw_indexed_exec.encode("utf-8")) == res_auto_large["sizes"]["indexed_bytes"]
 
     # 10. Fields without artifacts skips negotiation
-    raw_fields_no_art = mcp_server.extract_indexed_report_context.fn(
+    raw_fields_no_art = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="large_main.py",
         report_path=str(large_report_path),
         evidence_limit=50,
         fields=["resolution", "total_artifact_count"],
         representation="auto",
-    )
+    ))
     res_fields_no_art = json.loads(raw_fields_no_art)
     assert res_fields_no_art["representation"] == "named"
     assert res_fields_no_art["requested_representation"] == "auto"
@@ -2232,14 +2232,14 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
         "contextor.core.report_query.catalog_from_registry",
         lambda *_args, **_kwargs: catalog,
     )
-    raw_lossless_named = mcp_server.extract_indexed_report_context.fn(
+    raw_lossless_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         max_items=None,
         evidence_limit=None,
         representation="named",
-    )
+    ))
     res_lossless_named = json.loads(raw_lossless_named)
     assert res_lossless_named["representation"] == "named"
     assert res_lossless_named["artifact_count"] == 5
@@ -2247,14 +2247,14 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
     assert res_lossless_named["truncated"] is False
     assert len(res_lossless_named["artifacts"]["main::art_ten"]["consumer_modules"]) == 7
 
-    raw_lossless_indexed = mcp_server.extract_indexed_report_context.fn(
+    raw_lossless_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(report_path),
         max_items=None,
         evidence_limit=None,
         representation="indexed",
-    )
+    ))
     res_lossless_indexed = json.loads(raw_lossless_indexed)
     assert res_lossless_indexed["representation"] == "indexed"
     assert res_lossless_indexed["resolve_via"] == "lookup_index_entries"
@@ -2285,35 +2285,35 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
     )
 
     # Legacy: sorted by symbol string -> "main::alpha_symbol" (A20/1) comes first
-    raw_ord_legacy = mcp_server.extract_indexed_report_context.fn(
+    raw_ord_legacy = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(ordering_report_path),
         max_items=1,
         representation=None,
-    )
+    ))
     res_ord_legacy = json.loads(raw_ord_legacy)
     assert list(res_ord_legacy["artifacts"].keys()) == ["main::alpha_symbol"]
 
     # Explicit Named: sorted canonically by artifact ID -> "A10/1" ("main::zeta_symbol") comes first
-    raw_ord_explicit_named = mcp_server.extract_indexed_report_context.fn(
+    raw_ord_explicit_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(ordering_report_path),
         max_items=1,
         representation="named",
-    )
+    ))
     res_ord_explicit_named = json.loads(raw_ord_explicit_named)
     assert list(res_ord_explicit_named["artifacts"].keys()) == ["main::zeta_symbol"]
 
     # Explicit Indexed: sorted canonically by artifact ID -> "A10/1" comes first
-    raw_ord_explicit_indexed = mcp_server.extract_indexed_report_context.fn(
+    raw_ord_explicit_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(ordering_report_path),
         max_items=1,
         representation="indexed",
-    )
+    ))
     res_ord_explicit_indexed = json.loads(raw_ord_explicit_indexed)
     assert list(res_ord_explicit_indexed["artifacts"].keys()) == ["A10/1"]
 
@@ -2322,14 +2322,14 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
         "contextor.core.report_query.catalog_from_registry",
         lambda *_args, **_kwargs: large_catalog,
     )
-    raw_auto_large_cap1 = mcp_server.extract_indexed_report_context.fn(
+    raw_auto_large_cap1 = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="large_main.py",
         report_path=str(large_report_path),
         max_items=1,
         evidence_limit=80,
         representation="auto",
-    )
+    ))
     res_auto_large_cap1 = json.loads(raw_auto_large_cap1)
     assert res_auto_large_cap1["status"] == "representation_decision_required"
     assert res_auto_large_cap1["artifact_count"] == 1
@@ -2382,14 +2382,14 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
         lambda *_args, **_kwargs: multi_catalog,
     )
 
-    raw_auto_mismatch = mcp_server.extract_indexed_report_context.fn(
+    raw_auto_mismatch = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="multi_mismatch.py",
         report_path=str(multi_report_path),
         max_items=2,
         evidence_limit=40,
         representation="auto",
-    )
+    ))
     res_auto_mismatch = json.loads(raw_auto_mismatch)
     assert res_auto_mismatch["status"] == "representation_decision_required"
     assert res_auto_mismatch["total_artifact_count"] == 3
@@ -2398,14 +2398,14 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
 
     # Options execution verification
     named_opt_exec = json.loads(
-        mcp_server.extract_indexed_report_context.fn(
+        asyncio.run(mcp_server.extract_indexed_report_context.fn(
             repo_path=str(tmp_path), **res_auto_mismatch["options"]["named"]
-        )
+        ))
     )
     indexed_opt_exec = json.loads(
-        mcp_server.extract_indexed_report_context.fn(
+        asyncio.run(mcp_server.extract_indexed_report_context.fn(
             repo_path=str(tmp_path), **res_auto_mismatch["options"]["indexed"]
-        )
+        ))
     )
     assert list(named_opt_exec["artifacts"].keys()) == [
         "multi_mismatch::zeta_symbol",
@@ -2419,14 +2419,14 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
     )
 
     # 15. Execute E1 auto expansion with stateless renegotiation (CHECK 2)
-    raw_auto_capped_evidence = mcp_server.extract_indexed_report_context.fn(
+    raw_auto_capped_evidence = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="multi_mismatch.py",
         report_path=str(multi_report_path),
         max_items=2,
         evidence_limit=0,
         representation="auto",
-    )
+    ))
     res_auto_capped = json.loads(raw_auto_capped_evidence)
     assert res_auto_capped["representation"] == "named"
     assert res_auto_capped["requested_representation"] == "auto"
@@ -2437,32 +2437,32 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
     )
 
     # Executing retry_with_full_evidence renegotiates into decision response
-    raw_retry_full = mcp_server.extract_indexed_report_context.fn(
+    raw_retry_full = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         **res_auto_capped["expand"]["retry_with_full_evidence"],
-    )
+    ))
     res_retry_full = json.loads(raw_retry_full)
     assert res_retry_full["status"] == "representation_decision_required"
     assert res_retry_full["sizes"]["bytes_saved"] >= 512
 
     # Executing retry_fully_lossless under auto
-    raw_retry_lossless = mcp_server.extract_indexed_report_context.fn(
+    raw_retry_lossless = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         **res_auto_capped["expand"]["retry_fully_lossless"],
-    )
+    ))
     res_retry_lossless = json.loads(raw_retry_lossless)
     assert res_retry_lossless["status"] == "representation_decision_required"
     assert res_retry_lossless["total_artifact_count"] == 3
 
     # 16. Explicit expand preserves representation (CHECK 3)
-    raw_named_capped = mcp_server.extract_indexed_report_context.fn(
+    raw_named_capped = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="multi_mismatch.py",
         report_path=str(multi_report_path),
         max_items=2,
         evidence_limit=1,
         representation="named",
-    )
+    ))
     res_named_capped = json.loads(raw_named_capped)
     assert (
         res_named_capped["expand"]["retry_with_full_evidence"]["representation"]
@@ -2473,22 +2473,22 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
         == "named"
     )
     named_expanded = json.loads(
-        mcp_server.extract_indexed_report_context.fn(
+        asyncio.run(mcp_server.extract_indexed_report_context.fn(
             repo_path=str(tmp_path),
             **res_named_capped["expand"]["retry_with_full_evidence"],
-        )
+        ))
     )
     assert named_expanded["representation"] == "named"
     assert len(named_expanded["artifacts"]["multi_mismatch::zeta_symbol"]["consumer_modules"]) == 39
 
-    raw_indexed_capped = mcp_server.extract_indexed_report_context.fn(
+    raw_indexed_capped = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="multi_mismatch.py",
         report_path=str(multi_report_path),
         max_items=2,
         evidence_limit=1,
         representation="indexed",
-    )
+    ))
     res_indexed_capped = json.loads(raw_indexed_capped)
     assert (
         res_indexed_capped["expand"]["retry_with_full_evidence"]["representation"]
@@ -2499,17 +2499,17 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
         == "indexed"
     )
     indexed_expanded = json.loads(
-        mcp_server.extract_indexed_report_context.fn(
+        asyncio.run(mcp_server.extract_indexed_report_context.fn(
             repo_path=str(tmp_path),
             **res_indexed_capped["expand"]["retry_with_full_evidence"],
-        )
+        ))
     )
     assert indexed_expanded["representation"] == "indexed"
     assert indexed_expanded["resolve_via"] == "lookup_index_entries"
     assert len(indexed_expanded["artifacts"]["A10/1"]["consumer_module_indices"]) == 39
 
     # 17. Fields with artifacts in auto mode (CHECK 4)
-    raw_auto_fields = mcp_server.extract_indexed_report_context.fn(
+    raw_auto_fields = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="multi_mismatch.py",
         report_path=str(multi_report_path),
@@ -2517,17 +2517,17 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
         evidence_limit=40,
         fields=["artifacts", "artifact_count"],
         representation="auto",
-    )
+    ))
     res_auto_fields = json.loads(raw_auto_fields)
     assert res_auto_fields["status"] == "representation_decision_required"
     assert res_auto_fields["options"]["named"]["fields"] == ["artifacts", "artifact_count"]
     assert res_auto_fields["options"]["indexed"]["fields"] == ["artifacts", "artifact_count"]
-    named_f_exec = mcp_server.extract_indexed_report_context.fn(
+    named_f_exec = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path), **res_auto_fields["options"]["named"]
-    )
-    indexed_f_exec = mcp_server.extract_indexed_report_context.fn(
+    ))
+    indexed_f_exec = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path), **res_auto_fields["options"]["indexed"]
-    )
+    ))
     assert len(named_f_exec.encode("utf-8")) == res_auto_fields["sizes"]["named_bytes"]
     assert len(indexed_f_exec.encode("utf-8")) == res_auto_fields["sizes"]["indexed_bytes"]
     named_f_obj = json.loads(named_f_exec)
@@ -2550,14 +2550,14 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
         return rewritten, diag
 
     monkeypatch.setattr(rq, "rewrite_selected_indices", _mismatch_rewrite)
-    raw_mismatch_fallback = mcp_server.extract_indexed_report_context.fn(
+    raw_mismatch_fallback = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="multi_mismatch.py",
         report_path=str(multi_report_path),
         max_items=2,
         evidence_limit=40,
         representation="auto",
-    )
+    ))
     res_mismatch_fallback = json.loads(raw_mismatch_fallback)
     assert "status" not in res_mismatch_fallback
     assert res_mismatch_fallback["representation"] == "named"
@@ -2587,13 +2587,13 @@ def test_extract_indexed_report_context_representation_negotiation(tmp_path, mon
         lambda *_args, **_kwargs: diag_catalog,
     )
     # Bounded query (max_items=1 selects only A1/1; A3/1 is outside bounded scope)
-    raw_diag_named = mcp_server.extract_indexed_report_context.fn(
+    raw_diag_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
         repo_path=str(tmp_path),
         query="main.py",
         report_path=str(diag_report_path),
         max_items=1,
         representation="named",
-    )
+    ))
     res_diag_named = json.loads(raw_diag_named)
     assert res_diag_named["artifact_count"] == 1
     assert len(res_diag_named["diagnostics"]["dropped_references"]) == 1
@@ -2649,9 +2649,9 @@ def test_file_edit_context_prefers_fresh_live_graph_over_stale_saved_matrix(
     (tmp_path / "provider.py").write_text("def run(): pass\n", encoding="utf-8")
 
     result = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(tmp_path), file_path="provider.py", compact=False
-        )
+        ))
     )
 
     assert result["consumers"]["items"] == [
@@ -2897,7 +2897,7 @@ def test_update_file_marks_running_mcp_server_as_requiring_restart(tmp_path, mon
     )
 
     current = json.loads(
-        mcp_server.update_file.fn(repo_path=str(repo), file_path=str(server_path))
+        asyncio.run(mcp_server.update_file.fn(repo_path=str(repo), file_path=str(server_path)))
     )
     assert current["runtime_restart_required"] is False
     assert "runtime_state" not in current
@@ -2908,7 +2908,7 @@ def test_update_file_marks_running_mcp_server_as_requiring_restart(tmp_path, mon
         lambda _path: True,
     )
     result = json.loads(
-        mcp_server.update_file.fn(repo_path=str(repo), file_path=str(server_path))
+        asyncio.run(mcp_server.update_file.fn(repo_path=str(repo), file_path=str(server_path)))
     )
 
     assert result["runtime_restart_required"] is True
@@ -2942,7 +2942,7 @@ def test_mcp_update_file_shapes_affected_modules_compact_full_and_fields(tmp_pat
     monkeypatch.setattr(update_file_module, "_persist_live_engine", lambda *_args: True)
 
     compact = json.loads(
-        mcp_server.update_file.fn(repo_path=str(tmp_path), file_path=str(target), compact=True)
+        asyncio.run(mcp_server.update_file.fn(repo_path=str(tmp_path), file_path=str(target), compact=True))
     )
     assert compact["status"] == "UPDATED"
     assert compact["blast_radius_state"] == "fresh"
@@ -2954,7 +2954,7 @@ def test_mcp_update_file_shapes_affected_modules_compact_full_and_fields(tmp_pat
     assert "items" not in compact["affected_modules"]
 
     full = json.loads(
-        mcp_server.update_file.fn(repo_path=str(tmp_path), file_path=str(target), compact=False, max_items=2)
+        asyncio.run(mcp_server.update_file.fn(repo_path=str(tmp_path), file_path=str(target), compact=False, max_items=2))
     )
     assert full["affected_modules"] == {
         "total": 3,
@@ -2966,7 +2966,7 @@ def test_mcp_update_file_shapes_affected_modules_compact_full_and_fields(tmp_pat
     assert "runtime_warning" not in full
 
     filtered = json.loads(
-        mcp_server.update_file.fn(
+        asyncio.run(mcp_server.update_file.fn(
             repo_path=str(tmp_path),
             file_path=str(target),
             fields=[
@@ -2975,7 +2975,7 @@ def test_mcp_update_file_shapes_affected_modules_compact_full_and_fields(tmp_pat
                 "runtime_state",
                 "runtime_warning",
             ],
-        )
+        ))
     )
     assert set(filtered.keys()) == {"status", "affected_modules"}
     assert filtered["status"] == "UPDATED"
@@ -3042,7 +3042,7 @@ def test_mcp_update_file_local_fallback_persists_every_returned_status(
     )
 
     response = json.loads(
-        mcp_server.update_file.fn(repo_path=str(root), file_path=str(target))
+        asyncio.run(mcp_server.update_file.fn(repo_path=str(root), file_path=str(target)))
     )
 
     assert bool(path_kind)
@@ -3113,7 +3113,7 @@ def test_mcp_update_file_live_branch_delegates_without_local_persistence(
     )
 
     response = json.loads(
-        mcp_server.update_file.fn(repo_path=str(root), file_path=str(target))
+        asyncio.run(mcp_server.update_file.fn(repo_path=str(root), file_path=str(target)))
     )
 
     assert remote_calls == [(str(target), "mcp")]
@@ -3274,7 +3274,7 @@ def test_mcp_update_file_local_persistence_exception_keeps_error_response(
     monkeypatch.setattr(update_file_module, "_persist_live_engine", fail_persist)
 
     response = json.loads(
-        mcp_server.update_file.fn(repo_path=str(root), file_path=str(target))
+        asyncio.run(mcp_server.update_file.fn(repo_path=str(root), file_path=str(target)))
     )
 
     assert response["status"] == "ERROR"
@@ -3915,9 +3915,9 @@ def test_artifact_lookup_ignores_stale_registry_entries(tmp_path, monkeypatch):
     )
 
     result = json.loads(
-        mcp_server.lookup_artifact_by_symbol.fn(
+        asyncio.run(mcp_server.lookup_artifact_by_symbol.fn(
             repo_path=str(tmp_path), symbol_name="target", evidence_limit=1
-        )
+        ))
     )
 
     assert result["match_count"] == 1
@@ -3931,10 +3931,10 @@ def test_artifact_lookup_ignores_stale_registry_entries(tmp_path, monkeypatch):
     }
     assert result["data_source"] == "live_canonical_state"
 
-    full = json.loads(mcp_server.lookup_artifact_by_symbol.fn(
+    full = json.loads(asyncio.run(mcp_server.lookup_artifact_by_symbol.fn(
         repo_path=str(tmp_path), symbol_name="target", evidence_limit=1,
         compact=False, fields=["artifacts"],
-    ))
+    )))
     assert full["artifacts"]["A1/1"]["consumers"] == {
         "items": ["pkg.first"],
         "total": 2,
@@ -4036,9 +4036,9 @@ def test_file_edit_context_decodes_modules_and_marks_unresolved_api(
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine)
 
     result = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(repo), file_path="pkg/module.py", max_items=1, compact=False
-        )
+        ))
     )
 
     assert result["module"] == "pkg.module"
@@ -4075,9 +4075,9 @@ def test_file_edit_context_decodes_modules_and_marks_unresolved_api(
     assert result["tests_covering"]["truncated"] is True
 
     compact = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(repo), file_path="pkg/module.py", max_items=1
-        )
+        ))
     )
     assert compact["consumers"] == {
         "total": 2,
@@ -4104,32 +4104,32 @@ def test_file_edit_context_decodes_modules_and_marks_unresolved_api(
     assert "tests" not in compact["tests_covering"]
 
     projection = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(repo),
             file_path="pkg/module.py",
             max_items=1,
             fields=["risk_score", "consumers"],
-        )
+        ))
     )
     assert set(projection) == {"risk_score", "consumers"}
     assert projection["consumers"] == compact["consumers"]
 
     evidence_projection = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(repo),
             file_path="pkg/module.py",
             max_items=1,
             compact=False,
             fields=["consumers", "tests_covering"],
-        )
+        ))
     )
     assert evidence_projection["consumers"] == result["consumers"]
     assert evidence_projection["tests_covering"] == result["tests_covering"]
 
     invalid = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(repo), file_path="pkg/module.py", fields=["unknown_field"]
-        )
+        ))
     )
     assert invalid["error"] == "Unsupported fields for get_file_edit_context"
     assert invalid["unknown_fields"] == ["unknown_field"]
@@ -4171,9 +4171,9 @@ def test_artifacts_for_module_includes_live_zero_consumer_signature(
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: Engine())
 
     result = json.loads(
-        mcp_server.get_artifacts_for_module.fn(
+        asyncio.run(mcp_server.get_artifacts_for_module.fn(
             repo_path=str(tmp_path), module_name="pkg.module"
-        )
+        ))
     )
 
     assert result["complete_symbol_catalog"] is True
@@ -4225,9 +4225,9 @@ def test_artifacts_for_module_uses_live_state_without_compact_report(
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: Engine())
 
     result = json.loads(
-        mcp_server.get_artifacts_for_module.fn(
+        asyncio.run(mcp_server.get_artifacts_for_module.fn(
             repo_path=str(tmp_path), module_name="pkg.module"
-        )
+        ))
     )
 
     assert result["data_sources"] == ["live_symbol_state"]
@@ -4269,10 +4269,10 @@ def test_artifacts_for_module_bounds_nested_consumers(tmp_path, monkeypatch):
         ),
     )
 
-    result = json.loads(mcp_server.get_artifacts_for_module.fn(
+    result = json.loads(asyncio.run(mcp_server.get_artifacts_for_module.fn(
         repo_path=str(tmp_path), module_name="pkg.module", evidence_limit=1,
         compact=False, fields=["artifacts"],
-    ))
+    )))
 
     consumers = result["artifacts"]["A1/1"]["consumers"]
     assert consumers == {
@@ -4341,9 +4341,9 @@ def test_live_artifact_search_handles_list_based_symbol_state(
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: Engine())
 
     result = json.loads(
-        mcp_server.search_artifacts.fn(
+        asyncio.run(mcp_server.search_artifacts.fn(
             repo_path=str(tmp_path), search_term="target", limit=1
-        )
+        ))
     )
 
     assert result["total_matches"] == 1
@@ -4355,14 +4355,14 @@ def test_live_artifact_search_handles_list_based_symbol_state(
     }
 
     full = json.loads(
-        mcp_server.search_artifacts.fn(
+        asyncio.run(mcp_server.search_artifacts.fn(
             repo_path=str(tmp_path),
             search_term="target",
             limit=1,
             evidence_limit=1,
             compact=False,
             fields=["artifacts"],
-        )
+        ))
     )
     assert full["artifacts"]["pkg.module::target"]["consumers"] == {
         "items": ["tests.test_module"],
@@ -4401,9 +4401,9 @@ def test_live_artifact_search_also_returns_matching_modules(tmp_path, monkeypatc
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: Engine())
 
     result = json.loads(
-        mcp_server.search_artifacts.fn(
+        asyncio.run(mcp_server.search_artifacts.fn(
             repo_path=str(tmp_path), search_term="unique_probe", limit=10
-        )
+        ))
     )
 
     module = result["modules"]["pkg.unique_probe"]
@@ -4422,14 +4422,14 @@ def test_live_artifact_search_also_returns_matching_modules(tmp_path, monkeypatc
     }
 
     full = json.loads(
-        mcp_server.search_artifacts.fn(
+        asyncio.run(mcp_server.search_artifacts.fn(
             repo_path=str(tmp_path),
             search_term="unique_probe",
             limit=10,
             evidence_limit=1,
             compact=False,
             fields=["modules"],
-        )
+        ))
     )
     full_module = full["modules"]["pkg.unique_probe"]
     assert full_module["dependencies_inbound"]["items"] == ["pkg.caller"]
@@ -4475,9 +4475,9 @@ def test_module_context_exposes_new_live_module_before_full_report(
     )
 
     result = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(tmp_path), module_name="pkg.new"
-        )
+        ))
     )
 
     assert result["module"] == "pkg.new"
@@ -4503,7 +4503,7 @@ def test_module_context_exposes_new_live_module_before_full_report(
     }
 
     full = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(tmp_path),
             module_name="pkg.new",
             max_items=1,
@@ -4512,7 +4512,7 @@ def test_module_context_exposes_new_live_module_before_full_report(
                 "dependencies_inbound_who_calls_me",
                 "dependencies_outbound_who_i_call",
             ],
-        )
+        ))
     )
     assert set(full["dependencies_inbound_who_calls_me"]["items"]) == {
         "pkg.caller"
@@ -4529,12 +4529,12 @@ def test_module_context_exposes_new_live_module_before_full_report(
     }
 
     compact_limited = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(tmp_path),
             module_name="pkg.new",
             max_items=1,
             fields=["dependencies_outbound_who_i_call"],
-        )
+        ))
     )
     assert compact_limited["dependencies_outbound_who_i_call"] == {
         "evidence": {"pkg.dependency": ["hard_dependency"]},
@@ -4547,12 +4547,12 @@ def test_module_context_exposes_new_live_module_before_full_report(
     }
 
     compact_zero = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(tmp_path),
             module_name="pkg.new",
             max_items=0,
             fields=["dependencies_outbound_who_i_call"],
-        )
+        ))
     )
     assert compact_zero["dependencies_outbound_who_i_call"] == {
         "evidence": {},
@@ -4565,11 +4565,11 @@ def test_module_context_exposes_new_live_module_before_full_report(
     }
 
     invalid = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(tmp_path),
             module_name="pkg.new",
             fields=["unknown_field"],
-        )
+        ))
     )
     assert invalid["error"] == "Unsupported fields for get_module_context"
     assert invalid["unknown_fields"] == ["unknown_field"]
@@ -4595,13 +4595,13 @@ def test_module_context_compact_max_items_none_caps_evidence_to_three(
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: Engine())
 
     result = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(tmp_path),
             module_name="pkg.mod",
             compact=True,
             max_items=None,
             fields=["dependencies_outbound_who_i_call"],
-        )
+        ))
     )
     assert result["dependencies_outbound_who_i_call"] == {
         "evidence": {
@@ -4650,7 +4650,7 @@ def test_layer_isolation_addresses_nested_dotted_and_path_layers(
     )
 
     result = json.loads(
-        mcp_server.get_layer_isolation.fn(str(tmp_path), query)
+        asyncio.run(mcp_server.get_layer_isolation.fn(str(tmp_path), query))
     )
 
     assert requested == [
@@ -4685,7 +4685,7 @@ def test_layer_isolation_reads_report_from_shared_output_dir(tmp_path, monkeypat
     )
 
     result = json.loads(
-        mcp_server.get_layer_isolation.fn(str(repo), "package")
+        asyncio.run(mcp_server.get_layer_isolation.fn(str(repo), "package"))
     )
 
     assert result["module_count"] == 1
@@ -4702,7 +4702,7 @@ def test_layer_isolation_handles_missing_shared_output_dir(tmp_path, monkeypatch
         lambda: tmp_path / "missing_reports",
     )
 
-    result = mcp_server.get_layer_isolation.fn(str(repo), "package")
+    result = asyncio.run(mcp_server.get_layer_isolation.fn(str(repo), "package"))
 
     assert result == (
         "Error: No layer report found for 'package' and no global summary found."
@@ -4740,13 +4740,13 @@ def standalone(value: int) -> int:
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
 
     preview = json.loads(
-        mcp_server.get_symbol_implementation.fn(
+        asyncio.run(mcp_server.get_symbol_implementation.fn(
             repo_path=str(tmp_path),
             symbol="Service",
             file_paths=["pkg/service.py"],
             mode="preview",
             member_limit=1,
-        )
+        ))
     )
 
     assert preview["status"] == "resolved"
@@ -4758,14 +4758,14 @@ def standalone(value: int) -> int:
     assert preview["source_contract"]["no_partial_symbol_source"] is True
 
     fetched = json.loads(
-        mcp_server.get_symbol_implementation.fn(
+        asyncio.run(mcp_server.get_symbol_implementation.fn(
             repo_path=str(tmp_path),
             symbol="Service",
             file_paths=["pkg/service.py"],
             mode="fetch",
             include=["signature", "docstring", "methods"],
             methods=["save"],
-        )
+        ))
     )
 
     assert fetched["signature"] == "class Service"
@@ -4790,11 +4790,11 @@ def test_symbol_implementation_refuses_ambiguous_source_without_guessing(
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
 
     result = json.loads(
-        mcp_server.get_symbol_implementation.fn(
+        asyncio.run(mcp_server.get_symbol_implementation.fn(
             repo_path=str(tmp_path),
             symbol="same",
             file_paths=["one.py", "two.py"],
-        )
+        ))
     )
 
     assert result["status"] == "ambiguous"
@@ -4810,11 +4810,11 @@ def test_symbol_implementation_uses_contextor_source_reader_for_utf8_bom(
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
 
     result = json.loads(
-        mcp_server.get_symbol_implementation.fn(
+        asyncio.run(mcp_server.get_symbol_implementation.fn(
             repo_path=str(tmp_path),
             symbol="readable",
             file_paths=["bom.py"],
-        )
+        ))
     )
 
     assert result["status"] == "resolved"
@@ -4864,10 +4864,10 @@ def test_project_architecture_and_report_diff_offer_optional_bounds(
         lambda _root: SimpleNamespace(state=state),
     )
 
-    architecture = json.loads(mcp_server.get_project_architecture.fn(
+    architecture = json.loads(asyncio.run(mcp_server.get_project_architecture.fn(
         repo_path=str(tmp_path),
         fields=["summary"],
-    ))
+    )))
     assert architecture["status"] == "partial"
     assert architecture["selected_fields"] == ["summary"]
     assert architecture["reports"]["summary"] == json.loads(
@@ -4876,19 +4876,19 @@ def test_project_architecture_and_report_diff_offer_optional_bounds(
     assert architecture["report_catalog"]["summary"]["available"] is True
     assert architecture["report_catalog"]["structure"]["available"] is False
 
-    diff = json.loads(mcp_server.get_report_diff.fn(
+    diff = json.loads(asyncio.run(mcp_server.get_report_diff.fn(
         repo_path=str(tmp_path), max_items=1, compact=False,
         fields=["report_diff"],
-    ))
+    )))
     layers = diff["report_diff"]["layers"]
     assert list(layers["items"]) == ["a"]
     assert layers["total"] == 2
     assert layers["truncated"] is True
 
-    all_layers = json.loads(mcp_server.get_report_diff.fn(
+    all_layers = json.loads(asyncio.run(mcp_server.get_report_diff.fn(
         repo_path=str(tmp_path), max_items=None, compact=False,
         fields=["report_diff"],
-    ))["report_diff"]["layers"]
+    )))["report_diff"]["layers"]
     assert set(all_layers["items"]) == {"a", "b"}
     assert all_layers["truncated"] is False
 
@@ -4946,9 +4946,9 @@ def test_file_edit_context_missing_module_does_not_open_registry_transaction(
     )
     monkeypatch.setattr(query_helpers, "read_registries", lambda _root: ({}, {}, {}, {}))
 
-    result = mcp_server.get_file_edit_context.fn(
+    result = asyncio.run(mcp_server.get_file_edit_context.fn(
         repo_path=str(repo), file_path="missing.py"
-    )
+    ))
 
     assert "No usable canonical LIVE state" in result
 
@@ -4980,9 +4980,9 @@ def test_artifact_blast_radius_does_not_fallback_to_compact_report(
 
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
 
-    result = mcp_server.get_artifact_blast_radius.fn(
+    result = asyncio.run(mcp_server.get_artifact_blast_radius.fn(
         repo_path=str(tmp_path), artifact_name="target", max_items=0
-    )
+    ))
 
     assert "No usable canonical LIVE state" in result
 
@@ -5024,10 +5024,10 @@ def test_file_edit_context_minimal_mode_and_target_resolution(tmp_path, monkeypa
 
     # 1. Legacy call (mode=None) keeps exact legacy contract
     legacy_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             file_path="pkg/module.py",
-        )
+        ))
     )
     assert "public_api" in legacy_res
     assert "imports" in legacy_res
@@ -5038,11 +5038,11 @@ def test_file_edit_context_minimal_mode_and_target_resolution(tmp_path, monkeypa
 
     # 2. Minimal mode via relative path (fresh topology & cached analytics)
     min_rel = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg/module.py",
             mode="minimal",
-        )
+        ))
     )
     assert min_rel["resolved_as"] == "module"
     assert min_rel["module"] == "pkg.module"
@@ -5062,44 +5062,44 @@ def test_file_edit_context_minimal_mode_and_target_resolution(tmp_path, monkeypa
 
     # 3. Minimal mode via dotted module name
     min_dotted = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module",
             mode="minimal",
-        )
+        ))
     )
     assert min_dotted["module"] == "pkg.module"
     assert min_dotted["resolved_as"] == "module"
 
     # 4. Minimal mode via module ID
     min_id = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="10/1",
             mode="minimal",
-        )
+        ))
     )
     assert min_id["module"] == "pkg.module"
     assert min_id["resolved_as"] == "module"
 
     # 5. Minimal mode via absolute path
     min_abs = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target=str(pkg_file),
             mode="minimal",
-        )
+        ))
     )
     assert min_abs["module"] == "pkg.module"
     assert min_abs["resolved_as"] == "module"
 
     # 6. Artifact input returns structured diagnostic
     art_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module::hello",
             mode="minimal",
-        )
+        ))
     )
     assert art_res["resolved_as"] == "artifact"
     assert art_res["artifact"] == "pkg.module::hello"
@@ -5109,58 +5109,58 @@ def test_file_edit_context_minimal_mode_and_target_resolution(tmp_path, monkeypa
 
     # 7. Conflicting target and file_path returns clear validation error when resolving to different targets
     conflict_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             file_path="pkg/module.py",
             target="consumer.mod",
             mode="minimal",
-        )
+        ))
     )
     assert "error" in conflict_res
     assert "Conflicting" in conflict_res["error"]
 
     # 8. Equivalent target and file_path in different representations do NOT conflict
     equiv_res1 = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             file_path="pkg/module.py",
             target="pkg.module",
             mode="minimal",
-        )
+        ))
     )
     assert equiv_res1.get("resolved_as") == "module"
     assert equiv_res1["module"] == "pkg.module"
 
     equiv_res2 = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             file_path=str(pkg_file),
             target="10/1",
             mode="minimal",
-        )
+        ))
     )
     assert equiv_res2.get("resolved_as") == "module"
     assert equiv_res2["module"] == "pkg.module"
 
     # 9. Unsupported mode is rejected explicitly
     unsupported_mode_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module",
             mode="invalid_unsupported_mode",
-        )
+        ))
     )
     assert "error" in unsupported_mode_res
     assert "Unsupported mode" in unsupported_mode_res["error"]
 
     # 10. Sample bounding and truncation semantics
     bounded_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module",
             mode="minimal",
             max_items=0,
-        )
+        ))
     )
     assert bounded_res["consumers"]["direct_count"] == 1
     assert bounded_res["consumers"]["sample"] == []
@@ -5172,32 +5172,32 @@ def test_file_edit_context_minimal_mode_and_target_resolution(tmp_path, monkeypa
     # 11. Freshness guards on module_risk: deferred -> null, stale -> null, fresh+missing -> null with warning
     engine.state.topology_metrics_state = "deferred"
     deferred_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module",
             mode="minimal",
-        )
+        ))
     )
     assert deferred_res["risk_score"] is None
 
     engine.state.topology_metrics_state = "stale"
     stale_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module",
             mode="minimal",
-        )
+        ))
     )
     assert stale_res["risk_score"] is None
 
     engine.state.topology_metrics_state = "fresh"
     engine.state.topology_analytics = {"module_risk": {}}
     missing_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module",
             mode="minimal",
-        )
+        ))
     )
     assert missing_res["risk_score"] is None
     assert any("Canonical module_risk not computed" in w for w in missing_res["warnings"])
@@ -5205,32 +5205,32 @@ def test_file_edit_context_minimal_mode_and_target_resolution(tmp_path, monkeypa
     # 12. Freshness guards on layer: deferred -> unknown, stale -> unknown, fresh+missing -> unknown with warning
     engine.state.cached_analytics_state = "deferred"
     def_layer_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module",
             mode="minimal",
-        )
+        ))
     )
     assert def_layer_res["layer"] == "unknown"
 
     engine.state.cached_analytics_state = "stale"
     stale_layer_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module",
             mode="minimal",
-        )
+        ))
     )
     assert stale_layer_res["layer"] == "unknown"
 
     engine.state.cached_analytics_state = "fresh"
     engine.state.cached_analytics = {"module_layers": {}}
     missing_layer_res = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root),
             target="pkg.module",
             mode="minimal",
-        )
+        ))
     )
     assert missing_layer_res["layer"] == "unknown"
     assert any("Canonical module_layers entry not found" in w for w in missing_layer_res["warnings"])
@@ -5266,59 +5266,59 @@ def test_module_context_forgiving_input_and_artifact_redirect(tmp_path, monkeypa
 
     # 1. Legacy call via module_name
     legacy_res = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(root),
             module_name="pkg.module",
-        )
+        ))
     )
     assert legacy_res["module"] == "pkg.module"
     assert "metrics" in legacy_res
 
     # 2. Call via module alias
     alias_res = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(root),
             module="pkg.module",
-        )
+        ))
     )
     assert alias_res["module"] == "pkg.module"
 
     # 3. Call via module ID
     id_res = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(root),
             module="10/1",
-        )
+        ))
     )
     assert id_res["module"] == "pkg.module"
 
     # 4. Equivalent module_name and module
     equiv_res = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(root),
             module_name="pkg.module",
             module="10/1",
-        )
+        ))
     )
     assert equiv_res["module"] == "pkg.module"
 
     # 5. Conflicting module_name and module
     conflict_res = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(root),
             module_name="pkg.module",
             module="consumer.mod",
-        )
+        ))
     )
     assert "error" in conflict_res
     assert "Conflicting" in conflict_res["error"]
 
     # 6. Artifact passed to module tool -> structured redirect
     art_redirect = json.loads(
-        mcp_server.get_module_context.fn(
+        asyncio.run(mcp_server.get_module_context.fn(
             repo_path=str(root),
             module="pkg.module::hello",
-        )
+        ))
     )
     assert art_redirect["resolved_as"] == "artifact"
     assert art_redirect["artifact"] == "pkg.module::hello"
@@ -5377,29 +5377,29 @@ def test_artifact_blast_radius_module_aware_diagnostic(tmp_path, monkeypatch):
 
     # 7. Valid artifact unchanged
     valid_res = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.module::hello",
-        )
+        ))
     )
     assert valid_res["artifact"] == "pkg.module::hello"
     assert valid_res["definer"] == "pkg.module"
 
     # 8. Artifact ID unchanged
     id_res = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="A1/1",
-        )
+        ))
     )
     assert id_res["artifact_id"] == "A1/1"
 
     # 9. Module dotted name -> module diagnostic with public-first ranked candidates
     mod_diag = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.module",
-        )
+        ))
     )
     assert mod_diag["resolved_as"] == "module"
     assert mod_diag["module"] == "pkg.module"
@@ -5421,21 +5421,21 @@ def test_artifact_blast_radius_module_aware_diagnostic(tmp_path, monkeypatch):
 
     # 10. Module ID -> module diagnostic with candidates
     mod_id_diag = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="10/1",
-        )
+        ))
     )
     assert mod_id_diag["resolved_as"] == "module"
     assert mod_id_diag["module"] == "pkg.module"
 
     # 11. Bounded artifact candidates
     bounded_diag = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.module",
             max_items=2,
-        )
+        ))
     )
     assert bounded_diag["artifact_candidates"]["total"] == 5
     assert len(bounded_diag["artifact_candidates"]["items"]) == 2
@@ -5446,10 +5446,10 @@ def test_artifact_blast_radius_module_aware_diagnostic(tmp_path, monkeypatch):
     ]
 
     # 12. Truly unknown target -> not found
-    unknown_res = mcp_server.get_artifact_blast_radius.fn(
+    unknown_res = asyncio.run(mcp_server.get_artifact_blast_radius.fn(
         repo_path=str(root),
         artifact_name="nonexistent_completely_unknown",
-    )
+    ))
     assert "not found" in str(unknown_res)
 
 
@@ -5505,11 +5505,11 @@ def test_file_edit_context_live_revision_lifecycle(tmp_path, monkeypatch):
     monkeypatch.setattr(query_helpers, "read_registries", lambda _r: ({"r1.mod": "1/1"}, {"1/1": "r1.mod"}, {}, {}))
 
     res1 = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root1),
             target="r1.mod",
             mode="minimal",
-        )
+        ))
     )
     assert res1["live_revision"] == 366
     assert mcp_runtime._live_engine_revisions[str(root1)] == 366
@@ -5519,22 +5519,22 @@ def test_file_edit_context_live_revision_lifecycle(tmp_path, monkeypatch):
     mcp_runtime._live_engines.clear()
     monkeypatch.setattr(core_live_state, "read_metadata", lambda _c: None)
     res_no_meta = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root1),
             target="r1.mod",
             mode="minimal",
-        )
+        ))
     )
     assert res_no_meta["live_revision"] is None
 
     # 3. Active / newer revision in _live_engine_revisions -> exact newer revision
     mcp_runtime._live_engine_revisions[str(root1)] = 367
     res_active = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root1),
             target="r1.mod",
             mode="minimal",
-        )
+        ))
     )
     assert res_active["live_revision"] == 367
 
@@ -5549,8 +5549,8 @@ def test_file_edit_context_live_revision_lifecycle(tmp_path, monkeypatch):
     mcp_runtime._live_engine_revisions.clear()
     mcp_runtime._live_engines.clear()
 
-    res_r1 = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root1), target="r1.mod", mode="minimal"))
-    res_r2 = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root2), target="r2.mod", mode="minimal"))
+    res_r1 = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root1), target="r1.mod", mode="minimal")))
+    res_r2 = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root2), target="r2.mod", mode="minimal")))
     assert res_r1["live_revision"] == 366
     assert res_r2["live_revision"] == 500
     assert mcp_runtime._live_engine_revisions[str(root1)] == 366
@@ -5567,7 +5567,7 @@ def test_file_edit_context_live_revision_lifecycle(tmp_path, monkeypatch):
     # 7. Legacy get_file_edit_context contract unchanged
     monkeypatch.setattr(core_state_mgr, "load_engine_state", lambda _c, _sid, **_kw: engine1.state)
     mcp_runtime._live_engine_revisions[str(root1)] = 366
-    legacy_res = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root1), file_path="r1/mod.py"))
+    legacy_res = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root1), file_path="r1/mod.py")))
     assert "public_api" in legacy_res
     assert "live_revision" not in legacy_res
 
@@ -5606,19 +5606,19 @@ def test_file_edit_context_default_preserves_package_init_identity(tmp_path, mon
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine)
 
     minimal = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root), file_path="pkg/__init__.py", mode="minimal"
-        )
+        ))
     )
     default = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root), file_path="pkg/__init__.py", mode=None
-        )
+        ))
     )
     ordinary = json.loads(
-        mcp_server.get_file_edit_context.fn(
+        asyncio.run(mcp_server.get_file_edit_context.fn(
             repo_path=str(root), file_path="pkg/example.py", mode=None
-        )
+        ))
     )
 
     assert minimal["module"] == "pkg.__init__"
@@ -5669,7 +5669,7 @@ def test_file_edit_context_layer_guard(monkeypatch, tmp_path):
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root, *, _defer_migration=False: engine_fresh_clean)
 
-    res_clean_ui = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.ui_mod", mode="minimal"))
+    res_clean_ui = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.ui_mod", mode="minimal")))
     assert res_clean_ui["layer_guard"]["available"] is True
     assert res_clean_ui["layer_guard"]["outbound_rules_defined"] is True
     assert "rules_defined" not in res_clean_ui["layer_guard"]
@@ -5682,7 +5682,7 @@ def test_file_edit_context_layer_guard(monkeypatch, tmp_path):
     assert res_clean_ui["layer_guard"]["suggested_next_tool"] == "get_layer_isolation"
 
     # 2. Module without rules defined (adapter)
-    res_clean_core = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.core_mod", mode="minimal"))
+    res_clean_core = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.core_mod", mode="minimal")))
     assert res_clean_core["layer_guard"]["available"] is True
     assert res_clean_core["layer_guard"]["outbound_rules_defined"] is False
     assert "rules_defined" not in res_clean_core["layer_guard"]
@@ -5712,7 +5712,7 @@ def test_file_edit_context_layer_guard(monkeypatch, tmp_path):
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root, *, _defer_migration=False: engine_with_v)
 
     # For pkg.ui_mod (source of 2 violations -> 2 outbound)
-    res_ui_v = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.ui_mod", mode="minimal"))
+    res_ui_v = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.ui_mod", mode="minimal")))
     assert res_ui_v["layer_guard"]["outbound_violation_count"] == 2
     assert res_ui_v["layer_guard"]["inbound_violation_count"] == 0
     assert res_ui_v["layer_guard"]["violations"]["total"] == 2
@@ -5723,7 +5723,7 @@ def test_file_edit_context_layer_guard(monkeypatch, tmp_path):
     assert res_ui_v["layer_guard"]["suggested_next_tool"] == "get_layer_isolation"
 
     # For pkg.cli_mod (target of 1 violation -> 1 inbound)
-    res_cli_v = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.cli_mod", mode="minimal"))
+    res_cli_v = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.cli_mod", mode="minimal")))
     assert res_cli_v["layer_guard"]["outbound_violation_count"] == 0
     assert res_cli_v["layer_guard"]["inbound_violation_count"] == 1
     assert res_cli_v["layer_guard"]["violations"]["total"] == 1
@@ -5748,7 +5748,7 @@ def test_file_edit_context_layer_guard(monkeypatch, tmp_path):
         )
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root, *, _defer_migration=False: engine_inbound_core)
-    res_inbound_core = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.core_mod", mode="minimal"))
+    res_inbound_core = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.core_mod", mode="minimal")))
     assert res_inbound_core["layer_guard"]["outbound_rules_defined"] is False
     assert res_inbound_core["layer_guard"]["outbound_violation_count"] == 0
     assert res_inbound_core["layer_guard"]["inbound_violation_count"] == 1
@@ -5766,7 +5766,7 @@ def test_file_edit_context_layer_guard(monkeypatch, tmp_path):
         )
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root, *, _defer_migration=False: engine_deferred)
-    res_deferred = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.ui_mod", mode="minimal"))
+    res_deferred = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.ui_mod", mode="minimal")))
     assert res_deferred["layer_guard"]["available"] is False
     assert "deferred" in res_deferred["layer_guard"]["reason"]
 
@@ -5782,7 +5782,7 @@ def test_file_edit_context_layer_guard(monkeypatch, tmp_path):
         )
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root, *, _defer_migration=False: engine_stale)
-    res_stale = json.loads(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.ui_mod", mode="minimal"))
+    res_stale = json.loads(asyncio.run(mcp_server.get_file_edit_context.fn(repo_path=str(root), target="pkg.ui_mod", mode="minimal")))
     assert res_stale["layer_guard"]["available"] is False
     assert "stale" in res_stale["layer_guard"]["reason"]
 
@@ -5886,11 +5886,11 @@ def test_artifact_blast_radius_architecture_projection(monkeypatch, tmp_path):
 
     # A. Clean artifact: same-module & same-layer only
     res_clean = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.core::func_clean",
             compact=False,
-        )
+        ))
     )
     arch_clean = res_clean["architecture"]
     assert arch_clean["available"] is True
@@ -5913,11 +5913,11 @@ def test_artifact_blast_radius_architecture_projection(monkeypatch, tmp_path):
 
     # B. Mixed artifact: same-mod, same-layer, cross-layer, test, unknown
     res_mixed = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.core::func_mixed",
             compact=False,
-        )
+        ))
     )
     arch_mixed = res_mixed["architecture"]
     assert arch_mixed["available"] is True
@@ -5943,11 +5943,11 @@ def test_artifact_blast_radius_architecture_projection(monkeypatch, tmp_path):
 
     # C. Test only artifact: test_consumer_count > 0, cross_layer_consumers is False
     res_test_only = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.core::func_test_only",
             compact=False,
-        )
+        ))
     )
     arch_test_only = res_test_only["architecture"]
     assert arch_test_only["same_module_consumer_count"] == 0
@@ -5959,11 +5959,11 @@ def test_artifact_blast_radius_architecture_projection(monkeypatch, tmp_path):
 
     # D. Duplicate consumers in channels -> counted exactly once
     res_dup = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.core::func_duplicate",
             compact=False,
-        )
+        ))
     )
     arch_dup = res_dup["architecture"]
     assert res_dup["consumers"]["total"] == 3  # pkg.core, pkg.cross_ui, tests.test_pkg (deduplicated)
@@ -5997,11 +5997,11 @@ def test_artifact_blast_radius_architecture_projection(monkeypatch, tmp_path):
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine_no_definer_layer)
     res_no_def = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.core::func_mixed",
             compact=False,
-        )
+        ))
     )
     arch_no_def = res_no_def["architecture"]
     assert arch_no_def["available"] is True
@@ -6032,10 +6032,10 @@ def test_artifact_blast_radius_architecture_projection(monkeypatch, tmp_path):
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine_deferred)
     res_def = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.core::func_clean",
-        )
+        ))
     )
     assert res_def["architecture"]["available"] is False
     assert "deferred" in res_def["architecture"]["reason"]
@@ -6139,11 +6139,11 @@ def test_artifact_blast_radius_downstream_module_reachability(monkeypatch, tmp_p
 
     # 1. Zero direct consumers -> downstream total = 0
     res_zero = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.definer::sym_zero",
             compact=False,
-        )
+        ))
     )
     reach_zero = res_zero["downstream_module_reachability"]
     assert reach_zero["available"] is True
@@ -6157,11 +6157,11 @@ def test_artifact_blast_radius_downstream_module_reachability(monkeypatch, tmp_p
     # Downstream = {pkg.downstream_b, pkg.downstream_c, tests.test_downstream, pkg.unclassified_downstream} (total: 4)
     # Definer (pkg.definer) and direct (pkg.direct_a) are EXCLUDED from downstream
     res_chain = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.definer::sym_chain",
             compact=False,
-        )
+        ))
     )
     reach_chain = res_chain["downstream_module_reachability"]
     assert reach_chain["available"] is True
@@ -6191,11 +6191,11 @@ def test_artifact_blast_radius_downstream_module_reachability(monkeypatch, tmp_p
     # Reverse reachability from pkg.definer reaches direct_a, downstream_b, downstream_c, test_downstream, unclassified_downstream
     # Downstream excludes pkg.definer -> total downstream = 5
     res_self = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.definer::sym_self",
             compact=False,
-        )
+        ))
     )
     reach_self = res_self["downstream_module_reachability"]
     assert reach_self["available"] is True
@@ -6216,11 +6216,11 @@ def test_artifact_blast_radius_downstream_module_reachability(monkeypatch, tmp_p
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine_stale)
     res_stale = json.loads(
-        mcp_server.get_artifact_blast_radius.fn(
+        asyncio.run(mcp_server.get_artifact_blast_radius.fn(
             repo_path=str(root),
             artifact_name="pkg.definer::sym_chain",
             compact=False,
-        )
+        ))
     )
     reach_stale = res_stale["downstream_module_reachability"]
     assert reach_stale["available"] is True
@@ -6306,7 +6306,7 @@ def test_module_context_topology_provenance_and_freshness(monkeypatch, tmp_path)
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine_fresh)
 
     # For pkg.mod_a: LIVE topology metrics override saved report
-    res_a = json.loads(mcp_server.get_module_context.fn(repo_path=str(root), module_name="pkg.mod_a"))
+    res_a = json.loads(asyncio.run(mcp_server.get_module_context.fn(repo_path=str(root), module_name="pkg.mod_a")))
     metrics_a = res_a["metrics"]
     assert metrics_a["fan_in"] == 1
     assert metrics_a["fan_out"] == 1
@@ -6321,7 +6321,7 @@ def test_module_context_topology_provenance_and_freshness(monkeypatch, tmp_path)
     assert res_a["degree_metrics_source"] == "live_canonical_graph"
 
     # For pkg.mod_c: Fresh state, but mod_c has no entries in topology_analytics -> NO 0.0 fake default
-    res_c = json.loads(mcp_server.get_module_context.fn(repo_path=str(root), module_name="pkg.mod_c"))
+    res_c = json.loads(asyncio.run(mcp_server.get_module_context.fn(repo_path=str(root), module_name="pkg.mod_c")))
     metrics_c = res_c["metrics"]
     assert metrics_c["fan_in"] == 0
     assert metrics_c["fan_out"] == 1
@@ -6343,7 +6343,7 @@ def test_module_context_topology_provenance_and_freshness(monkeypatch, tmp_path)
         )
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine_stale)
-    res_stale = json.loads(mcp_server.get_module_context.fn(repo_path=str(root), module_name="pkg.mod_a"))
+    res_stale = json.loads(asyncio.run(mcp_server.get_module_context.fn(repo_path=str(root), module_name="pkg.mod_a")))
     metrics_stale = res_stale["metrics"]
     assert metrics_stale["fan_in"] == 1
     assert metrics_stale["fan_out"] == 1
@@ -6366,7 +6366,7 @@ def test_module_context_topology_provenance_and_freshness(monkeypatch, tmp_path)
         )
     )
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine_deferred)
-    res_def = json.loads(mcp_server.get_module_context.fn(repo_path=str(root), module_name="pkg.mod_a"))
+    res_def = json.loads(asyncio.run(mcp_server.get_module_context.fn(repo_path=str(root), module_name="pkg.mod_a")))
     metrics_def = res_def["metrics"]
     assert metrics_def["fan_in"] == 1
     assert metrics_def["fan_out"] == 1
@@ -6376,9 +6376,9 @@ def test_module_context_topology_provenance_and_freshness(monkeypatch, tmp_path)
 
     # 4. Engine absent -> fail closed without report fallback.
     monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
-    res_report = mcp_server.get_module_context.fn(
+    res_report = asyncio.run(mcp_server.get_module_context.fn(
         repo_path=str(root), module_name="pkg.mod_a"
-    )
+    ))
     assert "No usable canonical LIVE state" in res_report
```

