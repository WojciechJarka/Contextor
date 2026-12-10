# MCP-29-FINAL — aktualizacja rejestru audytu

## FINDINGS

DIRECT_EVIDENCE: sekcję `MCP-29 — contextor_profile_analysis` dopisano po `=== END MCP-28 ===`. Numerowane ustalenia: 68; brakujące: brak; duplikaty: brak. Zakres 29.01–29.68. Macierz zawiera 29 wierszy MCP-01–29; brakujące numery: brak.

Zgodność nazw z nagłówkami istniejącego rejestru: `MCP-21 = get_layer_isolation`; `MCP-24 = query_canonical_projection`. Wskazanie w instrukcji, że get_layer_isolation był MCP-24, jest sprzeczne z rejestrem; użyto numeracji rejestru. W macierzy `none` oznacza brak dedicated atomic scope dla MCP-01–28. Trzy probes są niezależnymi operacjami MCP-29, a generic `runtime_trace MCP CALL_*` odrębną telemetrią. Poprzednia macierz MCP-29-D1 oznaczała narzędzia `A/T`, co mogło sugerować pokrycie; tutaj to skorygowano.

CONTRACT_PROVED/CODE_PATH_PROVED: zapisano input contract, architekturę dwóch mechanizmów, helpery, semantykę i hierarchię pomiarów, concurrency, identity, trzy scopes i osiem presetów, 11 FULL stages, sześć wymaganych single events i wszystkie wymagane component scopes, declared/reachable/observed, macierz 29 narzędzi, braki atomowe, modularność, narzut, hardcode, output fields/budget, LIVE diagnostics, koszty, self profiling, agent experience i UNKNOWN. DIRECT_EVIDENCE: trzy wykonane wcześniej wywołania z dokładnymi argumentami, pełnymi małymi odpowiedziami, UTF-8 bytes i czasem klienta są w rejestrze. Nie wykonano nowych MCP calls, probe, FULL, incremental, testów ani pomiarów narzutu.

## INTEGRITY

Patch dopisał wyłącznie tekst po końcowym markerze MCP-28; wcześniejsze sekcje MCP-01–28 nie były zastępowane. `git diff --check -- "audyt MCP.txt"` zakończył się bez błędu. Dotychczasowy stan Git zawierał niezapisane zmiany rejestru z wcześniejszych etapów; poniższy diff obejmuje wyłącznie przyrost bieżącego zadania. Historyczne profile w niedostępnym private trace/cache storage pozostają UNKNOWN. Czasy klienta nie są benchmarkiem.

## FILES_CHANGED

- `audyt MCP.txt` — dopisana sekcja MCP-29.
- `walkthrough.md` — nadpisany raportem potwierdzającym; sam raport nie jest liczony jako source/test/doc diff.

## ACTUAL_DIFF / FULL_DIFF

Pełny diff bieżącej zmiany `audyt MCP.txt`:

```diff
--- a/audyt MCP.txt
+++ b/audyt MCP.txt
@@ -3159,0 +3160,151 @@
+
+=== MCP-29 — contextor_profile_analysis ===
+
+EVIDENCE: MCP-29-D1. DIRECT_EVIDENCE = odpowiedź MCP lub dokładny tekst źródła/testu; CODE_PATH_PROVED = sprawdzony przepływ kodu; CONTRACT_PROVED = udokumentowany i testowany kontrakt; INFERENCE = niezaobserwowany skutek wywiedziony z kodu; UNKNOWN = brak rozstrzygnięcia. Trzy atomic probes są dostępną infrastrukturą diagnostyczną, nie pokryciem pomiarowym MCP-01–28.
+
+29.01 FIX — Domyślne mode=full uruchamia FULL i może opublikować nowy stan kanoniczny; nie jest pasywnym odczytem. CODE_PATH_PROVED.
+29.02 EXTEND — Brak trybu odczytu istniejącego profilu bez nowego pomiaru. CONTRACT_PROVED.
+29.03 REVIEW — Brak trwałego wyboru profilu po sesji, jobie lub analizie. CONTRACT_PROVED.
+29.04 REFINE — Błędy mają różne reprezentacje: invalid_profile_request, prose missing-root, worker/MCP error text. CODE_PATH_PROVED.
+29.05 KEEP — Catalog zwraca scopes, presets i safety bez workera i repo read. DIRECT_EVIDENCE/CODE_PATH_PROVED.
+29.06 KEEP — Walidacja przed workerem; fuzzy suggestions nie dokonują niejawnego wyboru. CODE_PATH_PROVED.
+29.07 REVIEW — Legacy FULL i atomic probe są odrębnymi mechanizmami i kontraktami pomiaru. CODE_PATH_PROVED.
+29.08 EXTEND — Istnieją tylko trzy atomic scopes: reports.summary, live.ping, snapshot.metadata. DIRECT_EVIDENCE.
+29.09 EXTEND — Brak dedykowanego atomowego profilowania MCP-01–28. CODE_PATH_PROVED.
+29.10 REVIEW — Generic runtime_trace MCP CALL_* nie jest publicznym atomowym profilem konkretnego tool. CODE_PATH_PROVED.
+29.11 UNIFY — Rozróżniać producenta wiedzy, acquisition, consumer MCP, wrapper, output, IPC i transport.
+29.12 KEEP — Atomic mierzy wewnętrznie perf_counter_ns z precyzją ns; prezentacja nie powinna obniżać precyzji pomiaru. CODE_PATH_PROVED.
+29.13 REVIEW — Atomic wall obejmuje run_scope, lecz wyklucza worker startup, validation, aggregation, serialization, wrapper i transport. CODE_PATH_PROVED.
+29.14 EXTEND — Brak odrębnych CPU, self/exclusive, wait, I/O i lock timings; nie każdy profil wymaga każdej wielkości. CODE_PATH_PROVED.
+29.15 REVIEW — Selected presets kontrolują rekordy timing, a nie wykonywane kroki scope. CODE_PATH_PROVED.
+29.16 KEEP — Warmup wykonuje operację i nie wchodzi do statystyk właściwych próbek. CODE_PATH_PROVED.
+29.17 REVIEW — Warmup może zmienić cache; brak potwierdzonej klasyfikacji cold/warm. CODE_PATH_PROVED/UNKNOWN.
+29.18 REVIEW — Stats obejmują udane iteracje; udane spany nieudanej operacji widać jedynie w spans view. CODE_PATH_PROVED.
+29.19 REVIEW — p95 nearest rank dopiero przy count>=5, najwyżej 10 próbek; ograniczona wartość statystyczna dla benchmarków. CODE_PATH_PROVED.
+29.20 REVIEW — Reentry tego samego preset może podnieść count ponad liczbę udanych iteracji; count liczy pomiary. CODE_PATH_PROVED.
+29.21 EXTEND — Atomic output nie ma parent/child ID, start timestamp ani korelacji spanów, więc nie odtwarza pełnej hierarchii/krytycznej ścieżki. CODE_PATH_PROVED.
+29.22 REVIEW — Lease/body/total, stage/component i lineage materialization nakładają się; nie sumować ich jako rozłącznych. CODE_PATH_PROVED.
+29.23 KEEP — Worker aggregate timings są jawnie aggregate_file_task_not_critical_path; zachować różnicę od ścieżki krytycznej. CODE_PATH_PROVED.
+29.24 FIX — max(0,body-stage_sum) i coverage_pct<=100 mogą maskować overlap; odróżniać poprawne nakładanie od niespójnego modelu. CODE_PATH_PROVED.
+29.25 REVIEW — Suma share_of_analysis_pct może przekroczyć 100 przy overlap; samo to nie dowodzi błędu. CODE_PATH_PROVED.
+29.26 REVIEW — reason_codes i dominant_component są heurystyczną atrybucją, nie dowodem przyczyny. CODE_PATH_PROVED.
+29.27 KEEP — Missing/duplicate required FULL events powodują incomplete. CODE_PATH_PROVED.
+29.28 EXTEND — Brak ogólnej jawnej hierarchii i inclusive/exclusive timing. CODE_PATH_PROVED.
+29.29 REVIEW — AtomicRecorder nie synchronizuje ogólnie wątków/tasków; obecne sekwencyjne scopes nie certyfikują przyszłych współbieżnych. CODE_PATH_PROVED.
+29.30 REVIEW — ContextVar i operation_id nie korelują automatycznie wszystkich wątków i procesów. CODE_PATH_PROVED.
+29.31 EXTEND — Brak pełnego połączenia timing worker/backend/client/transport jednego requestu. CODE_PATH_PROVED.
+29.32 REVIEW — Trace append może dodawać lock/I/O do analizy; rzeczywisty narzut UNKNOWN.
+29.33 KEEP — Izolowane workery i termination/cleanup przy anulowaniu. CODE_PATH_PROVED.
+29.34 REVIEW — Termination/crash może pozostawić niedokończony zakres bez rekordu; BaseException/awaria procesu nie musi dać failed sample. CODE_PATH_PROVED.
+29.35 EXTEND — Brak pełnej tożsamości: repo ID, trwały profile/session ID, job, revision/state ID, code/profiler version, config, process/backend instance, cache state i parametry badanego tool. CODE_PATH_PROVED.
+29.36 REVIEW — Legacy operation_id to lokalny pid/licznik, nie trwała globalna tożsamość. CODE_PATH_PROVED.
+29.37 REVIEW — Brak trwałego katalogu profili; atomic records giną po workerze, runtime trace nie jest utrwalonym profilem. CODE_PATH_PROVED.
+29.38 FIX — reports.summary czyta historyczny raport po basename repo, z ryzykiem kolizji i bez obecnego canonical binding. CODE_PATH_PROVED.
+29.39 REVIEW — observed_revisions_equal w live.ping nie gwarantuje stabilności przez cały przedział. CODE_PATH_PROVED.
+29.40 REVIEW — Podwójny odczyt metadanych snapshot nie blokuje generacji i nie mierzy hydration. CODE_PATH_PROVED.
+29.41 EXTEND — Obecny kontrakt nie wystarcza do reprodukowalnych benchmarków między repo i uruchomieniami. INFERENCE z braków identity.
+29.42 REPLACE — _SCOPES, preset names, registration, docs i tests wymagają ręcznej synchronizacji; rozróżnić jawną deklarację od redundancji wiedzy. CODE_PATH_PROVED.
+29.43 REPLACE — Ręczna synchronizacja FULL_ANALYSIS_STAGES, _REQUIRED_SINGLE_EVENTS, _REQUIRED_STAGE_COMPONENTS, _COMPONENT_REASON_CODES i emitters. CODE_PATH_PROVED.
+29.44 KEEP — Istniejące profiling/atomic.py, registry.py, runner.py oraz scopes/reports.py, live_ipc.py, snapshot_metadata.py są modularną podstawą; nie przesądzać nowej struktury. CODE_PATH_PROVED.
+29.45 REVIEW — Techniczne limity: MAX_RECORDS=30, samples=1–10, warmup=0–3, p95 count>=5, worker wait=2s, stderr tail=4000 znaków, output=15360 B. Nie usuwać automatycznie zabezpieczeń. CODE_PATH_PROVED.
+29.46 REVIEW — MAX_RECORDS może rzucić wyjątek wewnątrz span; finally może dopisać failed record. CODE_PATH_PROVED.
+29.47 REFINE — Top-five bottlenecks jest sztywny, lecz stage_breakdown nadal ma wszystkie 11 etapów. CODE_PATH_PROVED.
+29.48 REFINE — Brak niezależnej projekcji pól, scopes i kolejności outputu. CONTRACT_PROVED.
+29.49 REFINE — Timing powtarza się w measurement, stage_breakdown, stage_attribution i bottlenecks. CODE_PATH_PROVED.
+29.50 UNIFY — Legacy zaokrągla do 3 miejsc, atomic prezentuje float bez zaokrąglania; kontrakt 2 miejsc rozważać tylko w prezentacji, bez obniżenia precyzji wewnętrznej. CODE_PATH_PROVED.
+29.51 REFINE — Redundantne metadane i pozytywne potwierdzenia; zachować pola konieczne dla wiarygodności i semantyki. CODE_PATH_PROVED.
+29.52 FIX — Atomic guard zastępuje wynik przez confirmation_required; brak paginacji i odczytu pominiętego profilu bez nowego pomiaru. CODE_PATH_PROVED.
+29.53 FIX — Retry „summary” nie pomaga, jeśli summary już przekracza budżet. CODE_PATH_PROVED.
+29.54 EXTEND — Brak bezstratnego dzielenia i continuation przypiętego do profilu. CONTRACT_PROVED.
+29.55 REFINE — Pełna materializacja/agregacja/serializacja poprzedzają guard; następnie serializacja worker/MCP. CODE_PATH_PROVED.
+29.56 KEEP — Atomic schema jest wyłączony z generic LIVE diagnostics injection. CODE_PATH_PROVED.
+29.57 REFINE — Legacy FULL otrzymuje globalną diagnostykę po workerze; koszt poza profilem. CODE_PATH_PROVED.
+29.58 REFINE — live.ping.connect łączy authority verification, connection, IPC i możliwy wait. CODE_PATH_PROVED.
+29.59 REFINE — snapshot.metadata.validate_identity łączy dwa read, byte compare, JSON decode oraz identity/revision validation. CODE_PATH_PROVED.
+29.60 REFINE — Legacy aggregator wielokrotnie przeszukuje listę events po stages/components. CODE_PATH_PROVED.
+29.61 REVIEW — Disabled atomic spans nadal robią registry lookup, preset validation i nullcontext; test potwierdza brak clock read. CONTRACT_PROVED.
+29.62 EXTEND — Brak pomiaru narzutu włączonej i wyłączonej instrumentacji. CODE_PATH_PROVED.
+29.63 EXTEND — Brak kontrolowanych porównań ON/OFF przy identycznym workload/warunkach. UNKNOWN.
+29.64 EXTEND — Brak pomiarów clock reads, context management, record allocation/append, synchronization, copying, aggregation, sorting, serialization i trace persistence. CODE_PATH_PROVED.
+29.65 EXTEND — Brak pełnego profilowania contextor_profile_analysis: validation, repo resolution, registry/catalog lookup, worker spawn/registration, stdin serialization/transport, worker decode/validation, scope setup, warmup, measured operation, recorder overhead, failure handling, record copy, stats conversion/sort, aggregation, projection, UTF-8 sizing/guard, stdout serialization/transport, facade decode/serialize, wrapper diagnostics, client transport i worker cleanup. Rozróżnić pracę narzędzia, odczyt wyniku i narzut instrumentacji. CODE_PATH_PROVED.
+29.66 REVIEW — Self profiling tą samą infrastrukturą może dać rekurencję/podwójne zliczenie; brak zweryfikowanego rozwiązania. INFERENCE/UNKNOWN.
+29.67 EXTEND — Atomizować rzeczywiste narzędzia MCP zgodnie z MCP-01–28; nie powielać inventory, zachować numerację rejestru.
+29.68 REVIEW — Obecny profiler nie wystarcza sam do benchmarku całego Contextora na innym repo; FULL stages i trzy bounded probes pozostają użyteczne. INFERENCE.
+
+INPUT AND ARCHITECTURE INVENTORY:
+Publiczne async contextor_profile_analysis(repo_path:str, exclude_paths:list[str]|None=None, mode:str="full", scope:str|None=None, presets:list[str]|None=None, samples:int=1, warmup:int=0, result_view:str="summary")->str. Full przyjmuje excludes, odrzuca probe parameters, uruchamia analizę. Catalog zwraca statyczny rejestr bez root check i workera. Probe wymaga jednego exact scope, jawnych niepustych unikalnych presetów tego scope, samples 1–10, warmup 0–3, summary|spans; bool count jest błędem. Walidacja następuje przed workerem i ponownie w workerze. Nie ma trybu read, wyboru profile/session/job, porównania ani dynamicznego scope. MCP facade uruchamia profile_worker przez subprocess JSON, rejestruje i usuwa proces; worker dyspozytuje do legacy profile_runner/build_analysis_profile albo atomic runner/registry/AtomicRecorder/scopes. Atomic wynik istnieje w RAM workera; legacy capture runtime_trace ContextVar i op-id agreguje FULL events po analizie. Generic trace storage to osobny kanał.
+
+HELPERS AND MEASUREMENT:
+MCP invalid/fuzzy_choice_candidates tworzy sugestie; _run_profile_subprocess, _wait_profile_process, _terminate_profile_subprocess obsługują worker/cleanup; registry.get_scope/list_scopes/validate_scope_presets/build_catalog obsługują fixed registry; profile_worker.execute_profile_request waliduje request; atomic.runner.validate_probe_request/run_probe/_stats/_safe_failure/_consistency/_base obsługuje iteracje/statystyki/guard; AtomicRecorder.span/records rejestruje selected spans; reports/live_ipc/snapshot_metadata.run_scope wykonują niezależne operacje. Legacy run_analysis_profile/capture_trace_events/trace_operation/build_analysis_profile zbierają i klasyfikują FULL events. Atomic perf_counter_ns ns; stats ms, min/median/max/p95 nearest rank >=5; wall run_scope excludes worker startup/validation/aggregation/serialization/wrapper/transport. Selected spans obejmują tylko zakres with; brak CPU/self/exclusive. Warmup realnie wykonuje scope, bez statystyk. Failed iteration nie trafia do wall/preset stats; spans view może zachować udane spany nieudanej operacji. No parent-child ID/timestamp; legacy monotonic elapsed ms, stage/component nesting i index worker aggregates not critical path. Legacy output round 3 decimals; atomic float ms. Critical-path sums i nested intervals nie są rozłączne.
+
+REGISTERED ATOMIC SCOPES — DECLARED w registry, REACHABLE przez runner, OBSERVED tylko catalog; nie wykonano probe:
+reports.summary: resolve_path (output_dir/basename/path check), read_bytes (read report), json_decode (UTF-8+JSON); source scopes/reports.py; historical_unverified, OS-cache effects.
+live.ping: connect (existing authority), ping (IPC ping); scopes/live_ipc.py; revision observation only, transport telemetry possible.
+snapshot.metadata: resolve_cache (repo identity/cache), read_metadata, validate_identity (two reads, compare bytes, JSON decode, identity/revision checks); scopes/snapshot_metadata.py; durable_metadata_only, no hydration.
+Każda operacja wykonuje wszystkie kroki mimo selected presets; tylko selected są mierzone. Spany są sekwencyjne w obecnych scopes, bez parent-child relacji. MAX_RECORDS=30 na recorder.
+
+LEGACY FULL SCOPE INVENTORY — nazwy zadeklarowane w profile_analysis.py; emitters facade/coordinator/indexer/report pipeline; agregator wymaga unikalności:
+Single events FULL_ANALYSIS_LEASE_ACQUIRED, FULL_ANALYSIS_BODY_END, FULL_ANALYSIS_END, FULL_ANALYSIS_INDEX_EVIDENCE, FULL_ANALYSIS_LINEAGE_EXTRACTION, FULL_ANALYSIS_LINEAGE_MATERIALIZATION.
+11 FULL_ANALYSIS_STAGE_END: identity_and_setup, indexing, reference_and_collision, graph, validation, metrics, reports, canonical_materialization, persistence, live_publish, finalize.
+FULL_ANALYSIS_STAGE_COMPONENT_END: identity_and_setup {progress_setup,repository_identity,authoritative_state_resolution,cache_reset,analysis_filters_and_index_progress}; reports {basic_report_preparation,artifact_pipeline,sanity_check,layer_reports,git_state,high_risk_writes,global_report_write,incremental_file_state,finalization}; canonical_materialization {setup_and_imports,topology_analytics,collision_canonicalization,artifact_consumption,module_usage_reuse,canonical_validation,lineage_materialization,lineage_query_indexes,state_construction,dependency_matrix,shared_usage_clusters,publish_preparation}; persistence {metadata_and_revision,file_state_payload,snapshot_save}; live_publish {connect,publish,status_handling}. Missing/duplicate daje incomplete; inne trace events mogą istnieć, ale nie są automatycznie widoczne w publicznym profilu. Granice: lease wait, analysis body, total; stages mieszczą się w body, components w stage; lineage materialization jest nested subphase; index worker sums są aggregate, nie critical path. Aktywacja wyłącznie legacy FULL; jednostka ms; agregacja jednego operation_id.
+
+MCP-01–29 COVERAGE MATRIX:
+Kolumny: TOOL | EXISTING_SCOPES | MISSING_ATOMIC_SCOPES | SHARED_SCOPES | PRODUCER_SCOPES | CONSUMER_SCOPES | WRAPPER_SCOPES | TRANSPORT_SCOPES | MEASUREMENT_OVERLAP | EVIDENCE | UNKNOWN.
+Legenda: `none` w EXISTING_SCOPES = brak dedykowanego atomic scope dla narzędzia; `T` = generic runtime_trace MCP telemetry, nie profil atomowy; `F` = legacy FULL producer stages tylko podczas osobnego FULL; `P` = trzy niezależne probes dotyczą wyłącznie MCP-29. Wszystkie wiersze mają brak atomowego consumer/wrapper/transport rozbicia. Missing fazy skrócone, szczegóły pozostają przy wskazanych MCP-ID.
+01 get_project_architecture | none | architecture/report projection 01 | T | F indirect | none | T telemetry | none | producer/reader | audit 01 | exact cost
+02 get_mcp_documentation | none | docs selection/output 02 | T | none | none | T telemetry | none | none established | audit 02 | exact cost
+03 get_live_events | none | events read/filter/page 03 | T | LIVE events indirect | none | T telemetry | IPC unprofiled | trace/retrieval | audit 03 | exact cost
+04 get_module_context | none | module/context 04 | T | F indirect | none | T telemetry | none | producer/reader | audit 04 | exact cost
+05 get_module_blast_radius | none | reverse map/closure 05 | T | F indirect | none | T telemetry | none | graph/seed | audit 05 | exact cost
+06 get_artifact_blast_radius | none | reverse per seed 06 | T | F indirect | none | T telemetry | none | 05 shared graph | audit 06 | exact cost
+07 get_artifacts_for_module | none | registry/catalog/rank 07 | T | F indirect | none | T telemetry | none | registry | audit 07 | exact cost
+08 lookup_artifact_by_symbol | none | exact/fuzzy/catalog 08 | T | F indirect | none | T telemetry | none | identity | audit 08 | exact cost
+09 search_artifacts | none | scan/catalog/rank 09 | T | F indirect | none | T telemetry | none | 10 catalog | audit 09 | exact cost
+10 get_symbol_implementation | none | source/AST/fingerprint 10 | T | F indirect | none | T telemetry | none | source helpers | audit 10 | exact cost
+11 get_source_range | none | source/decode/range 11 | T | none | none | T telemetry | none | source I/O | audit 11 | exact cost
+12 search_source | none | enumerate/read/match 12 | T | none | none | T telemetry | none | source I/O | audit 12 | exact cost
+13 get_file_edit_context | none | resolve/BFS/risk 13 | T | F indirect | none | T telemetry | none | graph | audit 13 | exact cost
+14 get_symbol_call_context | none | calls/BFS/dedup 14 | T | F indirect | none | T telemetry | none | usage producer | audit 14 | exact cost
+15 get_symbol_lineage | none | LIVE query/sections/IPC 15 | T | F lineage indirect | none | T telemetry | IPC unprofiled | producer/query | audit 15 | exact cost
+16 analyze_project | none | admission/queue/worker/job/publish 16 | T | F stages in separate profiler FULL | no end-to-end | T telemetry | worker IPC unprofiled | nested F stages | audit 16 | job total
+17 analyze_layer | none | reuse/fallback/slice/reports 17 | T | F indirect | none | T telemetry | worker unprofiled | metrics/graph | audit 17 | exact cost
+18 analyze_single_file | none | paths/update/builders/reports 18 | T | F/incremental indirect | none | T telemetry | worker unprofiled | deep context | audit 18 | exact cost
+19 get_analysis_status | none | scan/probes/reconcile 19 | T | job events indirect | none | T telemetry | LIVE IPC unprofiled | diagnostics | audit 19 | exact cost
+20 update_file | none | admission/update/persist/receipt 20 | T | incremental trace indirect | none | T telemetry | IPC unprofiled | nested update | audit 20 | exact cost
+21 get_layer_isolation | none | layer graph/metrics 21 | T | F indirect | none | T telemetry | none | graph reuse | audit 21 | exact cost
+22 get_report_diff | none | load/parse/diff/page 22 | T | reports F indirect | none | T telemetry | none | report read | audit 22 | exact cost
+23 describe_canonical_state | none | state/family catalog 23 | T | F indirect | none | T telemetry | LIVE unprofiled | state resolver | audit 23 | exact cost
+24 query_canonical_projection | none | query/lookup/budget 24 | T | F indirect | none | T telemetry | LIVE unprofiled | state query | audit 24 | exact cost
+25 extract_indexed_report_context | none | report/index/identity 25 | T | reports F indirect | none | T telemetry | none | historical report | audit 25 | exact cost
+26 lookup_index_entries | none | registry/lookup/budget 26 | T | F indirect | none | T telemetry | none | registry load | audit 26 | exact cost
+27 get_name_collisions | none | collision/filter/format 27 | T | F collision indirect | none | T telemetry | none | producer/projection | audit 27 | exact cost
+28 contextor_fact_lineage | none | gate/registry/graph/traversal 28 | T | F producers indirect | none | T telemetry | none | static graph | audit 28 | exact cost
+29 contextor_profile_analysis | P and legacy F | facade/worker/aggregate/guard 29 | T | F or three probes | only selected probe spans | T only legacy | worker IPC unprofiled | own work excluded from wall | current code/catalog | overhead
+Numeracja sprawdzona z nagłówkami rejestru: MCP-21=get_layer_isolation; MCP-24=query_canonical_projection. Uwaga w promcie przypisująca get_layer_isolation do MCP-24 jest sprzeczna z tym źródłem; macierz używa rejestru.
+
+OUTPUT FIELD INVENTORY:
+Atomic catalog: schema/status/mode/scopes[{name,description,presets,safety,execution_kind}]. Atomic probe base: schema/mode/scope/selected_presets/samples/warmup/result_view/measurement{timing_unit,clock,absolute_wall_authoritative,includes_worker_startup,measurement_atomicity}. Results: status ok|partial|failed|warmup_failed; wall i presets[*] {count,min_ms,median_ms,max_ms,p95_ms}; consistency {status,observed_revisions?}; outcomes {successful,failed,iterations[{iteration,status,reason?,category?,bytes_read?,json_root_type?,data_source?,live_binding_verified?,observed_revision?,operation?,durable_revision?,snapshot_schema_version?,identity_verified?}],warmup_failure?}; spans view dodaje spans[{preset,iteration,duration_ms,status}]. Atomic guard: schema/status=confirmation_required/mode/estimated_bytes/size_limit/suggested_result_view/scope/selected_presets. Input errors: schema/status=invalid_profile_request/parameter/invalid_value/reason/similar_candidates/allowed_values/retry_instruction/documentation_hint/owning_scope?.
+Legacy: schema/status/operation_id; busy reason_code; incomplete missing/duplicates; invalid_evidence error. Ok: measurement{purpose,absolute_wall_authoritative,lease_wait_ms,analysis_body_ms,total_before_release_ms,total_ms,stage_sum_ms,unattributed_analysis_ms}; stage_breakdown[{stage,critical_path_ms}]; stage_attribution[stage]{reason_code,component_ms,residual_ms,component_sum_ms,coverage_pct,stage_status?,dominant_component?,lineage evidence?}; bottlenecks[{rank,stage,critical_path_ms,share_of_analysis_pct,reason_code,evidence}]; indexing_evidence, lineage_materialization_evidence, aggregate_worker_diagnostics{timing_semantics,source_parse_sum_ms,cache_get_sum_ms,lineage_extract_sum_ms,lineage_extract_event_sum_ms}. Wewnętrzne ns, wyjście ms; statusy i null p95 są semantyczne. Brak pola identity kompletnej generacji profilu.
+
+AUTHORITY, BUDGET, COST, CONCURRENCY, OVERHEAD:
+Atomic record list jest per worker/iteration, bez trwałego katalogu. No parent/child, thread/task/process correlation. Obecne scopes sekwencyjne. Legacy capture ContextVar + operation_id; cross-process correlation nie jest automatyczna. reports.summary=historical_unverified (basename collision), snapshot.metadata=durable_metadata_only, live.ping porównuje tylko observed revisions. Probe JSON size guard 15360 B działa po pełnej materializacji; brak allow_large_output, cursor i odczytu historycznego profilu. Legacy top five bottlenecks przy wszystkich 11 w stage_breakdown. Generic LIVE diagnostics pominięte dla atomic schema; legacy global summary po workerze. Disabled span nie czyta zegara, ale wykonuje registry lookup/validation/nullcontext. Brak kalibracji overhead i ON/OFF comparison; czasy klienta poniżej nie mierzą narzutu profilera. Atomowe braki per MCP-ID są w macierzy.
+
+DIRECT_EVIDENCE — trzy rzeczywiste wywołania, dokładne args, kompletne małe raw responses; UTF-8 B i client ms:
+1. contextor_profile_analysis({"repo_path":"C:\\Temp\\Contextor_Repo","mode":"catalog"}) — 820 B / 5891 ms.
+{"schema": "contextor-atomic-profile/v1", "status": "ok", "mode": "catalog", "scopes": [{"name": "reports.summary", "description": "Read and JSON-decode the existing summary report.", "presets": ["resolve_path", "read_bytes", "json_decode"], "safety": "READ_WITH_OS_CACHE_EFFECTS", "execution_kind": "INDEPENDENT_OPERATION"}, {"name": "live.ping", "description": "Connect to the existing authoritative LIVE service and perform one read-only ping.", "presets": ["connect", "ping"], "safety": "LIVE_READ_WITH_TRANSPORT_TELEMETRY", "execution_kind": "INDEPENDENT_OPERATION"}, {"name": "snapshot.metadata", "description": "Read and validate committed snapshot metadata.", "presets": ["resolve_cache", "read_metadata", "validate_identity"], "safety": "READ_WITH_OS_CACHE_EFFECTS", "execution_kind": "INDEPENDENT_OPERATION"}]}
+2. contextor_profile_analysis({"repo_path":"C:\\Temp\\Contextor_Repo","mode":"probe","scope":"unknown.scope","presets":["ping"]}) — 379 B / 4695 ms; przed workerem.
+{"schema": "contextor-atomic-profile/v1", "status": "invalid_profile_request", "parameter": "scope", "invalid_value": "unknown.scope", "reason": "Unsupported profiling scope.", "similar_candidates": [], "allowed_values": ["reports.summary", "live.ping", "snapshot.metadata"], "retry_instruction": "Choose an exact supported value.", "documentation_hint": "get_mcp_documentation"}
+3. contextor_profile_analysis({"repo_path":"C:\\Temp\\Contextor_Repo","mode":"read"}) — 343 B / 4887 ms; przed workerem.
+{"schema": "contextor-atomic-profile/v1", "status": "invalid_profile_request", "parameter": "mode", "invalid_value": "read", "reason": "Unsupported profiling mode.", "similar_candidates": [], "allowed_values": ["full", "catalog", "probe"], "retry_instruction": "Choose an exact supported value.", "documentation_hint": "get_mcp_documentation"}
+Nie uruchomiono probe/FULL ani nowych pomiarów profilera. Brak runtime hotspot/overlap witness i narzutu instrumentacji. Czasy klienta nie są benchmarkiem. Nie znaleziono dedykowanego profilu w repo inventory; nie dowodzi to braku danych historycznych w niedostępnym private trace/cache storage.
+
+AGENT EXPERIENCE:
+Catalog jest użyteczny do odkrycia bezpiecznych scopes, lecz mode=full jako default jest ryzykowny dla pasywnego pytania. Trzy probes mierzą ograniczone operacje, nie koszty wszystkich MCP. Legacy FULL daje zgrubne stages, lecz heurystyczne reason_codes i overlap wymagają znajomości semantyki. Brak trwałego odczytu profilu, identity, wersji i cache state ogranicza porównania. Output nie ma projekcji pól; guard może zastąpić wszystkie wyniki. Nie można z tych odpowiedzi ustalić root cause wolnego konkretnego tool ani narzutu profilera.
+
+UNKNOWN:
+Rzeczywiste hotspoty, overlap i wartości liczników bez profilu runtime; historyczne profile w private storage; dokładny koszt ON/OFF, trace locks i cross-process capture; zewnętrzni konsumenci endpointu.
+
+AUDITOR DECISION:
+Zachować i rozbudować istniejące mechanizmy; nie tworzyć automatycznie trzeciego silnika. W przyszłości zapewnić atomowe pomiary rzeczywistych operacji i modularność per MCP tool przy wspólnej infrastrukturze; inclusive/exclusive timing i korelację współbieżności; rozdzielenie producenta/konsumenta; mierzalny overhead; reprodukowalne benchmarki; pasywny odczyt profili; konfigurowalny zwarty output. Nie optymalizować na podstawie niezweryfikowanej interpretacji overlap. Architektura szczegółowa dopiero w syntezie MCP-01–29; dostosowywać profiler do docelowych mechanizmów refaktoryzowanych narzędzi i kontrolować narzut.
+
+=== END MCP-29 ===
```
