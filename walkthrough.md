# R01.5-A-I1-R1 — infrastruktura logowania semantycznego

## FINDINGS

CONTRACT_PROVED (izolowany CPython): osłonięte ostrzeżenie nie propaguje wyjątku handlera; short write i wyjątek po zapisaniu prefiksu pozwalają przywrócić poprzedni kompletny wiersz; awaria rollbacku pozwala przenieść plik do .partial, jeśli rename działa. Próba wykonała dokładne funkcje _write_record, _recover_failed_write i _warn_stopped z instrukcji R1 w TemporaryDirectory, bez AppData.

CODE_PATH_PROVED: Dodano niezależny moduł semantic_logging, resolver runtime_logs_dir()/semantic i state_dir()/semantic_logging.json. Logger odczytuje T na początku wywołania, T=0 zwraca None, plik powstaje leniwie przy pierwszym emit. Błędy zwykłych Exception zatrzymują recorder bez propagacji do callerów. FULL/probe są wyciszone przez ContextDecorator; CLI profile_worker ustawia marker procesu. Obecna implementacja get_project_architecture nie jest jeszcze instrumentowana.

## ACTIONS

Zmieniono tylko pliki wymienione niżej. Nie naruszono istniejącego lokalnego audyt.txt. Dopisano odrębne wpisy R01.5-A-I1-R1 do obu rejestrów bez zmiany poprzednich pozycji. Nie commitowano ani nie pushowano source/test/docs.

## TEST_RESULT

`.venv\Scripts\python.exe -m pytest tests/test_semantic_logging.py tests/test_profile_runner.py tests/mcp/tools/test_contextor_profile_analysis.py -q --tb=short`: 34 passed in 57.57s. `git diff --check` przed zapisaniem raportu: exit 0, tylko notyfikacje o konwersji LF/CRLF. Po zapisaniu raportu pełny `git diff --check` flaguje dosłownie skopiowane linie diffu w `walkthrough.md` (spacje i tabulatory będące częścią oryginalnego diffu), nie pliki source/test/docs. Nie uruchomiono pełnego suite, profilera ani produkcyjnego FULL.

## LIMITATIONS

Nie ma fsync, gwarancji kompletności po awarii procesu/nośnika ani gwarancji skutecznego rollbacku/kwarantanny przy niedostępnym storage. .partial nie jest normalnym JSONL. Przyszły reader musi walidować UTF-8, końcowy LF i wszystkie rekordy. Nawet poprawny plik nie dowodzi ukończenia wywołania. Nie testowano jeszcze instrumentacji get_project_architecture, GUI ani runtime adoption. Zmieniony kod backendu wymaga restartu/reloadu MCP przed oceną świeżej wersji. R01, 01.09/G14 i końcowy PASS pozostają otwarte.

## FILES_CHANGED

- `contextor/core/paths.py`
- `contextor/core/semantic_logging.py`
- `contextor/core/analysis/profile_runner.py`
- `contextor/core/analysis/profile_worker.py`
- `contextor/core/profiling/runner.py`
- `tests/test_semantic_logging.py`
- `audyt MCP.txt`
- `refaktoryzacja MCP.md`

## ACTUAL_DIFF / FULL_DIFF

```diff
diff --git a/audyt MCP.txt b/audyt MCP.txt
index 57c833d..4da0ee3 100644
--- a/audyt MCP.txt	
+++ b/audyt MCP.txt	
@@ -3308,3 +3308,15 @@ AUDITOR DECISION:
 Zachować i rozbudować istniejące mechanizmy; nie tworzyć automatycznie trzeciego silnika. W przyszłości zapewnić atomowe pomiary rzeczywistych operacji i modularność per MCP tool przy wspólnej infrastrukturze; inclusive/exclusive timing i korelację współbieżności; rozdzielenie producenta/konsumenta; mierzalny overhead; reprodukowalne benchmarki; pasywny odczyt profili; konfigurowalny zwarty output. Nie optymalizować na podstawie niezweryfikowanej interpretacji overlap. Architektura szczegółowa dopiero w syntezie MCP-01–29; dostosowywać profiler do docelowych mechanizmów refaktoryzowanych narzędzi i kontrolować narzut.
 
 === END MCP-29 ===
+
+=== R01.5-A-I1-R1 — semantyczne logowanie, infrastruktura (2026-12-11) ===
+
+STATUS: focused implementation verified; instrumentacja get_project_architecture, GUI i runtime adoption pozostają otwarte. Nie jest to PASS MCP-01 ani zamknięcie 01.09/G14.
+
+ZAKRES: Dodano osobny resolver logów i ustawienia T, leniwe rekordy JSONL per wywołanie, limit pierwszych T udanych zapisów na punkt oraz wyciszenie podczas obecnych ścieżek profilera. Nie zmieniono publicznego outputu MCP, istniejącego trace, IPC ani canonical state.
+
+DOWODY: Przed implementacją izolowany CPython potwierdził ochronę przed wyjątkiem handlera, rollback bajtowy short write/wyjątku po prefiksie oraz kwarantannę po awarii rollbacku. Po zmianie 34 celowane testy przeszły. Pełny diff i szczegóły w walkthrough.md etapu R01.5-A-I1-R1. T=0 nie alokuje rekorderów ani logów w testowanej ścieżce.
+
+OGRANICZENIA: Bez fsync i gwarancji kompletności po awarii procesu/nośnika; przy nieudanym rollbacku i kwarantannie plik .jsonl może być niekompletny. Ustawienie T=0 nadal wymaga odczytu pliku. Runtime MCP wymaga reloadu przed oceną świeżej wersji. Brak integracji narzędzia i GUI; brak certyfikacji LIVE.
+
+=== END R01.5-A-I1-R1 ===
diff --git a/contextor/core/analysis/profile_runner.py b/contextor/core/analysis/profile_runner.py
index 21c73d9..171f76c 100644
--- a/contextor/core/analysis/profile_runner.py
+++ b/contextor/core/analysis/profile_runner.py
@@ -13,6 +13,8 @@ from contextor.core.runtime_trace import (
     new_trace_operation,
     trace_operation,
 )
+from contextor.core.semantic_logging import suppress_semantic_logging
+@suppress_semantic_logging()
 def run_analysis_profile(
     repo_path: str | Path,
     *,
diff --git a/contextor/core/analysis/profile_worker.py b/contextor/core/analysis/profile_worker.py
index d2c96c5..7c6de17 100644
--- a/contextor/core/analysis/profile_worker.py
+++ b/contextor/core/analysis/profile_worker.py
@@ -1,11 +1,13 @@
 from __future__ import annotations
 import json
 import multiprocessing
+import os
 import sys
 from pathlib import Path
 from typing import Any
 from contextor.core.analysis.profile_runner import run_analysis_profile
 from contextor.core.profiling.runner import run_probe, validate_probe_request
+from contextor.core.semantic_logging import SEMANTIC_LOG_SUPPRESSION_ENV
 def execute_profile_request(payload: object) -> dict[str, object]:
     if not isinstance(payload, dict): raise ValueError("profile worker request must be a JSON object")
     repo_path = payload.get("repo_path")
@@ -27,5 +29,7 @@ def main() -> int:
     payload: Any = json.loads(sys.stdin.buffer.read().decode("utf-8")); result = execute_profile_request(payload)
     sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(",", ":"))); sys.stdout.flush(); return 0
 if __name__ == "__main__":
-    multiprocessing.freeze_support(); raise SystemExit(main())
+    os.environ[SEMANTIC_LOG_SUPPRESSION_ENV] = "1"
+    multiprocessing.freeze_support()
+    raise SystemExit(main())
 __all__ = ["execute_profile_request", "main"]
diff --git a/contextor/core/paths.py b/contextor/core/paths.py
index 23aeb07..b70d571 100644
--- a/contextor/core/paths.py
+++ b/contextor/core/paths.py
@@ -54,6 +54,14 @@ def runtime_logs_dir() -> Path:
     return _resolve_runtime_logs_dir()
 
 
+def semantic_logs_dir() -> Path:
+    return runtime_logs_dir() / "semantic"
+
+
+def semantic_logging_settings_path() -> Path:
+    return state_dir() / "semantic_logging.json"
+
+
 # ==========================================================
 # RESOLUTION HELPERS
 # ==========================================================
diff --git a/contextor/core/profiling/runner.py b/contextor/core/profiling/runner.py
index 24da607..a02a6e8 100644
--- a/contextor/core/profiling/runner.py
+++ b/contextor/core/profiling/runner.py
@@ -7,6 +7,7 @@ from time import perf_counter_ns
 
 from contextor.core.profiling.atomic import AtomicRecorder
 from contextor.core.profiling.registry import SCHEMA, get_scope, validate_scope_presets
+from contextor.core.semantic_logging import suppress_semantic_logging
 
 MAX_OUTPUT_BYTES = 15 * 1024
 
@@ -65,6 +66,7 @@ def _base(scope: str, selected: tuple[str, ...], samples: int, warmup: int,
     }
 
 
+@suppress_semantic_logging()
 def run_probe(repo_path: str | Path, scope: str, presets: list[str], samples: int,
               warmup: int, result_view: str) -> dict[str, object]:
     selected = validate_probe_request(scope, presets, samples, warmup, result_view)
diff --git a/refaktoryzacja MCP.md b/refaktoryzacja MCP.md
index b7f6694..aba3206 100644
--- a/refaktoryzacja MCP.md	
+++ b/refaktoryzacja MCP.md	
@@ -696,3 +696,11 @@ R01-I1 ma PASS implementacyjny. `contextor/core/report_identity.py` wiąże rapo
 Celowany projektowy CPython 3.15.2: 117 testów przeszło (2 ostrzeżenia zależności); późniejszy celowany przebieg trzech modułów po uzupełnieniu regresji GUI: 68 testów przeszło (te same 2 ostrzeżenia). Pokryto ścisłą granicę JSON, integralność treści, podstawienie indeksu, repozytoria z identycznymi tekstowymi ID, rzeczywiste usunięcie ID przez GC, selekcję MCP i GUI oraz admission current/snapshot FULL i layer. Pełnego suite ani produkcyjnego FULL nie uruchamiano.
 
 Otwarte ograniczenia: runtime MCP nie został przeładowany ani zweryfikowany; PASS implementacyjny nie jest certyfikacją LIVE. R01-I1 wiąże raport compact z repozytorium i historycznym katalogiem ID, lecz nie izoluje całej przestrzeni plików output ani pozostałych rodzajów raportów. Wspólne current/snapshot i basename lookup pozostają przedmiotem R01-I2 discovery. Klasyfikacje źródłowe w traceability pozostają bez zmian; ta sekcja nie zamyka całego R01.
+
+## R01.5-A-I1-R1 — infrastruktura logowania semantycznego
+
+Status: focused implementation verified, bez instrumentacji get_project_architecture i bez suwaka GUI. W `contextor/core/semantic_logging.py` powstał niezależny rekorder JSONL z ustawieniem T 0–100, domyślnie 0, osobnym plikiem per wywołanie i limitem pierwszych T udanych zapisów na punkt. `paths.py` udostępnia resolver. Obecne entrypointy FULL/probe wyciszają semantyczne logowanie; CLI worker ustawia marker procesu potomnego. Nie zmieniono trace ani kontraktu odpowiedzi MCP.
+
+Dowód przedimplementacyjny na lokalnym CPythonie: wyjątek handlera nie propaguje się przez chronioną emisję ostrzeżenia; short write i wyjątek po zapisaniu prefiksu przywracają poprzedni kompletny wiersz; awaria rollbacku kieruje do .partial, jeśli rename działa. Celowane testy: 34 passed. Szczegóły i pełne diffy: walkthrough.md etapu R01.5-A-I1-R1.
+
+Otwarte: instrumentacja punktów get_project_architecture, GUI, restart/adopcja runtime, LIVE i koszt ON/OFF. Nie ma gwarancji kompletności logu po awarii procesu, dysku lub jednoczesnej awarii rollbacku i kwarantanny. 01.09/G14 oraz cały R01 pozostają otwarte; logowanie semantyczne nie zastępuje profilera.
diff --git a/contextor/core/semantic_logging.py b/contextor/core/semantic_logging.py
new file mode 100644
--- /dev/null
+++ b/contextor/core/semantic_logging.py
@@ -0,0 +1,162 @@
+"""Opt-in per-invocation semantic evidence, separate from runtime tracing."""
+
+import json
+import logging
+import os
+import tempfile
+import uuid
+from contextlib import contextmanager
+from contextvars import ContextVar
+from datetime import datetime, timezone
+from pathlib import Path
+
+from contextor.core.paths import semantic_logging_settings_path, semantic_logs_dir
+
+
+MAX_SAMPLE_LIMIT = 100
+SEMANTIC_LOG_SUPPRESSION_ENV = "CONTEXTOR_SEMANTIC_LOG_SUPPRESSED"
+_suppressed = ContextVar("semantic_logging_suppressed", default=False)
+_logger = logging.getLogger(__name__)
+
+
+def load_sample_limit() -> int:
+    try:
+        value = json.loads(semantic_logging_settings_path().read_text(encoding="utf-8"))
+    except (OSError, ValueError, RecursionError):
+        return 0
+    return value if type(value) is int and 0 <= value <= MAX_SAMPLE_LIMIT else 0
+
+
+def save_sample_limit(value: int) -> None:
+    if type(value) is not int or not 0 <= value <= MAX_SAMPLE_LIMIT:
+        raise ValueError(f"Semantic sample limit must be an integer from 0 to {MAX_SAMPLE_LIMIT}.")
+    target = semantic_logging_settings_path()
+    target.parent.mkdir(parents=True, exist_ok=True)
+    temporary = None
+    try:
+        with tempfile.NamedTemporaryFile(
+            mode="w", encoding="utf-8", dir=target.parent,
+            prefix=target.name + ".", suffix=".tmp", delete=False,
+        ) as handle:
+            temporary = Path(handle.name)
+            json.dump(value, handle)
+        os.replace(temporary, target)
+        temporary = None
+    finally:
+        if temporary is not None:
+            try:
+                temporary.unlink(missing_ok=True)
+            except OSError:
+                pass
+
+
+@contextmanager
+def suppress_semantic_logging():
+    token = _suppressed.set(True)
+    try:
+        yield
+    finally:
+        _suppressed.reset(token)
+
+
+def _warn_stopped(exc: Exception) -> None:
+    try:
+        _logger.warning("Semantic logging stopped for this invocation (%s).", type(exc).__name__)
+    except Exception:
+        # A logging handler may itself fail. Never propagate that failure.
+        pass
+
+
+def begin_semantic_log(tool: str) -> "SemanticLog | None":
+    try:
+        if _suppressed.get() or os.environ.get(SEMANTIC_LOG_SUPPRESSION_ENV) == "1":
+            return None
+        limit = load_sample_limit()
+        if limit == 0:
+            return None
+        return SemanticLog(tool, limit)
+    except Exception as exc:
+        _warn_stopped(exc)
+        return None
+
+
+def _quarantine(path: Path) -> None:
+    try:
+        path.rename(path.with_suffix(".partial"))
+    except Exception:
+        # Storage may be unavailable even for quarantine. Readers must validate.
+        pass
+
+
+def _recover_failed_write(path: Path, *, created: bool, offset: int | None) -> None:
+    try:
+        if created:
+            path.unlink(missing_ok=True)
+        elif offset is not None:
+            with path.open("r+b", buffering=0) as handle:
+                handle.truncate(offset)
+    except Exception:
+        _quarantine(path)
+
+
+def _write_record(handle, line: bytes) -> None:
+    if handle.write(line) != len(line):
+        raise OSError("Incomplete semantic log record write.")
+
+
+class SemanticLog:
+    """One synchronous invocation's recorder; never shared across invocations."""
+
+    def __init__(self, tool: str, limit: int):
+        if not tool.isidentifier():
+            raise ValueError("Invalid semantic log tool identifier.")
+        self._tool = tool
+        self._limit = limit
+        self._invocation_id = uuid.uuid4().hex
+        self._counts: dict[str, int] = {}
+        self._sequence = 0
+        self._path: Path | None = None
+        self._failed = False
+
+    def wants(self, point: str) -> bool:
+        return not self._failed and self._counts.get(point, 0) < self._limit
+
+    def emit(self, point: str, **facts: object) -> None:
+        if not self.wants(point):
+            return
+        path = self._path
+        created = False
+        offset = None
+        try:
+            now = datetime.now(timezone.utc)
+            record = {
+                "schema_version": 1,
+                "tool": self._tool,
+                "invocation_id": self._invocation_id,
+                "sequence": self._sequence + 1,
+                "timestamp": now.isoformat(),
+                "point": point,
+                "facts": facts,
+            }
+            line = (json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
+            if path is None:
+                directory = semantic_logs_dir()
+                directory.mkdir(parents=True, exist_ok=True)
+                stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
+                path = directory / f"{self._tool}_{stamp}_{self._invocation_id}.jsonl"
+                with path.open("xb", buffering=0) as handle:
+                    created = True
+                    _write_record(handle, line)
+            else:
+                with path.open("r+b", buffering=0) as handle:
+                    offset = handle.seek(0, os.SEEK_END)
+                    _write_record(handle, line)
+            self._path = path
+            self._sequence += 1
+            self._counts[point] = self._counts.get(point, 0) + 1
+        except Exception as exc:
+            self._failed = True
+            if path is not None:
+                _recover_failed_write(path, created=created, offset=offset)
+            _warn_stopped(exc)
+
diff --git a/tests/test_semantic_logging.py b/tests/test_semantic_logging.py
new file mode 100644
--- /dev/null
+++ b/tests/test_semantic_logging.py
@@ -0,0 +1,292 @@
+import json
+import logging
+from concurrent.futures import ThreadPoolExecutor
+from contextlib import contextmanager
+from pathlib import Path
+
+import pytest
+
+from contextor.core import semantic_logging as sl
+from contextor.core.paths import semantic_logging_settings_path, semantic_logs_dir
+
+
+@pytest.fixture(autouse=True)
+def isolated_semantic_settings(isolated_dirs, monkeypatch):
+    monkeypatch.delenv(sl.SEMANTIC_LOG_SUPPRESSION_ENV, raising=False)
+
+
+def records():
+    return [
+        [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
+        for path in sorted(semantic_logs_dir().glob("*.jsonl"))
+    ]
+
+
+def test_default_and_zero_do_not_allocate_recorder_or_resolve_logs(monkeypatch):
+    def forbidden(*args, **kwargs):
+        pytest.fail("disabled logger must not allocate or resolve log storage")
+    monkeypatch.setattr(sl, "SemanticLog", forbidden)
+    monkeypatch.setattr(sl, "semantic_logs_dir", forbidden)
+    assert sl.load_sample_limit() == 0
+    assert sl.begin_semantic_log("tool") is None
+    assert not semantic_logging_settings_path().exists()
+    sl.save_sample_limit(0)
+    assert sl.begin_semantic_log("tool") is None
+    assert not semantic_logs_dir().exists()
+
+
+@pytest.mark.parametrize("value", [-1, 101, True, 1.0, "1", None, {}])
+def test_invalid_setting_fails_closed(value):
+    with pytest.raises(ValueError):
+        sl.save_sample_limit(value)
+    path = semantic_logging_settings_path()
+    path.parent.mkdir(parents=True, exist_ok=True)
+    path.write_text(json.dumps(value), encoding="utf-8")
+    assert sl.begin_semantic_log("tool") is None
+
+
+def test_lazy_per_point_limits_and_next_invocation_setting():
+    sl.save_sample_limit(2)
+    first = sl.begin_semantic_log("tool")
+    assert first is not None
+    assert not semantic_logs_dir().exists()
+    sl.save_sample_limit(1)
+    second = sl.begin_semantic_log("tool")
+    assert second is not None
+    for n in range(4):
+        first.emit("read", n=n)
+        first.emit("decision", n=n)
+        second.emit("read", n=n)
+    assert not first.wants("read")
+    assert first.wants("new_point")
+    assert not second.wants("read")
+    by_size = sorted(records(), key=len)
+    assert [len(group) for group in by_size] == [1, 4]
+    assert [row["sequence"] for row in by_size[1]] == [1, 2, 3, 4]
+    assert [row["facts"]["n"] for row in by_size[1]] == [0, 0, 1, 1]
+    assert len({row["invocation_id"] for group in by_size for row in group}) == 2
+    for group in by_size:
+        assert len({row["invocation_id"] for row in group}) == 1
+        assert all(row["tool"] == "tool" and row["schema_version"] == 1 for row in group)
+    sl.save_sample_limit(0)
+    assert sl.begin_semantic_log("tool") is None
+
+
+def test_concurrent_invocations_have_separate_files():
+    sl.save_sample_limit(1)
+    def run(index):
+        log = sl.begin_semantic_log("tool")
+        log.emit("point", index=index)
+        log.emit("point", index=-1)
+    with ThreadPoolExecutor(max_workers=4) as executor:
+        list(executor.map(run, range(16)))
+    groups = records()
+    assert len(groups) == 16
+    assert all(len(group) == 1 for group in groups)
+    assert {group[0]["facts"]["index"] for group in groups} == set(range(16))
+    assert len({group[0]["invocation_id"] for group in groups}) == 16
+
+
+def test_atomic_replace_failure_preserves_previous_value(monkeypatch):
+    sl.save_sample_limit(3)
+    def fail(*args):
+        raise OSError("replace failed")
+    monkeypatch.setattr(sl.os, "replace", fail)
+    with pytest.raises(OSError):
+        sl.save_sample_limit(5)
+    assert sl.load_sample_limit() == 3
+    assert list(semantic_logging_settings_path().parent.glob("semantic_logging.json.*.tmp")) == []
+
+
+def test_logger_io_failure_does_not_escape(monkeypatch, caplog):
+    sl.save_sample_limit(1)
+    log = sl.begin_semantic_log("tool")
+    def fail():
+        raise OSError("sensitive detail")
+    monkeypatch.setattr(sl, "semantic_logs_dir", fail)
+    log.emit("point", text="sensitive fact")
+    assert not log.wants("point")
+    assert not semantic_logs_dir().exists()
+    assert "Semantic logging stopped" in caplog.text
+    assert "sensitive detail" not in caplog.text
+    assert "sensitive fact" not in caplog.text
+
+
+def test_logger_warning_handler_failure_does_not_escape(monkeypatch):
+    sl.save_sample_limit(1)
+    log = sl.begin_semantic_log("tool")
+    class BrokenHandler(logging.Handler):
+        def emit(self, record):
+            raise OSError("handler failed")
+    handler = BrokenHandler()
+    sl._logger.addHandler(handler)
+    previous_level = sl._logger.level
+    sl._logger.setLevel(logging.WARNING)
+    def fail():
+        raise OSError("storage failed")
+    monkeypatch.setattr(sl, "semantic_logs_dir", fail)
+    try:
+        # Positive witness: the handler really does propagate an exception.
+        with pytest.raises(OSError, match="handler failed"):
+            sl._logger.warning("probe")
+        log.emit("point", value=1)
+        assert not log.wants("point")
+        # Failure during setup also cannot escape, including its warning.
+        monkeypatch.setattr(sl, "load_sample_limit", fail)
+        assert sl.begin_semantic_log("tool") is None
+    finally:
+        sl._logger.removeHandler(handler)
+        sl._logger.setLevel(previous_level)
+        handler.close()
+
+
+@pytest.mark.parametrize("short_write", [False, True])
+@pytest.mark.parametrize("first_record", [False, True])
+def test_failed_write_restores_last_complete_record(monkeypatch, short_write, first_record):
+    sl.save_sample_limit(2)
+    log = sl.begin_semantic_log("tool")
+    before = None
+    path = None
+    if not first_record:
+        log.emit("point", n=1)
+        path, = semantic_logs_dir().glob("*.jsonl")
+        before = path.read_bytes()
+    real_open = Path.open
+    injected = False
+
+    @contextmanager
+    def broken_open(self, mode="r", *args, **kwargs):
+        nonlocal injected
+        with real_open(self, mode, *args, **kwargs) as handle:
+            if not injected and self.suffix == ".jsonl" and mode == ("xb" if first_record else "r+b"):
+                injected = True
+                class PartialWriter:
+                    def seek(self, *args):
+                        return handle.seek(*args)
+                    def write(self, data):
+                        count = handle.write(data[:7])
+                        assert count == 7
+                        if short_write:
+                            return count
+                        raise OSError("injected after writing bytes")
+                yield PartialWriter()
+            else:
+                yield handle
+
+    monkeypatch.setattr(Path, "open", broken_open)
+    log.emit("point", n=2)
+    assert injected
+    assert not log.wants("point")
+    assert not log.wants("another_point")
+    if first_record:
+        assert list(semantic_logs_dir().iterdir()) == []
+    else:
+        assert path.read_bytes() == before
+        assert records()[0][0]["facts"] == {"n": 1}
+        assert len(records()[0]) == 1
+    assert log._sequence == (0 if first_record else 1)
+
+
+@pytest.mark.parametrize("rename_fails", [False, True])
+def test_rollback_failure_quarantines_when_possible(monkeypatch, rename_fails):
+    sl.save_sample_limit(2)
+    log = sl.begin_semantic_log("tool")
+    log.emit("point", n=1)
+    path, = semantic_logs_dir().glob("*.jsonl")
+    before = path.read_bytes()
+    real_open = Path.open
+    calls = 0
+
+    @contextmanager
+    def broken_open(self, mode="r", *args, **kwargs):
+        nonlocal calls
+        if self == path and mode == "r+b":
+            calls += 1
+            if calls == 2:
+                raise OSError("rollback unavailable")
+            with real_open(self, mode, *args, **kwargs) as handle:
+                class PartialWriter:
+                    def seek(self, *args):
+                        return handle.seek(*args)
+                    def write(self, data):
+                        assert handle.write(data[:7]) == 7
+                        raise OSError("write failed")
+                yield PartialWriter()
+        else:
+            with real_open(self, mode, *args, **kwargs) as handle:
+                yield handle
+
+    monkeypatch.setattr(Path, "open", broken_open)
+    if rename_fails:
+        def fail_rename(*args, **kwargs):
+            raise OSError("rename unavailable")
+        monkeypatch.setattr(Path, "rename", fail_rename)
+    log.emit("point", n=2)
+    assert calls == 2
+    assert not log.wants("point")
+    if rename_fails:
+        # Explicit limitation: no possible guarantee when recovery I/O also fails.
+        assert path.read_bytes().startswith(before)
+        assert not path.read_bytes().endswith(b"\n")
+    else:
+        assert not path.exists()
+        assert path.with_suffix(".partial").read_bytes().startswith(before)
+        assert records() == []
+
+
+def test_serialization_failure_does_not_damage_existing_log():
+    sl.save_sample_limit(2)
+    log = sl.begin_semantic_log("tool")
+    log.emit("point", n=1)
+    path, = semantic_logs_dir().glob("*.jsonl")
+    before = path.read_bytes()
+    log.emit("point", n=float("nan"))
+    assert not log.wants("point")
+    assert path.read_bytes() == before
+
+
+def test_suppression_precedes_configuration_access_and_restores(monkeypatch):
+    sl.save_sample_limit(1)
+    def forbidden():
+        pytest.fail("profiling must not read semantic logging settings")
+    with monkeypatch.context() as patch:
+        patch.setattr(sl, "load_sample_limit", forbidden)
+        with pytest.raises(RuntimeError):
+            with sl.suppress_semantic_logging():
+                assert sl.begin_semantic_log("tool") is None
+                with sl.suppress_semantic_logging():
+                    assert sl.begin_semantic_log("tool") is None
+                raise RuntimeError("profile failed")
+        patch.setenv(sl.SEMANTIC_LOG_SUPPRESSION_ENV, "1")
+        assert sl.begin_semantic_log("tool") is None
+    assert sl.begin_semantic_log("tool") is not None
+    assert not semantic_logs_dir().exists()
+
+
+def test_full_profile_suppresses_semantic_logging(tmp_path, monkeypatch):
+    from contextor.core.analysis import profile_runner
+    sl.save_sample_limit(1)
+    def fake_run(*args, **kwargs):
+        assert sl.begin_semantic_log("tool") is None
+    monkeypatch.setattr(profile_runner, "run_full_analysis_exclusive", fake_run)
+    monkeypatch.setattr(profile_runner, "build_analysis_profile", lambda *a, **k: {})
+    profile_runner.run_analysis_profile(tmp_path)
+    assert sl.begin_semantic_log("tool") is not None
+
+
+def test_probe_suppresses_warmup_and_samples(tmp_path, monkeypatch):
+    from contextor.core.profiling import runner
+    from types import SimpleNamespace
+    sl.save_sample_limit(1)
+    calls = []
+    def run_scope(*args):
+        assert sl.begin_semantic_log("tool") is None
+        calls.append(True)
+        return {"status": "ok"}
+    monkeypatch.setattr(runner, "validate_probe_request", lambda *a: ("ping",))
+    monkeypatch.setattr(runner, "get_scope", lambda *a: SimpleNamespace(run_scope=run_scope))
+    result = runner.run_probe(tmp_path, "live.ping", ["ping"], 2, 1, "summary")
+    assert result["status"] == "ok"
+    assert len(calls) == 3
+    assert sl.begin_semantic_log("tool") is not None
+
```

## NEXT_STEP

GPT Web: sprawdź każdy diff i kontrakt błędów; następnie zleć dokładne punkty semantyczne get_project_architecture albo korektę I1-R1. Nie zamykaj instrumentacji ani GUI na podstawie tych testów.

TEN TU OSTATNI WPIS ZAWSZE I BEZ WYJĄTKU MUSI BYĆ OBECNY U DOŁU NINIEJSZEGO WALKTHROUGH BO TO METAINSTRUKCJA DLA AGENTA GPT WEBOWEGO (NIE DLA AGENTA CODEX):

PROCEDUJ:
1. Albo discovery codexem (contextor / grep).
2. Albo czytaj kod na github.
3. Albo DOSŁOWNE (!!!) implementacje - a nie ogólniki pod pozorem implementacji.
4. Albo finalne PASS jeśli zagadnienie jest zakończone.
5. NIE HARDKODUJ !!!
6. Decyzje strategiczne konsultuj z userem.
   Do czasu implementacji narzędzia BEEP używaj
   statusu HUMAN_REQUIRED w instrukcje_contextor.txt.
