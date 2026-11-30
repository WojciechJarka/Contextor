# A09-I2 — DIRECT_EVIDENCE

## Wynik

- `contextor/mcp/tools/update_file.py:491–551`: zadeklarowano `_UpdateFileResult(TypedDict)` jako źródło nazw pól odpowiedzi sukcesu. Po sprawdzeniu `target_file.relative_to(root)` nieobsługiwane `fields` są odrzucane przed `get_or_init_engine`. Dla poprawnych nazw projekcja jest wykonywana po aktualizacji; poprawne, warunkowo nieobecne pola są pomijane.
- `contextor/mcp/tools/update_file.py:625–660`: odpowiedź sukcesu ma adnotację `_UpdateFileResult`; skład słownika, wyznaczanie `runtime_state`, `runtime_warning`, `delta` i końcowy zwrot bez projekcji nie uległy zmianie. `NO_SESSION` i `ERROR` nadal omijają projekcję.
- `tests/test_mcp_regressions.py`: test nieznanego pola zabrania inicjalizacji engine i sprawdza pełną odpowiedź błędu; istniejący test projekcji sprawdza najpierw brak wymaganego restartu oraz brak obu pól runtime w pełnej odpowiedzi, potem żąda ich obok dwóch obecnych pól i sprawdza pominięcie.
- `contextor/mcp/docs/update_file.json`: opisuje walidację nazw przed inicjalizacją/mutacją, pomijanie nieobecnych pól i brak projekcji odpowiedzi `NO_SESSION`/`ERROR`.

## Testy i kontrole

- `.\.venv\Scripts\python.exe -m pytest tests/test_mcp_regressions.py tests/mcp/tools/test_status_live_update_contracts.py tests/mcp/tools/test_compact_evidence_contract.py tests/test_repository_scope_guards.py -q`: **150 passed, 2 warnings (29.03 s)**. Ostrzeżenia: AuthlibDeprecationWarning z zależności.
- `.\.venv\Scripts\python.exe -m json.tool contextor/mcp/docs/update_file.json`: exit 0.
- `git diff --check`: exit 0; wyłącznie ostrzeżenia o przyszłej konwersji LF→CRLF.
- Nie wykonywano kontroli freshness, restartu ani FULL scan. Zmiana kodu MCP wymaga osobnego reloadu runtime przed certyfikacją działania załadowanego serwera.

## Ograniczenia

- `_UpdateFileResult` służy jako źródło nazw pól w runtime. Adnotacja przy początkowym przypisaniu słownika występuje przed dopisaniem obowiązkowego `runtime_restart_required`; jest on dodawany na każdej zwykłej ścieżce sukcesu przed projekcją. Statyczny checker może osobno sygnalizować tę chwilową niepełność; nie uruchamiano checkera, bo nie był wymagany.
- Wcześniejsze niezwiązane modyfikacje w tych samych plikach pozostają w workspace. Poniżej przedstawiono pełne diffy **bieżącej korekty A09-I2**, bez przypisywania wcześniejszych zmian do tego zadania.

## FILES_CHANGED

- `contextor/mcp/tools/update_file.py`
- `contextor/mcp/docs/update_file.json`
- `tests/test_mcp_regressions.py`

## FULL_DIFFS bieżącej korekty

```diff
diff --git a/contextor/mcp/tools/update_file.py b/contextor/mcp/tools/update_file.py
--- a/contextor/mcp/tools/update_file.py
+++ b/contextor/mcp/tools/update_file.py
@@
 import copy
 from pathlib import Path
+from typing import NotRequired, TypedDict
@@
+class _UpdateFileResult(TypedDict):
+    status: str
+    file_path: str
+    graph_state: str
+    dependencies_state: str
+    blast_radius_state: str
+    local_metrics_state: str
+    global_metrics_state: str
+    artifact_consumption_state: str
+    affected_modules: dict
+    live_state_persisted: bool
+    semantic_diff: dict
+    runtime_restart_required: bool
+    runtime_state: NotRequired[str]
+    runtime_warning: NotRequired[str]
+    delta: NotRequired[dict]
+
+
 def update_file(
@@
     except ValueError as exc:
         return json.dumps(
             {
                 "status": "ERROR",
                 "file_path": str(target_file),
                 "error": str(exc),
             },
             indent=2,
         )

+    if fields is not None:
+        allowed_fields = set(_UpdateFileResult.__annotations__)
+        unknown_fields = sorted(set(fields) - allowed_fields)
+
+        if unknown_fields:
+            return json.dumps(
+                {
+                    "error": "Unsupported fields for update_file",
+                    "unknown_fields": unknown_fields,
+                    "allowed_fields": sorted(allowed_fields),
+                },
+                indent=2,
+            )
+
     engine = mcp_runtime.get_or_init_engine(root)
@@
-        result = {
+        result: _UpdateFileResult = {
@@
         if fields is not None:
-            allowed_fields = set(result)
-            unknown_fields = sorted(set(fields) - allowed_fields)
-            if unknown_fields:
-                return json.dumps(
-                    {
-                        "error": "Unsupported fields for update_file",
-                        "unknown_fields": unknown_fields,
-                        "allowed_fields": sorted(allowed_fields),
-                    },
-                    indent=2,
-                )
-            result = {field: result[field] for field in fields}
+            return json.dumps(
+                {
+                    field: result[field]
+                    for field in fields
+                    if field in result
+                },
+                indent=2,
+            )
         return json.dumps(result, indent=2)
diff --git a/contextor/mcp/docs/update_file.json b/contextor/mcp/docs/update_file.json
--- a/contextor/mcp/docs/update_file.json
+++ b/contextor/mcp/docs/update_file.json
@@
-    "Semantic-diff and affected-modules collections always expose ``total`` and\n``truncated``. The default compact response omits ``items``; set\n``compact=False`` for bounded symbol/signature/affected-module evidence.\n``max_items`` is the per-collection limit; pass ``None`` to return all\nrequested evidence without truncation. ``fields`` projects top-level\nresponse keys after compact shaping. Stable fields include ``status``,\n``file_path``, graph/metrics state fields, ``affected_modules`` (containing\nthe module-level reverse blast radius when ``blast_radius_state == \"fresh\"``),\n``live_state_persisted``, ``semantic_diff`` and\n``runtime_restart_required``; ``delta`` and runtime warning fields are\nconditional. Invalid projections return the current allowlist."
+    "Semantic-diff and affected-modules collections always expose ``total`` and\n``truncated``. The default compact response omits ``items``; set\n``compact=False`` for bounded symbol/signature/affected-module evidence.\n``max_items`` is the per-collection limit; pass ``None`` to return all\nrequested evidence without truncation. ``fields`` projects top-level\nresponse keys after compact shaping. Stable fields include ``status``,\n``file_path``, graph/metrics state fields, ``affected_modules`` (containing\nthe module-level reverse blast radius when ``blast_radius_state == \"fresh\"``),\n``live_state_persisted``, ``semantic_diff`` and\n``runtime_restart_required``. Top-level field names are validated against the declared response schema before engine initialization or update execution. Unsupported field names are rejected without performing an update. Requested supported fields that are absent from a particular response are omitted. Optional delta and runtime warning fields remain conditional. NO_SESSION and execution ERROR responses are not projected."
diff --git a/tests/test_mcp_regressions.py b/tests/test_mcp_regressions.py
--- a/tests/test_mcp_regressions.py
+++ b/tests/test_mcp_regressions.py
@@
+def test_mcp_update_file_rejects_unknown_fields_before_initialization(
+    tmp_path, monkeypatch
+):
+    from contextor.mcp.tools.update_file import (
+        _UpdateFileResult,
+        update_file,
+    )
+
+    root = tmp_path / "repo"
+    root.mkdir()
+
+    target = root / "module.py"
+    target.write_text("value = 1\n", encoding="utf-8")
+
+    def unexpected_initialization(*args, **kwargs):
+        pytest.fail(
+            "Invalid projection must be rejected before "
+            "engine initialization."
+        )
+
+    monkeypatch.setattr(
+        mcp_runtime,
+        "get_or_init_engine",
+        unexpected_initialization,
+    )
+
+    unsupported = "unsupported_test_field"
+
+    result = json.loads(
+        update_file(
+            str(root),
+            str(target),
+            fields=["status", unsupported],
+        )
+    )
+
+    assert result == {
+        "error": "Unsupported fields for update_file",
+        "unknown_fields": [unsupported],
+        "allowed_fields": sorted(
+            _UpdateFileResult.__annotations__
+        ),
+    }
+
+
 def test_update_file_marks_running_mcp_server_as_requiring_restart(tmp_path, monkeypatch):
@@
     assert full["affected_modules"] == {
         "total": 3,
         "truncated": True,
         "items": ["consumer_a", "consumer_b"],
     }
+    assert full["runtime_restart_required"] is False
+    assert "runtime_state" not in full
+    assert "runtime_warning" not in full

     filtered = json.loads(
         mcp_server.update_file.fn(
             repo_path=str(tmp_path),
             file_path=str(target),
-            fields=["status", "affected_modules"],
+            fields=[
+                "status",
+                "affected_modules",
+                "runtime_state",
+                "runtime_warning",
+            ],
         )
     )
     assert set(filtered.keys()) == {"status", "affected_modules"}
```
