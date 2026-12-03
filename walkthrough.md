# A14-I1 — eliminacja globalnego wyciszania warnings

## DIRECT_EVIDENCE

Przed patchem dokładne anchory odpowiadały instrukcji: `contextor/mcp_server.py:120,173-174`, `contextor/mcp_worker.py:9,12`. Po usunięciu filtrów `import warnings` nie miał innych konsumentów w tych modułach. Wywołania były modułowe, więc obejmowały import i późniejszą pracę interpretera; wcześniejsze A14-D1 potwierdziło, że domyślny CPython kieruje ostrzeżenia na stderr.

## CODE_PATH_PROVED

Usunięto oba globalne `warnings.filterwarnings("ignore")` wraz z nieużywanymi importami. Nie dodano zamiennika. Test tworzy świeży interpreter osobno dla `contextor.mcp_server` i `contextor.mcp_worker`, ustawia `UserWarning` na `always`, importuje moduł i sprawdza widoczność znacznika na stderr oraz jego brak na stdout.

## CONTRACT_PROVED

Test sprawdza zachowanie polityki procesu po imporcie bez porównywania całej listy `warnings.filters`. Jest niezależny od wewnętrznej reprezentacji filtrów i weryfikuje pozytywny oraz negatywny kanał wyjścia. Nie zmieniono transportów, logowania, executorów ani lifecycle serwera.

## TESTS_EXECUTED

`.venv\Scripts\python.exe -m pytest tests/test_mcp_transport_output.py tests/test_imports.py tests/mcp/test_mcp_dispatch_concurrency.py tests/test_mcp_persistent_http_runner.py tests/test_mcp_shared_backend_server_mode.py tests/test_mcp_child_process_cleanup.py -q`

`rg -n 'warnings\.filterwarnings|warnings\.simplefilter|warnings\.catch_warnings|warnings\.resetwarnings' contextor -g '*.py'`

`git diff --check`

## TESTS_RESULTS

Pytest: `73 passed, 2 warnings in 37.42s`, exit code 0. `rg`: brak trafień, exit code 1 (oczekiwany dla pustego wyniku). `git diff --check`: exit code 0, bez błędów whitespace. Git podał jedynie informacje o przyszłej konwersji LF do CRLF w working copy.

## WARNINGS

Dwa zewnętrzne `AuthlibDeprecationWarning` podczas pytest: `.venv/Lib/site-packages/fastmcp/server/auth/providers/jwt.py:10` (`authlib.jose`) oraz `.venv/Lib/site-packages/authlib/integrations/httpx_client/assertion_client.py:5` (`httpx`). Nie zmieniano bibliotek ani zależności.

## LIMITATIONS

Nie uruchamiano serwera MCP ani pełnego suite. Test bada politykę warnings po imporcie w świeżym interpreterze i rozdzielenie stdout/stderr dla znacznika, nie surową sesję JSON-RPC. Kod serwera MCP zmieniony w repo wymaga restartu uruchomionego procesu, aby nowa wersja została załadowana; restartu nie wykonywano. Nie certyfikowano runtime adoption.

## FILES_CHANGED

- `contextor/mcp_server.py`
- `contextor/mcp_worker.py`
- `tests/test_mcp_transport_output.py`

`walkthrough.md` jest tylko raportem i nie jest liczony jako production/test changed file. Inne istniejące zmiany robocze pozostawiono nietknięte.

## FULL_DIFFS

### `contextor/mcp_server.py`

```diff
diff --git a/contextor/mcp_server.py b/contextor/mcp_server.py
index bfe557e..333ef2d 100644
--- a/contextor/mcp_server.py
+++ b/contextor/mcp_server.py
@@ -117,7 +117,6 @@ import hashlib
 import hmac
 import os
 import sys
-import warnings
 from concurrent.futures import ThreadPoolExecutor
 from contextlib import contextmanager
 from pathlib import Path
@@ -170,9 +169,6 @@ def _ensure_virtual_environment() -> None:
 
 _ensure_virtual_environment()
 
-# Suppress all warnings (like AuthlibDeprecationWarning) to prevent JSON-RPC stream corruption
-warnings.filterwarnings("ignore")
-
 from typing import Any, Callable
 
 import uvicorn
```

### `contextor/mcp_worker.py`

```diff
diff --git a/contextor/mcp_worker.py b/contextor/mcp_worker.py
index d379879..c58cf16 100644
--- a/contextor/mcp_worker.py
+++ b/contextor/mcp_worker.py
@@ -6,11 +6,8 @@ import argparse
 import multiprocessing
 import sys
 import traceback
-import warnings
 from pathlib import Path
 
-warnings.filterwarnings("ignore")
-
 
 def _log(message: str) -> None:
     print(message, file=sys.stderr, flush=True)
```

### `tests/test_mcp_transport_output.py`

```diff
diff --git a/tests/test_mcp_transport_output.py b/tests/test_mcp_transport_output.py
index 001971c..d890590 100644
--- a/tests/test_mcp_transport_output.py
+++ b/tests/test_mcp_transport_output.py
@@ -29,3 +29,41 @@ def test_registered_string_tool_emits_content_without_structured_content():
         assert payload["status"] == "synthetic_ok"
     finally:
         mcp.remove_tool(name)
+
+
+def test_mcp_imports_preserve_warning_policy():
+    import subprocess
+    import sys
+
+    for module_name in (
+        "contextor.mcp_server",
+        "contextor.mcp_worker",
+    ):
+        result = subprocess.run(
+            [
+                sys.executable,
+                "-c",
+                (
+                    "import importlib, warnings, sys\n"
+                    "warnings.simplefilter('always')\n"
+                    "importlib.import_module(sys.argv[1])\n"
+                    "warnings.warn("
+                    "'contextor-warning-policy-probe', "
+                    "UserWarning)\n"
+                ),
+                module_name,
+            ],
+            capture_output=True,
+            text=True,
+            check=True,
+        )
+
+        assert (
+            "contextor-warning-policy-probe"
+            in result.stderr
+        ), module_name
+
+        assert (
+            "contextor-warning-policy-probe"
+            not in result.stdout
+        ), module_name
```
