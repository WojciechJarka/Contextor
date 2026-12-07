# A-FINAL-F1-I1

## IMPLEMENTATION

W sześciu wskazanych miejscach testy wywołują zarejestrowane narzędzie asynchroniczne przez `asyncio.run(get_module_context.fn(...))`. Do trzech sekcji importów dodano `asyncio`. Argumenty wywołań i `json.loads` zachowano.

## TESTS_COLLECTED

48 (w trzech wskazanych plikach).

## TESTS_PASSED

48. Polecenie: `.venv/Scripts/python.exe -X tracemalloc=10 -m pytest tests/test_cached_facts_live_analytics.py tests/test_persistent_topology_provenance.py tests/test_topology_bootstrap_and_consumer_truth.py -W error::RuntimeWarning -W error::pytest.PytestUnraisableExceptionWarning -q`

## TESTS_FAILED

0.

## TESTS_SKIPPED

0.

## WARNINGS

2 ostrzeżenia zależności: `AuthlibDeprecationWarning` z `.venv/Lib/site-packages/fastmcp/server/auth/providers/jwt.py:10` dotyczące `authlib.jose`; `AuthlibDeprecationWarning` z `.venv/Lib/site-packages/authlib/integrations/httpx_client/assertion_client.py:5` dotyczące modułu `httpx`. Brak `RuntimeWarning` i `PytestUnraisableExceptionWarning`. Wynik: `48 passed, 2 warnings in 189.67s`, exit code 0.

## FAILURE_EVIDENCE

NONE.

## ASSERTIONS_PRESERVED

Pełny diff poniżej nie zmienia asercji, parametryzacji, fixture, mocków ani zakresów `patch.dict`. Zachowano import zarejestrowanego narzędzia MCP.

## PRODUCTION_CODE_UNCHANGED

Tak. `git status --short` wykazał wyłącznie trzy zmienione pliki testowe oraz `walkthrough.md`.

## DIFF_CHECK

`git diff --check`: exit code 0. Git wypisał informacyjne ostrzeżenia o przyszłej konwersji LF do CRLF dla trzech plików testowych i `walkthrough.md`.

## FILES_CHANGED

- `tests/test_cached_facts_live_analytics.py`
- `tests/test_persistent_topology_provenance.py`
- `tests/test_topology_bootstrap_and_consumer_truth.py`

`walkthrough.md` jest wyłącznie raportem.

## EXACT_DIFFS

ACTUAL_DIFF / FULL_DIFF, bez skrótów. Symbol `␠` oznacza pojedynczą końcową spację w oryginalnym wyjściu `git diff`; jego zamiana na spację odtwarza bajtowo treść linii:

```diff
diff --git a/tests/test_cached_facts_live_analytics.py b/tests/test_cached_facts_live_analytics.py
index bfa2382..fce61f6 100644
--- a/tests/test_cached_facts_live_analytics.py
+++ b/tests/test_cached_facts_live_analytics.py
@@ -8,6 +8,7 @@ minimal invalidation on pure body edits, certainty/completeness freshness preser
 and zero-call execution minimality for pure implementation-body changes.
 """
␠
+import asyncio
 from pathlib import Path
 from copy import deepcopy
 from unittest.mock import patch, MagicMock
@@ -347,8 +348,11 @@ def test_snapshot_lifecycle_and_consumer_projection(tmp_path):
     root_resolved = Path(tmp_path).expanduser().resolve()
     _live_engines[str(root_resolved)] = engine
␠
-    fn = getattr(get_module_context, "fn", get_module_context)
-    res_raw = fn(str(tmp_path), "contextor.core.analysis.mod", compact=True)
+    res_raw = asyncio.run(
+        get_module_context.fn(
+            str(tmp_path), "contextor.core.analysis.mod", compact=True
+        )
+    )
     res = json.loads(res_raw)
     assert res["metrics"]["layer"] == engine.state.cached_analytics["module_layers"]["contextor.core.analysis.mod"]
     assert res["metrics"]["visibility"] == engine.state.cached_analytics["visibility"]["contextor.core.analysis.mod"]
@@ -480,9 +484,12 @@ def test_explicit_none_cached_marker_snapshot_hydration_and_public_projection(tm
     )
     assert hydrated.state.cached_analytics_state == "deferred"
     assert hydrated.state.cached_analytics["module_layers"][module_name] == "obsolete_layer"
-    fn = getattr(get_module_context, "fn", get_module_context)
     with patch.dict(_live_engines, {str(repo.resolve()): hydrated}):
-        projected = json.loads(fn(str(repo), module_name, compact=True))
+        projected = json.loads(
+            asyncio.run(
+                get_module_context.fn(str(repo), module_name, compact=True)
+            )
+        )
     assert projected["metrics"].get("layer") != "obsolete_layer"
␠
␠
@@ -718,9 +725,12 @@ def test_isolated_snapshot_hydration_does_not_publish_visibility_from_untrusted_
␠
     assert hydrated.state.cached_analytics_state == "stale"
     assert hydrated.state.cached_analytics == {}
-    fn = getattr(get_module_context, "fn", get_module_context)
     with patch.dict(_live_engines, {str(repo.resolve()): hydrated}):
-        projected = json.loads(fn(str(repo), definer, compact=True))
+        projected = json.loads(
+            asyncio.run(
+                get_module_context.fn(str(repo), definer, compact=True)
+            )
+        )
     assert projected["metrics"].get("visibility") != "public"
␠
␠
diff --git a/tests/test_persistent_topology_provenance.py b/tests/test_persistent_topology_provenance.py
index 550bda3..ff30e30 100644
--- a/tests/test_persistent_topology_provenance.py
+++ b/tests/test_persistent_topology_provenance.py
@@ -6,6 +6,7 @@ Proves persistent provenance across snapshot save/reload, stale non-empty guard,
 fresh snapshot preservation, legacy snapshot reconstruction, and consumer guard.
 """
␠
+import asyncio
 from pathlib import Path
 from unittest.mock import patch
 import copy
@@ -100,8 +101,9 @@ def test_stale_non_empty_snapshot_restart_and_consumer_guard(tmp_path):
     root_resolved = Path(tmp_path).expanduser().resolve()
     _live_engines[str(root_resolved)] = engine
␠
-    fn = getattr(get_module_context, "fn", get_module_context)
-    res_raw = fn(str(tmp_path), "app.main", compact=True)
+    res_raw = asyncio.run(
+        get_module_context.fn(str(tmp_path), "app.main", compact=True)
+    )
     res = json.loads(res_raw)
␠
     # Consumer guard: must NOT claim live_canonical_graph when stale
@@ -150,8 +152,9 @@ def test_fresh_snapshot_restart_preservation(tmp_path):
     root_resolved = Path(tmp_path).expanduser().resolve()
     _live_engines[str(root_resolved)] = engine
␠
-    fn = getattr(get_module_context, "fn", get_module_context)
-    res_raw = fn(str(tmp_path), "app.main", compact=True)
+    res_raw = asyncio.run(
+        get_module_context.fn(str(tmp_path), "app.main", compact=True)
+    )
     res = json.loads(res_raw)
     assert res["metrics_source"] == "live_canonical_topology"
     assert res["metrics"]["pagerank"] == topo["pagerank"]["app.main"]
diff --git a/tests/test_topology_bootstrap_and_consumer_truth.py b/tests/test_topology_bootstrap_and_consumer_truth.py
index 5496518..ee2346e 100644
--- a/tests/test_topology_bootstrap_and_consumer_truth.py
+++ b/tests/test_topology_bootstrap_and_consumer_truth.py
@@ -6,6 +6,7 @@ Proves bootstrap materialization, clean-start oracle parity, snapshot restart,
 pure-RAM reconstruction, get_module_context live projection, and restart preservation.
 """
␠
+import asyncio
 from pathlib import Path
 from unittest.mock import patch
 import copy
@@ -240,8 +241,9 @@ def test_consumer_get_module_context_live_projection(tmp_path):
␠
␠
     # Call get_module_context
-    fn = getattr(get_module_context, "fn", get_module_context)
-    res_raw = fn(str(tmp_path), "app.main", compact=True)
+    res_raw = asyncio.run(
+        get_module_context.fn(str(tmp_path), "app.main", compact=True)
+    )
     res = json.loads(res_raw)
```
