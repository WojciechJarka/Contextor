# A09-I2-R1 — DIRECT_EVIDENCE

## Wynik

- `contextor/mcp/tools/update_file.py:615–630`: `runtime_restart_required` jest obliczane bezpośrednio przed konstrukcją `result: _UpdateFileResult` i umieszczone w słowniku po `semantic_diff`. Klucz pozostaje w dotychczasowym miejscu publicznej odpowiedzi.
- Usunięto późniejsze dopisanie tego samego klucza. Warunkowy blok `if runtime_restart_required:` i wszystkie jego instrukcje pozostały bez zmian.
- Nie zmieniono `_UpdateFileResult`, testów ani dokumentacji.

## Wyniki

- `.\.venv\Scripts\python.exe -m pytest tests/test_mcp_regressions.py tests/mcp/tools/test_status_live_update_contracts.py tests/mcp/tools/test_compact_evidence_contract.py -q`: **146 passed, 2 warnings (28.84 s)**. Ostrzeżenia pochodzą z Authlib.
- `git diff --check`: **exit 0**; ostrzeżenie o przyszłej konwersji LF→CRLF pliku `update_file.py`.
- Nie wykonywano kontroli freshness, restartu ani FULL scan. Testy dotyczą kodu na dysku, nie potwierdzają adopcji przez działający proces MCP.

## FILES_CHANGED

- `contextor/mcp/tools/update_file.py`

## FULL_DIFF bieżącej korekty

```diff
diff --git a/contextor/mcp/tools/update_file.py b/contextor/mcp/tools/update_file.py
--- a/contextor/mcp/tools/update_file.py
+++ b/contextor/mcp/tools/update_file.py
@@
         else:
             affected_view = {
                 "total": affected_total,
                 "truncated": affected_truncated,
                 "items": affected_items,
             }
+        runtime_restart_required = _mcp_runtime_restart_required(target_file)
         result: _UpdateFileResult = {
             "status": res.status,
             "file_path": res.file_path,
@@
             "live_state_persisted": live_state_persisted,
             "semantic_diff": _semantic_diff_view(semantic_diff, max_items, compact),
+            "runtime_restart_required": runtime_restart_required,
         }
-        runtime_restart_required = _mcp_runtime_restart_required(target_file)
-        result["runtime_restart_required"] = runtime_restart_required
         if runtime_restart_required:
             result["runtime_state"] = "stale_until_mcp_server_restart"
```
