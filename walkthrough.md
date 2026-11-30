# A01–A03-I1 — implementacja i kontrola

## DIRECT_EVIDENCE / audyt semantyczny

Źródło `contextor/mcp/analysis_jobs.py` przed zmianą miało procesowe `_analysis_tasks` i `_analysis_jobs_by_repo`, zapis queued przed rejestracją oraz brak cleanup przy wyjątku `Thread.start()` (anchory przed zmianą: 20–21, 462–504). Trzy publiczne narzędzia kanonizują root przez `Path(...).expanduser().resolve()`; single-file kanonizuje też target, layer przekazuje `root / layer_name`. Facade `_analysis_filters` dopiero w workerze przetwarza wykluczenia (`contextor/core/api/facade.py:193-238`). Zatem przyjęta w tym etapie tożsamość oznacza równość wartości *przekazanych do startera*, nie dowolną semantyczną równoważność ścieżek czy zbioru wykluczeń. Kolejność i duplikaty są zachowane; `None` i `[]` sprowadzają się do pustej krotki. Kontrprzykład: `["a", "b"]` i `["b", "a"]` mogą dać ten sam zestaw filtrów, lecz świadomie nie są tu używane do reuse. To konserwatywna odmowa, a nie deklaracja nierównoważności skutku analizy. W tym zakresie nie ma wyjątku specyficznego dla nazw Contextora ani uzależnienia od zielonego wyniku diagnostyki.

Contextor MCP po zmianie: `get_symbol_implementation` dla `contextor.mcp.analysis_jobs::_start_analysis_job` zwrócił kompletną implementację, `workspace_sync=verified`, canonical revision 14, linie 464–555. `search_artifacts(_analysis_requests)` znalazł nowy global w tym module, revision 14; repo-wide `workspace_sync=unverified`. Wcześniejsze discovery MCP ustaliło trzech bezpośrednich konsumentów startera: `analyze_project`, `analyze_layer`, `analyze_single_file`. To nie dowodzi, że działający proces serwera załadował zmieniony kod.

## Zmiana i kontrakt

`_analysis_requests` zapamiętuje niezmienną krotkę parametrów pod job ID; odczyt/zapis/usunięcie są pod istniejącym `_analysis_job_lock`. Żywy worker umożliwia reuse tylko przy zgodności tej krotki i pełnej kontroli trwałego rekordu; inne lub nieczytelne żądanie zwraca `rejected`, `reason=another_analysis_active`, `active_job_id`. Dane wejściowe wykluczeń są zamrażane przed zamkiem i osobna lista trafia do workera. Początkowy zapis queued pozostaje przed uruchomieniem. Wyjątek startu usuwa trzy wpisy, próbuje utrwalić `failed` i propaguje pierwotny wyjątek. Cleanup końcowy usuwa także `_analysis_requests`; warunek własności repo-map pozostał ten sam. Cztery JSON docs opisują te granice. Publiczne sygnatury bez zmian.

## Testy / wyniki

Uruchomiono wyłącznie `tests/mcp/tools/test_analysis_status_concurrency.py` i `tests/mcp/tools/test_analysis_trigger_docs.py`: **80 passed, 2 third-party deprecation warnings**, exit 0. Nowe przypadki obejmują identyczność i reuse, różnice operation/target/kolejności i duplikatów exclusions, `None`/`[]`, brak/niespójność rekordu, błędy startu i obu zapisów, mutację wejściowej listy, cleanup po workerze. Worker w testach jest sterowany `threading.Event`; timeout jest wyłącznie granicą oczekiwania. `git diff --check` bez błędów (ostrzeżenia CRLF od Git). Pełnego suite, FULL scan i restartu nie wykonano.

## Ograniczenia i następny etap

**DIRECT_EVIDENCE:** aktualny source, testy, JSON docs, MCP revision 14. **CODE_PATH_PROVED:** ścieżki rejestracji/cleanup pod zamkiem. **CONTRACT_PROVED:** asercje nowych i istniejących focused testów oraz docs. **INFERENCE:** równoważność wyniku analizy dla różnych reprezentacji wykluczeń nie jest ustalana przez tożsamość żądania. **UNKNOWN:** przyjęcie zmienionego modułu przez już działający serwer MCP; trzeba sprawdzić po jego manualnym reloadzie. Wyjątek `Thread.start()` jest testowany przez kontrolowane podniesienie przed startem; nie dowodzi zachowania niestandardowej implementacji, która uruchamia wątek i dopiero potem rzuca.

`FILES_CHANGED` (poza samym walkthrough.md):

- `contextor/mcp/analysis_jobs.py`
- `contextor/mcp/docs/analyze_project.json`
- `contextor/mcp/docs/analyze_layer.json`
- `contextor/mcp/docs/analyze_single_file.json`
- `contextor/mcp/docs/get_analysis_status.json`
- `tests/mcp/tools/test_analysis_status_concurrency.py`
- `tests/mcp/tools/test_analysis_trigger_docs.py`

## ACTUAL_DIFF / FULL_DIFFS

```diff
diff --git a/contextor/mcp/analysis_jobs.py b/contextor/mcp/analysis_jobs.py
index 2113b32..5bbb002 100644
--- a/contextor/mcp/analysis_jobs.py
+++ b/contextor/mcp/analysis_jobs.py
@@ -19,6 +19,7 @@ _analysis_lock = threading.Lock()
 _analysis_job_lock = threading.RLock()
 _analysis_tasks: dict[str, threading.Thread] = {}
 _analysis_jobs_by_repo: dict[str, str] = {}
+_analysis_requests: dict[str, tuple[str, Path | None, tuple[str, ...]]] = {}
 _analysis_shutdown_event = threading.Event()
 _ANALYSIS_JOB_REPLACE_ATTEMPTS = 4
 _ANALYSIS_JOB_REPLACE_RETRY_SECONDS = 0.05
@@ -455,6 +456,7 @@ async def _execute_analysis_job(
     finally:
         with _analysis_job_lock:
             _analysis_tasks.pop(str(job["job_id"]), None)
+            _analysis_requests.pop(str(job["job_id"]), None)
             if _analysis_jobs_by_repo.get(str(root)) == job["job_id"]:
                 _analysis_jobs_by_repo.pop(str(root), None)
 
@@ -465,19 +467,41 @@ def _start_analysis_job(
     target: Path | None = None,
     exclude_paths: list[str] | None = None,
 ) -> dict:
+    request_excludes = tuple(exclude_paths or ())
+    request_identity = (operation, target, request_excludes)
     repo_key = str(root)
     with _analysis_job_lock:
         active_id = _analysis_jobs_by_repo.get(repo_key)
         active_task = _analysis_tasks.get(active_id) if active_id else None
         if active_id and active_task is not None and active_task.is_alive():
-            existing = _read_analysis_job(root, active_id)
-            if existing is not None:
-                return _public_job(existing, reused=True)
+            if _analysis_requests.get(active_id) == request_identity:
+                existing = _read_analysis_job(root, active_id)
+                if (
+                    isinstance(existing, dict)
+                    and existing.get("job_id") == active_id
+                    and existing.get("repo_path") == repo_key
+                    and existing.get("operation") == operation
+                    and existing.get("target") == (
+                        str(target) if target is not None else None
+                    )
+                    and existing.get("exclude_paths") == list(request_excludes)
+                ):
+                    return _public_job(existing, reused=True)
+            return {
+                "status": "rejected",
+                "reason": "another_analysis_active",
+                "active_job_id": active_id,
+                "reused": False,
+                "message": (
+                    "An analysis is already active for this repository. "
+                    "Use get_analysis_status with active_job_id."
+                ),
+            }
         job_id = uuid4().hex
         job = {
             "job_id": job_id, "operation": operation, "repo_path": repo_key,
             "target": str(target) if target is not None else None,
-            "exclude_paths": list(exclude_paths or []), "status": "queued",
+            "exclude_paths": list(request_excludes), "status": "queued",
             "created_at": _utc_now(), "started_at": None, "completed_at": None,
             "message": "Analysis accepted.", "error": None,
             "live_publish_status": (
@@ -494,11 +518,38 @@ def _start_analysis_job(
         }
         _write_analysis_job(root, job)
         def run_job() -> None:
-            asyncio.run(_execute_analysis_job(root, job, target, exclude_paths))
-        task = threading.Thread(
-            target=run_job, name=f"contextor-analysis-{job_id}", daemon=True
-        )
-        _analysis_jobs_by_repo[repo_key] = job_id
-        _analysis_tasks[job_id] = task
-        task.start()
+            asyncio.run(_execute_analysis_job(root, job, target, list(request_excludes)))
+        try:
+            task = threading.Thread(
+                target=run_job, name=f"contextor-analysis-{job_id}", daemon=True
+            )
+            _analysis_jobs_by_repo[repo_key] = job_id
+            _analysis_tasks[job_id] = task
+            _analysis_requests[job_id] = request_identity
+            task.start()
+        except Exception as exc:
+            _analysis_tasks.pop(job_id, None)
+            _analysis_requests.pop(job_id, None)
+            if _analysis_jobs_by_repo.get(repo_key) == job_id:
+                _analysis_jobs_by_repo.pop(repo_key, None)
+            failed_job = {
+                **job,
+                "status": "failed",
+                "completed_at": _utc_now(),
+                "message": "Analysis could not be started.",
+                "error": f"{type(exc).__name__}: {exc}",
+                "live_publish_status": (
+                    "not_attempted" if operation == "project"
+                    else job["live_publish_status"]
+                ),
+            }
+            try:
+                _write_analysis_job(root, failed_job)
+            except OSError as persistence_exc:
+                _stderr_log(
+                    f"[analysis-job-persistence] phase=start_failed "
+                    f"job_id={job_id} "
+                    f"{type(persistence_exc).__name__}: {persistence_exc}"
+                )
+            raise
         return _public_job(job)
diff --git a/contextor/mcp/docs/analyze_layer.json b/contextor/mcp/docs/analyze_layer.json
index fa3be2f..76c5a38 100644
--- a/contextor/mcp/docs/analyze_layer.json
+++ b/contextor/mcp/docs/analyze_layer.json
@@ -10,7 +10,7 @@
     "exclude_paths (array of strings or null, optional, default null): additional exclusions; null preserves existing default behavior."
   ],
   "behavior": [
-    "1. Starts layer-scoped analysis asynchronously and returns job identity and status immediately.\n2. Progress, status, and results are polled through get_analysis_status.\n3. Only the requested layer scope is analyzed according to existing implementation.\n4. Exclusions are merged with existing configuration for this run only without altering persistent defaults."
+    "1. Starts layer-scoped analysis asynchronously and returns job identity and status immediately.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, status, and results are polled through get_analysis_status.\n4. Exclusions are merged with existing configuration for this run only without altering persistent defaults. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/analyze_project.json b/contextor/mcp/docs/analyze_project.json
index 9fb474a..0250bef 100644
--- a/contextor/mcp/docs/analyze_project.json
+++ b/contextor/mcp/docs/analyze_project.json
@@ -10,7 +10,7 @@
   ],
   "behavior": [
     "After the durable committed snapshot is saved, FULL publication submits the exact state_id and revision to the existing LIVE mutation queue with a deterministic generation idempotency key. The service acknowledges admission before loading the snapshot; its existing mutation worker performs committed-snapshot validation and installation. The analysis job may complete while publication remains pending_verification. The original synchronous publish API remains available to other consumers.",
-    "1. Starts global architectural analysis asynchronously/non-blocking and immediately returns job identity and initial status.\n2. An active queued or running equivalent request may be reused according to existing job-owner semantics.\n3. Progress, completion, and coverage metrics are read through get_analysis_status.\n4. Tool does not require the LLM to poll source files directly.\n5. Initial queued acceptance is durably persisted before the worker starts. After acceptance, running, progress, and terminal job-metadata persistence are best-effort observability updates; failure to persist those updates does not abort an otherwise valid repository analysis."
+    "1. Starts global architectural analysis asynchronously/non-blocking and immediately returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request is rejected with status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, completion, and coverage metrics are read through get_analysis_status.\n4. Tool does not require the LLM to poll source files directly.\n5. Initial queued acceptance is durably persisted before the worker starts. After acceptance, running, progress, and terminal job-metadata persistence are best-effort observability updates; failure to persist those updates does not abort an otherwise valid repository analysis. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/analyze_single_file.json b/contextor/mcp/docs/analyze_single_file.json
index 5a587f6..fc2d0b4 100644
--- a/contextor/mcp/docs/analyze_single_file.json
+++ b/contextor/mcp/docs/analyze_single_file.json
@@ -10,7 +10,7 @@
     "exclude_paths (array of strings or null, optional, default null): additional exclusions; null preserves existing default behavior."
   ],
   "behavior": [
-    "1. Starts deep analysis for a single Python file asynchronously and returns job identity and initial status.\n2. Deep analysis semantics match existing single-file analysis implementation.\n3. Progress, status, and completion are polled through get_analysis_status.\n4. Tool triggers architectural analysis and does not replace bounded implementation retrieval (get_symbol_implementation) or textual search (search_source)."
+    "1. Starts deep analysis for a single Python file asynchronously and returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Deep analysis semantics match existing single-file analysis implementation.\n4. Progress, status, and completion are polled through get_analysis_status.\n5. Tool triggers architectural analysis and does not replace bounded implementation retrieval (get_symbol_implementation) or textual search (search_source). If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/get_analysis_status.json b/contextor/mcp/docs/get_analysis_status.json
index 87f8cce..c3b39b6 100644
--- a/contextor/mcp/docs/get_analysis_status.json
+++ b/contextor/mcp/docs/get_analysis_status.json
@@ -20,12 +20,12 @@
     "Where diagnostics_summary.cycles is exposed, its count is the number of unique normalized DFS back-edge paths after rotational deduplication, not the SCC count, cyclic-module count, cyclic-edge count, runtime failure count, or exhaustive number of simple cycles. The additive soft_dependent_potential_cycles field describes cyclic SCCs in the restricted hard/soft union graph with internal soft-only edges; it does not prove CPython execution. Its count is unavailable rather than zero when graph authority is insufficient. diagnostics_attention_required can include this independent potential-cycle signal."
   ],
   "errors": [
-    "Explicit ``job_id`` bypasses active job ambiguity detection. When ``job_id`` is omitted and multiple active jobs exist, ``status: 'ambiguous_job'`` is returned.\nTerminal states are ``completed``, ``failed`` and ``interrupted``. A job\nleft running by a previous MCP server process is marked ``interrupted``\nrather than remaining permanently ambiguous. A queued/running job owned by the current MCP process is also reconciled to `interrupted` with `error='worker_not_active'` when its in-memory worker is no longer alive. If persistence of the reconciled interrupted state fails, the current call still returns the interrupted state and reports the persistence failure in `message` instead of returning stale queued/running status.",
+    "Explicit ``job_id`` bypasses active job ambiguity detection. When ``job_id`` is omitted and multiple active jobs exist, ``status: 'ambiguous_job'`` is returned.\nTerminal states are ``completed``, ``failed`` and ``interrupted``. A job\nleft running by a previous MCP server process is marked ``interrupted``\nrather than remaining permanently ambiguous. A queued/running job owned by the current MCP process is also reconciled to `interrupted` with `error='worker_not_active'` when its in-memory worker is no longer alive. If persistence of the reconciled interrupted state fails, the current call still returns the interrupted state and reports the persistence failure in `message` instead of returning stale queued/running status. Analyze admission reuses a live job only when operation, target, and the ordered additional exclusion sequence match (null and empty are equivalent); a different request or an unreadable or inconsistent active record returns rejected with reason='another_analysis_active' and active_job_id instead of starting another worker. A worker-start exception rolls back in-memory registration, attempts a failed durable record on a best-effort basis, and propagates the original exception.",
     "A completed global project job includes ``analysis_coverage`` when its\nindexer finished: ``skipped_python_files`` reports files that could not be\nstatically analyzed, their parser/read reason, structured ``line_number``\nand ``column_number`` when parser coordinates exist, and\n``syntax_error_count``.\n``max_skipped_files`` bounds returned entries (default 10); pass ``None``\nfor every skipped file. ``total`` and ``truncated`` make the coverage gap\nexplicit. Layer and single-file jobs do not claim global coverage."
   ],
 
   "usage_notes": [
-    "LLM use: poll this after an analyze tool returns. Do not start another\nanalysis while status is ``queued`` or ``running``; repeated analyze calls\nalready return the same active job ID. Before assuming a completed global\ngraph covers the whole repository, inspect ``analysis_coverage``.\nWhen coverage details exceed 15 KiB, inspect ``_output`` (or ``confirmation_required``)\nand repeat the call with ``allow_large_output=True`` if the complete un-bounded skipped file list is required."
+    "LLM use: poll this after an analyze tool returns. A repeated identical analyze request returns the same active job ID; a different request is rejected while its worker is live. Before assuming a completed global graph covers the whole repository, inspect ``analysis_coverage``.\nWhen coverage details exceed 15 KiB, inspect ``_output`` (or ``confirmation_required``)\nand repeat the call with ``allow_large_output=True`` if the complete un-bounded skipped file list is required."
   ],
   "examples": []
 }
diff --git a/tests/mcp/tools/test_analysis_status_concurrency.py b/tests/mcp/tools/test_analysis_status_concurrency.py
index 8608831..e6e9991 100644
--- a/tests/mcp/tools/test_analysis_status_concurrency.py
+++ b/tests/mcp/tools/test_analysis_status_concurrency.py
@@ -11,6 +11,157 @@ from contextor.mcp import analysis_jobs, documentation
 from contextor.mcp.tools.get_analysis_status import get_analysis_status
 
 
+@pytest.fixture
+def held_analysis_worker(tmp_path, monkeypatch):
+    entered = threading.Event()
+    release = threading.Event()
+    calls = []
+
+    async def worker(operation, root, target, exclude_paths, log=None):
+        calls.append((operation, root, target, exclude_paths))
+        entered.set()
+        assert release.wait(timeout=5)
+        return {}
+
+    monkeypatch.setattr(analysis_jobs, "_run_analysis_worker", worker)
+    yield tmp_path, entered, release, calls
+    release.set()
+    with analysis_jobs._analysis_job_lock:
+        tasks = tuple(analysis_jobs._analysis_tasks.values())
+    for task in tasks:
+        task.join(timeout=5)
+
+
+def test_analysis_admission__identical_request_reuses_one_worker(held_analysis_worker):
+    root, entered, _, calls = held_analysis_worker
+    first = analysis_jobs._start_analysis_job("layer", root, root / "pkg", ["a", "b"])
+    assert entered.wait(timeout=5)
+    second = analysis_jobs._start_analysis_job("layer", root, root / "pkg", ["a", "b"])
+    assert second["reused"] is True
+    assert second["job_id"] == first["job_id"]
+    assert len(calls) == 1
+
+
+@pytest.mark.parametrize(
+    "operation,target,excludes",
+    [
+        ("project", None, ["a", "b"]),
+        ("layer", Path("other"), ["a", "b"]),
+        ("layer", Path("pkg"), ["b", "a"]),
+        ("layer", Path("pkg"), ["a", "b", "b"]),
+    ],
+)
+def test_analysis_admission__different_request_rejected(
+    held_analysis_worker, operation, target, excludes
+):
+    root, entered, _, calls = held_analysis_worker
+    first = analysis_jobs._start_analysis_job("layer", root, root / "pkg", ["a", "b"])
+    assert entered.wait(timeout=5)
+    before = list(analysis_jobs._analysis_job_dir(root).glob("*.json"))
+    result = analysis_jobs._start_analysis_job(
+        operation, root, root / target if target else None, excludes
+    )
+    assert result["status"] == "rejected"
+    assert result["reason"] == "another_analysis_active"
+    assert result["active_job_id"] == first["job_id"]
+    assert result["reused"] is False
+    assert len(calls) == 1
+    assert list(analysis_jobs._analysis_job_dir(root).glob("*.json")) == before
+
+
+def test_analysis_admission__none_and_empty_exclusions_reuse(held_analysis_worker):
+    root, entered, _, calls = held_analysis_worker
+    first = analysis_jobs._start_analysis_job("project", root, exclude_paths=None)
+    assert entered.wait(timeout=5)
+    second = analysis_jobs._start_analysis_job("project", root, exclude_paths=[])
+    assert second["job_id"] == first["job_id"]
+    assert second["reused"] is True
+    assert len(calls) == 1
+
+
+@pytest.mark.parametrize("record", [None, {"job_id": "wrong"}])
+def test_analysis_admission__unreadable_or_inconsistent_active_record_rejected(
+    held_analysis_worker, monkeypatch, record
+):
+    root, entered, _, calls = held_analysis_worker
+    first = analysis_jobs._start_analysis_job("project", root)
+    assert entered.wait(timeout=5)
+    monkeypatch.setattr(analysis_jobs, "_read_analysis_job", lambda *_: record)
+    result = analysis_jobs._start_analysis_job("project", root)
+    assert result["status"] == "rejected"
+    assert result["active_job_id"] == first["job_id"]
+    assert analysis_jobs._analysis_jobs_by_repo[str(root)] == first["job_id"]
+    assert first["job_id"] in analysis_jobs._analysis_tasks
+    assert len(calls) == 1
+    assert len(list(analysis_jobs._analysis_job_dir(root).glob("*.json"))) == 1
+
+
+@pytest.mark.parametrize("failed_write", [False, True])
+def test_analysis_admission__start_failure_rolls_back_and_preserves_exception(
+    tmp_path, monkeypatch, failed_write
+):
+    original_write = analysis_jobs._write_analysis_job
+
+    def write(root, job):
+        if failed_write and job["status"] == "failed":
+            raise OSError("failed write")
+        original_write(root, job)
+
+    def start_failure(self):
+        raise RuntimeError("start failed")
+
+    monkeypatch.setattr(analysis_jobs, "_write_analysis_job", write)
+    monkeypatch.setattr(threading.Thread, "start", start_failure)
+    with pytest.raises(RuntimeError, match="start failed"):
+        analysis_jobs._start_analysis_job("project", tmp_path)
+    assert str(tmp_path) not in analysis_jobs._analysis_jobs_by_repo
+    assert not analysis_jobs._analysis_tasks
+    assert not analysis_jobs._analysis_requests
+    record_path, = analysis_jobs._analysis_job_dir(tmp_path).glob("*.json")
+    record = json.loads(record_path.read_text(encoding="utf-8"))
+    assert record["status"] == ("queued" if failed_write else "failed")
+    if not failed_write:
+        assert record["error"] == "RuntimeError: start failed"
+
+
+def test_analysis_admission__initial_queued_write_failure_starts_nothing(
+    tmp_path, monkeypatch
+):
+    monkeypatch.setattr(
+        analysis_jobs, "_write_analysis_job", lambda *_: (_ for _ in ()).throw(OSError("queued"))
+    )
+    with pytest.raises(OSError, match="queued"):
+        analysis_jobs._start_analysis_job("project", tmp_path)
+    assert not analysis_jobs._analysis_tasks
+    assert not analysis_jobs._analysis_requests
+    assert str(tmp_path) not in analysis_jobs._analysis_jobs_by_repo
+
+
+def test_analysis_admission__input_list_mutation_does_not_change_worker_or_identity(
+    held_analysis_worker
+):
+    root, entered, _, calls = held_analysis_worker
+    excludes = ["a"]
+    first = analysis_jobs._start_analysis_job("project", root, exclude_paths=excludes)
+    excludes.append("b")
+    assert entered.wait(timeout=5)
+    assert calls[0][3] == ["a"]
+    same = analysis_jobs._start_analysis_job("project", root, exclude_paths=["a"])
+    assert same["job_id"] == first["job_id"]
+    assert same["reused"] is True
+
+
+def test_analysis_admission__worker_completion_clears_request_identity(held_analysis_worker):
+    root, entered, release, _ = held_analysis_worker
+    first = analysis_jobs._start_analysis_job("project", root)
+    assert entered.wait(timeout=5)
+    release.set()
+    with analysis_jobs._analysis_job_lock:
+        task = analysis_jobs._analysis_tasks[first["job_id"]]
+    task.join(timeout=5)
+    assert first["job_id"] not in analysis_jobs._analysis_requests
+
+
 def _create_job(
     root: Path,
     job_id_suffix: int,
diff --git a/tests/mcp/tools/test_analysis_trigger_docs.py b/tests/mcp/tools/test_analysis_trigger_docs.py
index 4779cfe..5c5795f 100644
--- a/tests/mcp/tools/test_analysis_trigger_docs.py
+++ b/tests/mcp/tools/test_analysis_trigger_docs.py
@@ -60,3 +60,17 @@ def test_analysis_trigger_docs__job_lifecycle_persistence_semantics_documented()
     assert "worker_not_active" in status_errors
     assert "persistence failure" in status_errors
     assert "stale queued/running status" in status_errors
+
+
+def test_analysis_trigger_docs__admission_and_start_failure_contract():
+    for name in ("analyze_project", "analyze_layer", "analyze_single_file"):
+        behavior = "\n".join(_load_doc(name).get("behavior", []))
+        assert "ordered sequence of additional exclusions" in behavior
+        assert "null and an empty exclusion list" in behavior
+        assert "another_analysis_active" in behavior
+        assert "unreadable or inconsistent active record" in behavior
+        assert "best-effort basis" in behavior
+
+    errors = "\n".join(_load_doc("get_analysis_status").get("errors", []))
+    assert "another_analysis_active" in errors
+    assert "original exception" in errors
```
