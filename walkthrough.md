# A13-D1 — lifecycle blokad i rejestrów MCP

Wyłącznie celowane discovery. Istniejące zmiany robocze w `contextor/mcp_server.py`, `tests/mcp/test_mcp_dispatch_concurrency.py` i `tests/test_live_activity_status.py` pozostawiono nietknięte. Nie uruchomiono pytest.

## DIRECT_EVIDENCE

### Blokady cache silnika MCP

OWNER: `contextor.mcp.runtime`, `_engine_cache_transaction` (`contextor/mcp/runtime.py:288-296`).
KEY_IDENTITY: `str(Path(root).expanduser().resolve())` z `_engine_cache_key` (`:283-284`).
ENTRY_CREATION: `_engine_cache_locks: dict[str, Any] = {}` (`:21`); pod `_engine_cache_locks_guard` lookup, a przy braku `threading.RLock()` i przypisanie (`:290-294`).
ENTRY_REMOVAL: brak operacji usuwania z `_engine_cache_locks` w module. Cache silników ma osobne `_live_engines` (`:14`), z usuwaniem np. `:434`; nie usuwa to wpisu blokady.
ENTRY_LIFETIME: do końca życia procesu po pierwszej transakcji dla danego resolved root, według kodu modułu. Powtórne wywołanie dla tego samego root pobiera ten sam wpis (`:291`).
RETAINED_RESOURCES: obiekt `threading.RLock` i tekstowy klucz; `with lock: yield root_key` (`:295-296`) zwalnia nabycie po transakcji. Nie jest to uchwyt systemowy ani dzierżawa.
GROWTH_DIMENSION: liczba różnych resolved root obsłużonych przez proces; wielokrotna obsługa tego samego root nie tworzy nowego wpisu.
EXISTING_TEST_COVERAGE: `tests/test_mcp_regressions.py:127-140` podmienia wpis blokady dla root i testuje serializację hydratacji (`:143+`); `tests/test_mcp_incremental_hydration.py:1663-1690` używa transakcji. Nie znaleziono testu retencji/usuwania wpisów blokad.
CONFIRMED_DEFECT: brak potwierdzonego defektu; trwałe przechowywanie wpisu jest potwierdzonym zachowaniem, a zbędność lub szkodliwy przyrost nie są dowiedzione.

### Blokady per path LIVE lease

OWNER: `contextor.core.live_state.runtime_lease`, `_thread_lock_for` i `_DomainFileLock` (`contextor/core/live_state/runtime_lease.py:747-834`).
KEY_IDENTITY: `os.path.normcase(str(path))` (`:751-754`), gdzie manager podaje `domain_lock_path(self.domain)` (`:893-894`), a ścieżka to `domain.lock_root / f"authority.{domain.domain_id}.lock"` (`:705-706`). Kod nie wykonuje `resolve()` w `_thread_lock_for`.
ENTRY_CREATION: `_THREAD_LOCKS: dict[str, threading.Lock] = {}` (`:747`); `_THREAD_LOCKS.setdefault(key, threading.Lock())` pod guardem (`:753-754`).
ENTRY_REMOVAL: brak usuwania wpisów `_THREAD_LOCKS` w module.
ENTRY_LIFETIME: obiekt blokady pozostaje w słowniku procesu; nabycie blokady i otwarcie pliku są czasowe (`:767-789, :825-834`).
RETAINED_RESOURCES: słownik trzyma `threading.Lock` oraz tekst klucza. `_DomainFileLock.__enter__` otwiera plik i nabywa OS lock (`:767-786`); `__exit__` wywołuje `_close()` i zwalnia blokadę wątku (`:813-834`). Plik `authority.<domain_id>.lock` może pozostać na dysku; jego istnienie nie oznacza aktywnej dzierżawy. LIVE lease to odrębny `authority_lease.<domain_id>.json` (`:697-706`), usuwany przy `release` (`:1574-1587`); trwały generation record zachowuje high-water mark (`tests/live_state/test_runtime_lease.py:146-157`).
GROWTH_DIMENSION: liczba różnych znormalizowanych tekstowo ścieżek blokady w procesie, nie liczba analiz ani requestów dla tej samej ścieżki.
EXISTING_TEST_COVERAGE: `tests/live_state/test_runtime_lease.py:146-157` obejmuje release dzierżawy i usunięcie pliku live lease; `tests/test_mcp_incremental_hydration.py:732-747` obejmuje timeout blokady domeny. Nie znaleziono asercji usunięcia wpisu `_THREAD_LOCKS`.
CONFIRMED_DEFECT: brak potwierdzonego defektu; wpis pamięciowy nie jest aktywną dzierżawą ani otwartym uchwytem OS.

### Aktywne rejestry analiz

OWNER: `contextor.mcp.analysis_jobs` (`contextor/mcp/analysis_jobs.py:20-25, 592-705`).
KEY_IDENTITY: `_analysis_tasks[job_id]` i `_analysis_requests[job_id]`, gdzie `job_id = uuid4().hex` (`:23-25, :638, :676-678`); `_analysis_jobs_by_repo[repo_key]`, gdzie `repo_key = str(root)` (`:24, :600, :676`).
ENTRY_CREATION: po zapisaniu queued rekordu (`:669`) i utworzeniu wątku, przed `task.start()` (`:673-679`).
ENTRY_REMOVAL: `finally` w `_execute_analysis_job` usuwa task i request po job ID oraz repo mapping, jeśli nadal wskazuje to ID (`:585-589`). Błąd uruchomienia ma rollback (`:680-684`). Błąd zapisu queued poprzedza utworzenie rejestrów (`:669, :676`).
ENTRY_LIFETIME: aktywna lub uruchamiana analiza; sukces zapisuje `completed` (`:555-559`), anulowanie `cancelled` (`:561-572`), błąd `failed` (`:574-583`), następnie wspólne `finally`. Nawet błąd terminalnego zapisu jest obsługiwany przez `persist_job`, po czym `finally` usuwa wpisy (`:442-453, :585-589`).
RETAINED_RESOURCES: w czasie zadania `threading.Thread`, tuple tożsamości requestu i mapowanie repo do ID; po zakończeniu te słowniki nie trzymają tych referencji w normalnej ścieżce.
GROWTH_DIMENSION: liczba równocześnie aktywnych zadań, a nie liczba zakończonych analiz lub wszystkich requestów. Ponawianie analizy tego samego repo po zakończeniu nie kumuluje wpisów w tych rejestrach.
EXISTING_TEST_COVERAGE: `tests/mcp/tools/test_analysis_status_concurrency.py:156-171` sprawdza cleanup po ukończeniu, `:240-285` po anulowaniu, `:103-138` rollback startu, `:2170-2210` cleanup po błędzie worker i błędzie zapisu failed.
CONFIRMED_DEFECT: brak potwierdzonego pozostawania referencji po terminalnym wykonaniu normalnego worker flow.

### Trwałe rekordy analiz

OWNER: `contextor.mcp.analysis_jobs`, `_analysis_job_dir`, `_job_path`, `_write_analysis_job` (`contextor/mcp/analysis_jobs.py:95-128`).
KEY_IDENTITY: `root / ".contextor" / "analysis_jobs" / f"{job_id}.json"`, z 32-znakowym heksadecymalnym job ID (`:95-106`).
ENTRY_CREATION: zapis queued przed startem wątku (`:638-669`); aktualizacje tego samego pliku przez tymczasowy zapis i `os.replace` (`:109-128, :437-459, :555-583`). Kolejne zaakceptowane analizy mają nowe ID i nowy plik.
ENTRY_REMOVAL: w `analysis_jobs.py` nie ma usuwania docelowych rekordów JSON; `_latest_analysis_job` i `_active_analysis_jobs` czytają `*.json` (`:142-156, :272-313`).
ENTRY_LIFETIME: zamierzona historia statusów od queued do terminalnego wyniku, używana przez publiczne `get_analysis_status`: odczyt konkretnego ID albo najnowszego (`contextor/mcp/tools/get_analysis_status.py:19-71`), także do advisory warning o ostatnim nieudanym zadaniu (`contextor/mcp/query_helpers.py:621-628`). Nie jest nieużywaną pozostałością ani wyłącznie rekordem przejściowym.
RETAINED_RESOURCES: plik JSON na dysku; brak trwałej referencji w rejestrach aktywnych po cleanupie.
GROWTH_DIMENSION: liczba zaakceptowanych analiz w danym repo, również wielokrotnych analiz tego samego repo; wiele odczytów lub requestów odrzuconych nie tworzy nowego pliku (`analysis_jobs.py:612-638, :669`).
EXISTING_TEST_COVERAGE: `tests/mcp/tools/test_analysis_status_concurrency.py:59-70, :88-97` sprawdza brak nowego pliku przy odrzuceniu/ponownym użyciu, `:120-128` zachowanie pliku po błędzie startu, `:265-279` rekord cancelled i publiczny status.
CONFIRMED_DEFECT: brak. Nie znaleziono kontraktu automatycznej retencji/usuwania historii w analizowanym kodzie ani w `contextor/mcp/docs`; sam brak retencji nie dowodzi defektu.

## CODE_PATH_PROVED

Klucz cache silnika i klucz per path są stabilne dla powtarzanego tego samego wejścia, więc przyrost wpisów pamięciowych zależy od nowych root/path. Rejestry aktywnych analiz mają cleanup po sukcesie, błędzie i anulowaniu. Trwałe rekordy rosną według liczby przyjętych analiz i są źródłem publicznego statusu. Contextor MCP potwierdził właściciela `_engine_cache_transaction` i `_thread_lock_for`; dokładny lifecycle lokalnych słowników i plików ustalono z kodu.

## CONTRACT_PROVED

Testy potwierdzają usuwanie aktywnych wpisów po terminalnych wynikach oraz zachowanie i odczyt trwałego statusu. Nie wykazują kontraktu automatycznego usuwania blokad z procesowych słowników ani retencji trwałej historii. Brak benchmarków i pomiarów pamięci.

## UNKNOWN

Nie ustalono, czy zaobserwowany przyrost blokad przy wielu różnych repo/path jest operacyjnie zbędny lub istotny pamięciowo. Nie ma pomiaru liczby wpisów w rzeczywistym persistent backendzie. Nie ustalono zewnętrznej polityki retencji poza badanym kodem i dokumentacją MCP.

## CONFIRMED_DEFECTS

NONE. Hipoteza o gromadzeniu *niepotrzebnych* zasobów pozostaje niepotwierdzona. Potwierdzono trwałość wpisów blokad procesowych i rekordów historii przy odmiennych wymiarach wzrostu.

FILES_CHANGED=NONE
ACTUAL_DIFF=DIFFS=NONE
