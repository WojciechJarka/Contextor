# R01.5-A-D1 — discovery logowania semantycznego get_project_architecture

## STATUS I METODA

Discovery only. Nie zmieniono kodu, testów, dokumentacji audytu ani konfiguracji. Nie uruchomiono testów, profilera ani produkcyjnego zapisu. Lokalny `audyt.txt` był już zmodyfikowany przed tym zadaniem i pozostał nietknięty. Poniższe zakresy kodu odnoszą się do aktualnego checkoutu; poza `audyt.txt` i tym raportem pliki są zgodne z HEAD `2389e48e6dfe21736855d88640c606401308d2a7`.

Contextor MCP: `search_artifacts(get_project_architecture)` wskazał właściciela `contextor.mcp.tools.get_project_architecture::get_project_architecture`, konsumentów `contextor.mcp_server` i `tests.test_mcp_split_s2d`. `get_symbol_lineage` zwrócił interface dla dokładnej tożsamości przy canonical revision 117; `workspace_sync=unverified`. Żądanie szerszych sekcji przekroczyło limit wyjścia, więc nie podnoszono limitu. `contextor_fact_lineage` rozważono zgodnie z AGENTS.md; jego trzy rodziny dotyczą canonical fact lifecycle, a nie call context/logowania tego narzędzia. Dalsze dokładne anchory potwierdzono w źródłach.

## CALL_CONTEXT

CODE_PATH_PROVED: `contextor/mcp_server.py:1201-1209,1212-1241` rejestruje funkcję przez `_instrument_mcp_tool`. Dla synchronicznej implementacji `_instrument_mcp_tool` tworzy `sync_wrapper` (`1151-1183`) i asynchroniczny `offloaded_sync_wrapper` (`1185-1198`), który kopiuje `contextvars` w tasku i uruchamia funkcję w executorze. `sync_wrapper` tworzy `new_trace_operation("m")` i przekazuje `op` jawnie wyłącznie do `trace_event` i `_emit_mcp_call_telemetry`; nie ustawia `trace_operation(op)`. Implementacja `get_project_architecture` nie otrzymuje tego ID jako argumentu. `new_trace_operation` w `contextor/core/runtime_trace.py:1779-1783` zwraca `prefix-pid-counter` pod lockiem; `current_trace_operation` i `trace_operation` w `1786-1796` korzystają z ContextVar z resetem w finally. Zatem istniejący MCP `op` ma zakres wrappera/telemetrii, a nie automatycznie całego call stacku implementacji.

CODE_PATH_PROVED: Asynchroniczna gałąź wrappera (`mcp_server.py:997-1149`) wykonuje `begin_async_call` i `finish_async_call` w executorze przez `_run_async_mcp_instrumentation` (`956-968`), kopiując kontekst dla każdej operacji. `func` wykonuje się w tasku. `except Exception` obejmuje zwykły błąd, lecz nie gwarantuje obsługi `asyncio.CancelledError` (BaseException); brak tu `finally` otaczającego wywołanie. W sync path nie ma `finally` dla osobnego kontekstu semantycznego. Bezpośrednie wywołanie funkcji z modułu omija wrapper. Miejsce bezpiecznego związywania/zwalniania kontekstu wymaga osobnego kontraktu obejmującego te ścieżki; nie zakładam, że obecne `op` można po prostu odziedziczyć. Przy wielu taskach `copy_context()` izoluje kopię wejściową, lecz nie jest dowodem izolacji przyszłego loggera ani propagacji do wszystkich procesów.

## CONFIGURATION_AUTHORITY

CODE_PATH_PROVED: `contextor/ui/path_memory.py:6-15,22-56` definiuje `STATE_FILE=state_dir()/ui_state.json`, `DEFAULT_STATE`, `load_state()` i `save_state(**kwargs)`. `save_state` robi read–modify–write przez zwykłe `open(...,"w")` i `json.dump`; nie ma locka ani atomic replace. Dlatego równoległa aktualizacja GUI/backendu może zgubić zapis lub odsłonić częściowy JSON; `load_state` łapie Exception i wraca do domyślnych wartości. Nie jest to dowód właściwego współdzielonego właściciela ustawień backendu. `contextor/core/paths.py:466-480` rozwiązuje `state_dir()` przez `CONTEXTOR_STATE_DIR`, Windows APPDATA/Contextor lub XDG/home. Brak dowodu, że działający backend obserwuje zmiany `ui_state.json` bez restartu: obecnie nie znaleziono odczytu `path_memory` w ścieżce MCP. Status mechanizmu współbieżnej, trwałej konfiguracji: UNKNOWN/nieustalony; istniejący `save_state` nie spełnia wymogu bezpiecznych równoległych aktualizacji.

DIRECT_EVIDENCE: `contextor/ui/gui.py:196` ładuje stan GUI. `608-614` tworzy przycisk MCP Logs w `title_frame`, `2369-2370` otwiera folder logów, a `979,1018,1025,1041,2489` zapisują wybrane ustawienia przez `save_state`. To lokalizacja UI obok przycisku, nie gotowy callback suwaka. Wymaga ustalenia nowego kontraktu stanu przed implementacją.

## PROFILER_EXCLUSION

CODE_PATH_PROVED: `contextor/mcp/tools/contextor_profile_analysis.py:91-105,184-262` uruchamia subprocess `contextor.core.analysis.profile_worker` po walidacji. `profile_worker.py:9-25` kieruje `probe` do `run_probe`, a FULL do `run_analysis_profile`. `contextor/core/analysis/profile_runner.py:17-43` wykonuje FULL z `trace_operation(new_trace_operation("profile"))` oraz `capture_trace_events()`. Jest to odrębny proces i ścieżka FULL, nie wywołanie `get_project_architecture` przez wrapper. `contextor/core/profiling/registry.py:21-29` ma tylko `reports.summary`, `live.ping` i `snapshot.metadata`; `runner.py:68-115` wywołuje `spec.run_scope`, nie `get_project_architecture`. W sprawdzonych entrypointach profilera brak bezpośredniego wywołania tego narzędzia. `current_trace_operation()` może wskazywać prefiks `profile-` podczas FULL, ale to nie jest pełna ogólna flaga profilowania dla bezpośrednich wywołań ani gwarancja dla przyszłych presetów. Dla tej implementacji bezpośrednie wywołanie funkcji z testu nie ma jawnej flagi profilera. Warunek globalnego wyłączenia logowania w każdym profilowanym przebiegu: UNKNOWN, wymaga projektu kontraktu także dla procesu potomnego.

## AVAILABLE_SEMANTIC_FACTS

Wszystkie poniższe punkty opisują już istniejące zmienne w ich miejscu decyzji; nie są propozycją schematu eventów. Źródła: `contextor/mcp/tools/get_project_architecture.py`, o ile nie podano inaczej.

- `463-539` waliduje typ `fields`, `allow_large_output`, view/component i zależności selekcji; dostępne są argumenty, `selected_fields`, `unknown_fields`, `allowed_fields`. Błędy są `_error(...)`; nie oznaczają dostępu do raportu. `repo_path` jest rozwijany w `502`, bez osobnej walidacji typu.
- `_load_report:88-157` ma `field`, `filename`, wynik `get_canonical_report` i ewentualnie `path`. Lookup exception lub brak path daje `unavailable`; błąd odczytu/JSON daje `invalid`; sukces daje payload i metadane `completed_analysis_report`, generated_at i rozmiar. Rozmiar jest obecnie liczony przez `serialized_json_bytes(payload)` w `147` — instrumentacja nie powinna ponawiać tej serializacji. Metadata `available=True` mówi o udanym odczycie, nie o semantycznej poprawności każdego raportu.
- `_load_report_bundle:160-173` iteruje sześć raportów podstawowych oraz opcjonalny `cycle_semantics`, akumuluje `reports` i `catalog`. Ładuje cały katalog nawet przy wąskim `fields`. Dostępne są per-field metadata i finalne mapy; brak tu osobnego dowodu atomowej spójności pakietu.
- `_cycle_semantics_report_validation_error:176-244` sprawdza kształt, schema, publication_binding, semantic_evidence, status, freshness, hash, coverage i spójność statusu z projection. `_load_cycle_semantics_report:247-266` oznacza `historical_only=True` i `report_live_binding_verified=False`; odróżnia nieobecny/invalid plik od poprawnej struktury. `status=partial/stale/deferred/unavailable/projection_unavailable` może być semantycznie ograniczony mimo technicznie dostępnego pliku.
- `project_historical_cycle_semantics` w `contextor/mcp/cycle_semantics_views.py:67-165` zwraca pełny lub zredukowany raport, ma `view`, `component`, `projection`, `matching`, `projection_truncated`; komponent nieobecny lub niejednoznaczny daje `selection_error`. W callerze `get_project_architecture.py:542-551` błąd kończy request przed LIVE overlay. Brak dopasowania w uciętej projekcji nie dowodzi nieobecności w pełnym raporcie.
- `_live_state_overlay:269-404` ma `engine`, `state`, `diag`, `freshness`, `stale_modules`, `semantic_diagnostics`. Rozróżnia brak silnika/stanu, awarie diagnostyki/freshness i stale/untrusted moduły. `available=True` w `390` znaczy dostępny stan LIVE, nie potwierdza świeżości raportu historycznego ani semantycznego bezpieczeństwa.
- `_bundle_state:407-417` liczy dostępne metadane sześciu raportów podstawowych. `_build_payload:420-460` zestawia `bundle_state`, `selected_available`, `selected_fields`, katalog i LIVE overlay. `status=ok` wymaga kompletu bazowego oraz dostępności wybranych pól; opcjonalny `cycle_semantics` nie wpływa na `bundle_state`, ale może wpłynąć na `selected_available`. `ok` nie dowodzi semantycznej kompletności `cycle_semantics`.
- `559-610` serializuje wynik i stosuje `guard_large_output` z progiem 50 KiB. Dostępny jest serializowany tekst, liczba wybranych pól i wynik guard; `confirmation_required` jest ograniczeniem odpowiedzi, nie błędem raportu. `611-615` łapie inne Exception i zwraca `project_architecture_failed`; obecnie `detail=str(exc)` może zawierać dane nieodpowiednie do dodatkowego logowania.

## STORAGE

CODE_PATH_PROVED: `contextor/core/paths.py:36-54` zwraca na nie-Windows `state_dir()/logs`, a na Windows `private_resource_directory("logs")`. `contextor/core/windows_private_storage.py:24-111,114-148` rozwiązuje RoamingAppData z tokenu procesu, waliduje prywatną bazę i ACL, wymaga lokalnego fixed volume i jawnie nie obiecuje ochrony atomowej przed zamianą ścieżki. To nie jest swobodny katalog `APPDATA/Contextor/logs`; wejście przez `runtime_logs_dir()` może samo wymagać admission/ACL.

CODE_PATH_PROVED: `paths.ensure_dir:516-525` robi mkdir; `atomic_write:294-315` używa stałej nazwy `.tmp`, więc nie jest bezpiecznym mechanizmem równoczesnych zapisów do tego samego targetu. `runtime_trace._append:1450-1510` serializuje JSONL, używa locka wątku i locka pliku, O_APPEND oraz weryfikacji zapisu z próbą rollback; dotyczy istniejącego trace, a nie nowego kanału. Nie potwierdzono, że wolno współdzielić ten writer dla osobnych plików semantycznych lub że zapewnia brak pustych plików. Nie uruchomiono zapisu.

## EXISTING_TEST_CONTRACTS

DIRECT_EVIDENCE: `tests/mcp/tools/test_get_project_architecture_full_reports.py:165-407` sprawdza lossless report bundle, LIVE stale/untrusted i resync, 50 KiB guard, wąską selekcję, brakujące raporty, nieznane fields, pustą selekcję i historyczny katalog cycle_semantics. `tests/mcp/tools/test_architecture_context_contracts.py:14-55` sprawdza publiczną sygnaturę i dokumentację. `tests/test_mcp_split_s2d.py` i `tests/test_mcp_report_paths.py` są konsumentami modułu według Contextor MCP; ich szczegółowe asercje nie były potrzebne do tego discovery.

DIRECT_EVIDENCE: `tests/test_runtime_trace.py:348-380,420+` sprawdza unikalne trace operation IDs, monotoniczne rekordy, multiprocess JSON append i reset kontekstu; nie jest to gotowy kontrakt loggera semantycznego. `tests/test_windows_private_storage.py:385-396` sprawdza chronioną lokalizację logs; `tests/test_program_log.py:83` sprawdza resolver w izolowanym stanie. `tests/mcp/tools/test_contextor_profile_analysis.py:21-34,73-111` sprawdza subprocess i walidację profilu; `tests/test_profile_runner.py:49-56,93-94` asercje `profile-` operation ID. `tests/conftest.py:32` przestawia resolver logów na legacy w testach. Nie znaleziono istniejących asercji dla T=0, limitu per punkt semantyczny, separacji plików per call, błędu nowego loggera ani braku zmian outputu po takiej instrumentacji; to przyszłe kontrakty, nie zaliczone testy.

## LIMITATIONS

UNKNOWN: sposób bezpiecznego współdzielenia ustawienia T pomiędzy procesami i bez restartu; brak gotowej implementacji suwaka. UNKNOWN: uniwersalny znacznik profilowania dla wszystkich bezpośrednich i potomnych ścieżek. UNKNOWN: dokładny kontrakt przyszłego kontekstu per invocation przy anulowaniu i wyjątku. Brak niezależnego kontraktu dla polityki próbkowania; GPT Web ma go ustalić przed implementacją. Istniejące trace op/ID i raportowe `available` nie stanowią takiego kontraktu.

## FILES_CHANGED

ACTUAL_DIFF=DIFFS=NONE

Zmodyfikowano jedynie `walkthrough.md` jako raport discovery. Brak diffów source/test/docs.

## NEXT_STEP

GPT Web: oceń konkretne luki CONFIGURATION_AUTHORITY, PROFILER_EXCLUSION i CALL_CONTEXT. Zleć dodatkowe wąskie discovery lub dosłowny kontrakt, jeśli dowody wystarczą. Zgodnie z AGENTS.md brak wystarczających dowodów semantycznych blokuje produkcyjną implementację.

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
