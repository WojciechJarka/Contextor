# Refaktoryzacja MCP — synteza architektoniczna audytu MCP-01–29

## Status i granice

Ten dokument porządkuje decyzje audytora na podstawie `audyt MCP.txt`. Rejestr pozostaje źródłem treści, klasyfikacji (FIX, REVIEW, VERIFY, KEEP itd.) i poziomu dowodu każdego ustalenia. Przypisanie do R01–R10 **nie zmienia** klasyfikacji ani nie zamienia hipotezy w potwierdzony defekt. `KEEP` oznacza zachowanie wartościowego mechanizmu. Nie przeprowadzono ponownego discovery narzędzi ani projektu implementacji.

## Rejestr problemów przekrojowych

| Obszar | Zatwierdzony zakres | Powiązanie z audytem |
|---|---|---|
| R01 — Tożsamość i autorytet danych | Izolacja repozytoriów i namespace ID; tożsamość raportu, generacji producenta i registry; historyczna rozwiązywalność ID; canonical revision, provenance, freshness; oddzielenie LIVE, snapshot, report i source; jawna niejednoznaczność. Priorytet MCP-25.01. | MCP-01, 17–19, 21–26, 28; G12, G16. |
| R02 — Integralność operacji i publikacji | Admission i faktyczny scope; requested/actual excludes; warunki canonical reuse; trwałość mutacji; odrębne commit, persistence, publication, response; job, receipt i pakiet raportów; niemutujące odzyskanie wyniku; partial success, recovery, retencja; usunięcie zapisów administracyjnych z analizowanego repo. | MCP-16–20 oraz zależności MCP-01, 21, 22, 25; G16. |
| R03 — Wspólny kontrakt odpowiedzi | Jednolite statusy; odrębne empty, unavailable, stale, deferred, unknown, ambiguous, partial; coverage/completeness/truncation; wynik operacji a błąd prezentacji; wykonalny fallback; zachowanie evidence i authority; usunięcie zbędnych potwierdzeń. | G02, G11, G12 i ustalenia statusowe MCP-01–29. |
| R04 — Kanoniczna biblioteka pól i konfiguracja | Jedna definicja pól kontraktu: typ, znaczenie, zależności, defaulty i stabilne field ID odrębne od domain ID; wybór/kolejność pól; konfiguracja per tool, presety fabryczne w projekcie, ustawienia w AppData, częściowe aktualizacje; wspólna authority dokumentacji i walidacji. Składnia parametrów i schemat storage pozostają decyzją audytora. | G04, G09, G10; szczególnie MCP-02, 23, 24. |
| R05 — Transmisja i reprezentacja | Jeden budżet rzeczywistej odpowiedzi UTF-8, również dla diagnostyki i błędów; bezstratne porcje i continuation związane z tożsamością wyniku, bez powtarzania prefixu; zbyt duży pojedynczy fakt; równoważność named/indexed; osobne scope, projection, representation, transport; usunięcie arbitralnych limitów transmisji przy zachowaniu uzasadnionych limitów algorytmicznych; wielowierszowy kod; jedna reprezentacja rozmiaru; 2 miejsca w wartościach prezentacyjnych bez utraty precyzji faktów. Storage wyników i implementacja continuation są nierozstrzygnięte. | G03–G07, G15; ustalenia rozmiaru i reprezentacji MCP-01–29. |
| R06 — Diagnostyka globalna | Przywrócenie użyteczności get_live_events; odrębne current state/history, continuity, retention gap i resync; jawny refresh in progress; opcjonalna diagnostyka globalna domyślnie OFF, konieczna diagnostyka operacji zachowana; bez powielonej pracy i transportu. | MCP-03, 19, 27, 28; G01. |
| R07 — Integralność semantyczna | Bez projektowych hardkodów; kanoniczna tożsamość symboli; zgodność producentów i konsumentów; odrębne call occurrences; alias/reexport; jawna statyczna reachability; rozdzielenie powtarzających się nazw, duplikacji implementacji i konfliktów bindingów; bez konkurujących źródeł tych samych faktów, przy zachowaniu różnych relacji. Poprawność także poza repo Contextora. | MCP-06–10, 13–15, 18, 24, 27–28; G13. |
| R08 — Konsolidacja i selektywne pozyskiwanie | Wykorzystanie istniejących kanonicznych producentów, resolverów i helperów; bez powtórnych skanów, hydratacji i obliczeń; acquisition według pól, selektywna materializacja i IPC; konsolidacja równoważnych mechanizmów. Samodzielny endpoint contextor_fact_lineage można usunąć dopiero po zachowaniu potrzebnej wiedzy i ustaleniu docelowego kontraktu. Podobne nazwy pól nie dowodzą równoważności relacji. | MCP-04–09, 15, 18, 21, 23–24, 27–28; G08, G13. |
| R09 — Profiler | Rozbudowa istniejących mechanizmów, modularnie per tool; rzeczywiste ścieżki, producent/konsument, inclusive/exclusive timing, korelacja procesów/wątków/operacji, overlap i zakresy niezmierzone; narzut ON/OFF; pasywny odczyt profili; wspólne helpery bez podwójnego pomiaru. Zakresy aktualizować wraz z refaktoryzacją. Bez trzeciego silnika. | G14; ustalenia profilera w MCP-01–29, szczególnie MCP-29. |
| R10 — Integracja i optymalizacja | Końcowa weryfikacja integracyjna; cold start backendu i ograniczenie HTTP helpera; benchmark Spiral Prophet: poprawność, kompletność, rozmiar i czas; optymalizacja według zmierzonych hotspotów. | G17; MCP-20.20, 29.41, 29.68. |

## Authority map

`UNKNOWN` oznacza, że sam rejestr nie ustala właściciela lub warunku. Nazwy poniżej pochodzą z rejestru, nie z nowego odczytu kodu. Projekcja odpowiedzi nie staje się przez to producentem faktu.

| Rodzaj faktu | Istniejący producent | Przechowywanie | Konsumenci | Warunek autorytatywności | Znane naruszenia / granice | Audyt |
|---|---|---|---|---|---|---|
| Repository identity | Mechanizm repository identity / authoritative state resolution | Registry, snapshot metadata, LIVE identity; dokładny wspólny anchor UNKNOWN | Resolve repo, jobs, reports, profiler | Zgodny repo ID i generacja wszystkich dołączonych źródeł | Kolizje basename, obcy registry przy report; historyczny anchor nieustalony | 01.01, 17.08, 18.08, 25.01, 26, 29.38 |
| Module/artifact identity | Canonical symbol catalog i registry; źródłowy producent ID szczegółowo UNKNOWN | Registry i canonical state | MCP-04–10, 13, 25–26, 28 | ID z właściwej generacji/repo; niejednoznaczność jawna | Niepełne nested/reexport, kolizje i obca interpretacja ID | 07–10, 25.01–25.02, 26, 28.21–28.24 |
| Registry | Mechanizm registry | Registry; lokalizacja szczegółowa UNKNOWN | Catalog, ID lookup, report index resolver, lineage | Związany z tą samą generacją faktów albo jawnie historyczny | Obcy registry rozwiązuje ID raportu; fallback do pustych map | 25.01, 26, 28.23–28.24 |
| Canonical state | FULL/incremental analysis i canonical materialization | Snapshot i LIVE canonical state | MCP-04–09, 13–15, 21, 23–24, 27–28 | Exact revision, provenance i family freshness; workspace sync osobno | Snapshot revision=0 w wrapperze; freshness modelu ≠ source freshness | 17.06, 18.06–18.07, 23–24, 28.28 |
| Artifact consumption | FULL: `build_canonical_artifact_consumption`; incremental: `_rebuild_consumer_slice` przez `_apply_delta_and_commit`; backfill: owner i warunek uruchomienia do potwierdzenia w kontrakcie, nie utożsamiać z FULL/incremental | `RepositoryAnalysisState.artifact_consumption` w stanie kanonicznym (snapshot/LIVE według generacji) | MCP-05–08, 10; MCP-09 czyta raw consumers | Family freshness gate i zgodność generacji | Konkurencyjne raw consumers; coverage sprawdzane powtórnie | 07.03, 08.02, 09.01, 10.06, 28.29 |
| Symbol catalog | canonical_symbol_catalog; osobna rekonstrukcja z `symbols` w MCP-09 | Canonical state; derived catalog | MCP-07–09, 13 | Zgodność zakresu, freshness i identity | Konkurujące katalogi, locals/reexports poza zakresem | 07.05–07.06, 09.02, 13.08 |
| Dependency graph | FULL/incremental graph producer | Canonical state / snapshot | Blast radius, edit context, layer isolation | Jawne HARD/SOFT, scope, revision i freshness | Statyczna reachability ≠ runtime/test coverage; różne projekcje | 04.05, 05–06, 13.05, 21 |
| Symbol calls | FULL: `extract_module_usage_facts` z AST/usage i baseline reuse; incremental: preparation/commit; backfill: `ensure_module_usages`; `SymbolVisitor` → `SymbolCallFact` jest niższą ścieżką ekstrakcji | `module_usages[*].symbol_calls` w stanie kanonicznym | MCP-14, MCP-28 | Zachowane occurrence identity, source scope i generacja | Utrata dwóch wystąpień tej samej pary w linii na ścieżce producenta | 14.01, 14.04, 28.29 |
| Semantic lineage | Lineage extraction/materialization | Canonical LIVE i snapshot; query indexes | MCP-15; MCP-28 opisuje inną relację | Family gate, exact symbol, source spans/occurrences i revision | Pełne fakty wysyłane IPC mimo selekcji; fact lineage nie zastępuje symbol lineage | 15, 28.01–28.18 |
| Syntax diagnostics | FULL: `build_syntax_diagnostics_from_index`; incremental: `_commit_syntax_candidate`; backfill: owner/warunek nieustalony w tej syntezie | `syntax_diagnostics_by_path` w stanie kanonicznym; raporty i historyczne rekordy jobów są odrębnymi projekcjami | MCP-19, 28 | Family gate, odrębna rewizja historyczna i bieżąca | Stare i bieżące liczby w jednej odpowiedzi; brak info o error/location w MCP-20 | 19.01–19.02, 20.08, 28.29 |
| Collision facts | Collision producer; `_ignore` w analizowanej ścieżce | Canonical collision facts / report | MCP-18, 19, 27, 28 | Semantyka powtarzających nazw, nie domniemany konflikt bindingów | Hardkody nazw, ast.unparse equivalence, warunkowe bindingi | 18.15, 27.01–27.19 |
| Layer facts | Layer slicing/pipeline oraz canonical graph | Layer reports / canonical state | MCP-17, 21 | Scope, actual excludes, source revision i report bundle | Soft boundary, coverage, reuse i kolizje pakietów | 17.01–17.14, 21 |
| Source text/fingerprints | Bieżące source read/AST/hash; canonical source fingerprint | Source files i canonical state metadata | MCP-10–12, 17–18, 20 | Ten sam odczyt/revision/fingerprint dla cytowanego fragmentu | TOCTOU między parse/hash, range bez bindingu, retry po zmianie źródła | 10.05, 11.03–11.05, 12.07, 17.13 |
| Persisted reports | Report pipelines | Report files, historyczne JSON/MD | MCP-01, 17–18, 22, 25, 29 | Repo/report identity, typ, format, generacja i spójny pakiet | Basename collisions, częściowy pakiet, obce ID | 01.01, 17.08–17.10, 18.08–18.09, 25.01–25.03, 29.38 |
| Analysis jobs | Admission/worker/job lifecycle | analysis_jobs JSON w analizowanym repo (MCP-16) | MCP-16–19 | Exact job ID, durable terminal state, authority reconciliation | Niepożądany zapis w repo, retencja i partial write, ambiguous latest | 16.01–16.11, 19.05–19.11 |
| Publication receipts | LIVE publication/exact receipt protocol | Job record / LIVE; pełne miejsce UNKNOWN | MCP-16, 19–20 | Exact revision/owner verification i oddzielny durable receipt | Write failure, recovery i response drift | 16.07, 19.09–19.11, 20.01–20.04 |
| LIVE events | Desktop watcher/LIVE journal | LIVE event journal | MCP-03, 19, global diagnostics | Cursor/continuity, retention gap, revision i refresh state | Guard blokuje odczyt, mixed records, brak after_seq/refresh | 03.01–03.07 |
| Profiler records | AtomicRecorder i legacy FULL trace | RAM workera; generic runtime trace osobno; trwały katalog UNKNOWN | MCP-29 i przyszłe odczyty | Operation/profile identity, scope, wersja, korelacja i warunki pomiaru | Brak pasywnego trwałego odczytu, overlap i niezmierzony overhead | 29.01–29.68 |

## Shared mechanisms

| Ocena | Istniejący mechanizm / helper | Użycie i granica z rejestru |
|---|---|---|
| Zachować | Canonical state, registry i symbol catalog | MCP-04–09, 13–15, 21, 23–28; registry wymaga związania generacji, a katalog ma jawny zakres. |
| Zachować | Canonical artifact consumption z freshness gate | MCP-05–08, 10, 28; raw consumers w MCP-09/10 są konkurencyjną ścieżką. |
| Zachować | Reverse map/cache closures i static dependency graph | MCP-05/06, 13, 21; różne typy reachability nie stają się jedną relacją. |
| Zachować | Exact receipt, lease, fenced candidate, rollback/cache eviction, snapshot/FileState | MCP-16–20; audyt nie potwierdza pełnej crash atomicity. |
| Zachować | Fuzzy suggestions bez niejawnego wyboru | MCP-07–10, 13, 26, 29; status ambiguity musi pozostać jawny. |
| Zachować | Symbol lineage source spans, occurrences, local IDs, endpoints i value/data flow; fact lineage mapa owner → state → store → projection, unresolved i snapshot fallback | MCP-15/28; to różne kontrakty semantyczne. Endpoint MCP-28 jest kandydatem do późniejszego usunięcia przy zachowaniu wiedzy. |
| Zachować i rozszerzyć | `profiling/atomic.py`, registry, runner, trzy scope modules oraz legacy FULL stages | MCP-29; profiler per tool, pasywny read, korelacja, overlap i overhead. |
| Powielone | Global coverage/sort katalogu, raw consumers, reverse adjacency, docs schema/prose, registry load, global diagnostics, multi-serialization | MCP-02, 05–09, 16–19, 27–29; zakres i koszt konkretnych ścieżek opisuje rejestr. |
| Rozbieżne kontrakty | `compact`, `fields`, `max_items`, `evidence_limit`, named/indexed/auto, guards i retry; minimal/legacy edit context; job/publication status | G04–G07; MCP-04–29. Należy zachować uzasadnione różnice semantyczne. |
| Nieustalony autorytet | Historical report vs LIVE overlay, registry vs canonical generation, report vs source, runtime trace vs profile, raw vs canonical facts | MCP-01, 09–11, 17–20, 25–29; wymagane jawne binding/provenance albo UNKNOWN. |
| Wymaga rozszerzenia | Field catalog, selective acquisition/IPC, lossless transport, get_live_events, exact report identity, source binding | G01, G07–G10, G12; szczegółowy kontrakt jeszcze niezatwierdzony. |

## Traceability

Każde ustalenie ma własny wiersz i przypisanie wynikające z jego treści. Klasyfikacja jest przepisana z rejestru; poziom dowodu podano tylko tam, gdzie został jawnie oznaczony w treści ustalenia. W pozostałych przypadkach obowiązuje kontekst sekcji źródłowej w `audyt MCP.txt`. KEEP zachowuje mechanizm, nie tworzy zadania implementacyjnego. Przy wielowątkowym ustaleniu wskazany R jest obszarem podstawowym, a przecięcia są sprawą audytu szczegółowego.

| ID | Klasyfikacja źródłowa | R | Poziom dowodu | Zakres ustalenia |
|---|---|---|---|---|
| 01.01 | FIX | R01 | nieoznaczony osobno w ustaleniu | brak izolacji raportów repozytoriów o identycznym basename; get_canonical_report ignoruje repo_path. Dowód źródłowy, nie zaobserwowano rzecz… |
| 01.02 | REFINE | R08 | nieoznaczony osobno w ustaleniu | eager load wszystkich sześciu raportów i opcjonalnego cycle_semantics, także przy fields=[]. |
| 01.03 | REFINE | R05 | nieoznaczony osobno w ustaleniu | domyślny wybór sześciu raportów daje preflight 1 541 139 B; all-seven approved 1 575 268 B; nawet structure-only 99 867 B. Guard 50 KiB po m… |
| 01.04 | REFINE | R06 | nieoznaczony osobno w ustaleniu | fields=[] nadal przesyła katalog i rozbudowany LIVE overlay (7026 B w D1); bezwarunkowa diagnostyka i powielane potwierdzenia. |
| 01.05 | REFINE | R01 | nieoznaczony osobno w ustaleniu | historyczne reports oraz bieżący LIVE overlay mają osobne autorytety; czytelnie oddzielić ich rewizje, daty i zakres. Fresh LIVE nie potwier… |
| 01.06 | REFINE | R03 | nieoznaczony osobno w ustaleniu | metadata katalogu: filename/report_path, serialized_bytes/serialized_kib, zbędne available=true; generated_at=null wynika z ograniczonej eks… |
| 01.07 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | cycle_semantics full oznacza pełny zapisany raport, nie pełne kanoniczne fakty; obserwowane 3 krawędzie na SCC przy total 243 i 16. Komponen… |
| 01.08 | REFINE | R05 | nieoznaczony osobno w ustaleniu | złożone zależności parametrów view/component/fields i rozbieżność katalogu z wybraną projekcją rozmiaru. |
| 01.09 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | pomiary resolvera raportów, I/O, dekodowania, selekcji, hydratacji, LIVE overlay, serializacji, guarda; obecny scope summary izolowany. |
| 02.01 | FIX | R05 | nieoznaczony osobno w ustaleniu | brak limitu rozmiaru/paginacji: pełna dokumentacja 29 narzędzi 124 380 B, bez preflight. |
| 02.02 | UNIFY | R04 | nieoznaczony osobno w ustaleniu | osobne autorytety opisów JSON i FastMCP input schema; output_schema wyłączony, ryzyko driftu. |
| 02.03 | EXTEND | R04 | nieoznaczony osobno w ustaleniu | brak kanonicznego katalogu output fields z typami, semantyką, konfiguracją i aktywnymi wartościami. |
| 02.04 | EXTEND | R04 | nieoznaczony osobno w ustaleniu | brak interfejsu odczytu/edycji ustawień, presetów i częściowego zapisu wielu narzędzi w tej ścieżce; nie jest to dowód nieistnienia jakiejko… |
| 02.05 | REFINE | R08 | nieoznaczony osobno w ustaleniu | każdorazowe odczytanie i walidacja index JSON, ponowny odczyt wybranych dokumentów; brak cache/invalidation w tej ścieżce; koszt do pomiaru. |
| 02.06 | REFINE | R04 | nieoznaczony osobno w ustaleniu | powielanie schematu wejściowego w prozie; zachować rzeczywistą semantykę parametrów i interakcje. |
| 02.07 | REFINE | R03 | nieoznaczony osobno w ustaleniu | pełna lista narzędzi i sekcji w odpowiedziach błędów; exact-only bez fuzzy; kolejność kanoniczna zamiast kolejności wyboru. |
| 02.08 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profilowanie rzeczywistego odczytu, walidacji, selekcji i serializacji dokumentacji. |
| 03.01 | FIX | R05 | nieoznaczony osobno w ustaleniu | wszystkie poprawne wywołania w badanej sesji zwracały confirmation_required, również limit=1/after_revision=100; ok. 50 KiB szacunku przy 15… |
| 03.02 | FIX | R05 | nieoznaczony osobno w ustaleniu | brak allow_large_output, fields lub filtra umożliwiającego wykonanie instrukcji retry; agent nie może odzyskać zdarzeń, rewizji ani continui… |
| 03.03 | UNIFY | R06 | nieoznaczony osobno w ustaleniu | nadmiar globalnej diagnostyki oraz bieżących cycle warning views/transition checkpointów; selektywne grupy current state i historycznych eve… |
| 03.04 | REFINE | R08 | nieoznaczony osobno w ustaleniu | dodatkowe IPC dla bieżącego warning view i transitions oraz wrapperowej diagnostyki; podwójna serializacja, koszty niezmierzone. |
| 03.05 | REFINE | R06 | nieoznaczony osobno w ustaleniu | omitted cursor oznacza mixed activity, limit pobiera najwcześniejszy zachowany prefix, mimo sugerowanego recent activity; after_revision dot… |
| 03.06 | REVIEW | R06 | nieoznaczony osobno w ustaleniu | limit eventów i próbki affected_modules 20, diagnostic_changes 3; journal retention 10 000 mixed records jest granicą historii, nie budżetem… |
| 03.07 | EXTEND | R06 | nieoznaczony osobno w ustaleniu | brak jawnego stanu refresh in progress; nie utożsamiać braku eventów ze świeżością ani brakiem ostrzeżeń. |
| 03.08 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profilowanie connect/identity, journal lock i selection, wszystkich IPC, diagnostyki i guarda. Brak udanej odpowiedzi w badanej sesji oznacz… |
| 04.01 | REFINE | R08 | nieoznaczony osobno w ustaleniu | fields i compact działają po pozyskaniu danych; fields=[] zwraca globalną diagnostykę. |
| 04.02 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | compact cap 3; max_items ujemne traktowane jak zero; odzyskanie pełnych list wymaga ponownego zapytania. |
| 04.03 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | brak indexed/auto, paginacji i publicznego allow_large_output; potencjalny guard blocker dla dużego sąsiedztwa (nie zaobserwowany). |
| 04.04 | FIX | R04 | nieoznaczony osobno w ustaleniu | dokumentacja sugeruje odczyt raportów, kod używa canonical state bez odczytu pełnych raportów. |
| 04.05 | REFINE | R07 | nieoznaczony osobno w ustaleniu | wyjaśnić hard-only fan_in/fan_out vs kolekcje HARD+SOFT; różne wartości są prawidłowe, nie usterka obliczenia. |
| 04.06 | VERIFY | R01 | nieoznaczony osobno w ustaleniu | cache query index zależy od root i revision; zachowanie przy zmianach registry bez rewizji niepotwierdzone. |
| 04.07 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler resolvera, cache/registry, target fingerprint, grafu, metryk, projekcji, serializacji; globalną diagnostykę wydzielić. |
| 05.01 | REFINE | R08 | nieoznaczony osobno w ustaleniu | fields=[module] omija closure, ale nadal ładuje registry i pełny katalog; aggregate-only liczy wszystkie per-artifact szczegóły przed ich od… |
| 05.02 | REFINE | R08 | nieoznaczony osobno w ustaleniu | named/indexed candidates budowane i serializowane w auto; również explicit indexed buduje named fallback; część klasyfikacji downstream powt… |
| 05.03 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | brak publicznego zakresu depth/direction/HARD-SOFT, bezstratnej paginacji; ograniczenie zakresu musi być świadome, nie arbitralne. |
| 05.04 | REFINE | R03 | nieoznaczony osobno w ustaleniu | słaby fallback unresolved identity, brak fuzzy sugestii mimo dostępności helpera. |
| 05.05 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | nierówne zasady diagnostyki i rozmiaru w named/indexed (lokalny compact ceiling 64 KiB). Przykład pipeline named estimate 75 575 B, indexed … |
| 05.06 | REFINE | R07 | nieoznaczony osobno w ustaleniu | zero symbol-consumption-seeded radius nie oznacza zero wpływu edycji modułu ani braku cyklu. Wyraźnie oznaczyć zakres reachability. |
| 05.07 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler katalogu, consumption freshness, reverse map/cache closures, klasyfikacji i reprezentacji. |
| 06.01 | FIX | R08 | nieoznaczony osobno w ustaleniu | rebuild reverse adjacency dla każdego direct consumer seed, mimo istnienia jednego reverse map/cache w MCP-05. |
| 06.02 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | downstream pełne identities niedostępne; tylko counts i próbki 5, max_items/representation nie rozszerzają tych danych. |
| 06.03 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | compact cap 3, max_items=30 dotyczy direct consumers; ujemny limit zero. Rozbieżna semantyka compact z MCP-05. |
| 06.04 | REFINE | R05 | nieoznaczony osobno w ustaleniu | auto+full może wymagać dodatkowego wyboru representation; indexed obejmuje tylko direct consumers, nie downstream. |
| 06.05 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | alias/reexport publicznej fasady nie rozwiązywany do origin (zaobserwowano dla contextor.core::build_graph), mimo możliwości lineage. |
| 06.06 | REFINE | R08 | nieoznaczony osobno w ustaleniu | pola i compact późno; pełny scan katalogu, reachability i architektura przed projekcją. Własna klasyfikacja warstw obok MCP-05. |
| 06.07 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | brak allow_large_output i paginacji; możliwy nierozwiązywalny guard; aliases porównywane tekstowo nawet gdy wskazują ten sam artifact. |
| 06.08 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profilowanie kosztu per seed, porównania reprezentacji, katalogu, coverage i projekcji. Zgodność direct consumer sets potwierdzona dla 3 art… |
| 07.01 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | compact limit artefaktów 10 i evidence 3; brak bezstratnej paginacji, limit truncation nie zawsze ma expand; full/null może uderzyć w guard … |
| 07.02 | REFINE | R05 | nieoznaczony osobno w ustaleniu | compact sortuje salience wg liczby konsumentów, full alfabetycznie; zmiana compact zmienia ranking/prefix, nie tylko rozmiar. |
| 07.03 | REFINE | R08 | nieoznaczony osobno w ustaleniu | canonical_symbol_consumers ponownie sprawdza globalną coverage i sortuje/deduplikuje per symbol; do współdzielonego refaktoru kosztu. |
| 07.04 | REFINE | R08 | nieoznaczony osobno w ustaleniu | bez artifacts pomija materializację konsumentów, ale nadal czyta katalog/registry; z artifacts filtr i pola nie chronią przed pozyskaniem/ra… |
| 07.05 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | brak filtrów kind/public, reexport resolution i pełnego nested path; katalog pomija lokalne definicje, nested class/method może utracić pełn… |
| 07.06 | REFINE | R07 | nieoznaczony osobno w ustaleniu | signature nagłówka nie obejmuje dekoratorów, brak source anchors i body; complete_symbol_catalog/data_sources wymagają precyzyjnego scope. |
| 07.07 | UNIFY | R03 | nieoznaczony osobno w ustaleniu | inconsistent not-found/ambiguity/artifact-as-module/stale consumption (w tym plain text); fuzzy suggestions zachować, bez automatycznego wyb… |
| 07.08 | REFINE | R05 | nieoznaczony osobno w ustaleniu | auto compact named, full może zwrócić decision envelope; brak stabilnej kontynuacji związanej z rewizją; missing indexed IDs fail closed. |
| 07.09 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler registry, katalogu, rankingu, per-artifact coverage i materializacji. |
| 08.01 | FIX | R08 | nieoznaczony osobno w ustaleniu | globalny scan wszystkich modułów/deklaracji nawet dla dokładnego ID/qualified identity; registry nie zawęża pierwszego skanu. |
| 08.02 | FIX | R08 | nieoznaczony osobno w ustaleniu | dwukrotna globalna walidacja coverage artifact_consumption dla każdego wyniku przy fresh. |
| 08.03 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | brak rozwiązywania reexportów/bindingów; fuzzy origin nie jest dowodem aliasu; katalog nie obejmuje lokalnych definicji (BindingAudit). |
| 08.04 | FIX | R04 | nieoznaczony osobno w ustaleniu | dokumentacja deklaruje signature, której output nie zawiera. |
| 08.05 | REFINE | R03 | nieoznaczony osobno w ustaleniu | exact leaf ambiguity zwraca wszystkie kandydaty niezależnie od limitu; fuzzy 5 to sztywny limit; zachować kontrolowaną niejednoznaczność. |
| 08.06 | REFINE | R08 | nieoznaczony osobno w ustaleniu | limit redukuje entries, nie scan; evidence_limit nie ogranicza pozyskiwania pełnych konsumentów; fields późne, compact evidence 3. |
| 08.07 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | brak indexed/auto, bezstratnej paginacji, override guarda; słaby redirect dla błędnego rodzaju ID/identity. |
| 08.08 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profilowanie exact/fuzzy resolution, katalogu, coverage, ranking/materializacji i serializacji. |
| 09.01 | FIX | R07 | nieoznaczony osobno w ustaleniu | korzysta z raw per-module artifacts.consumers zamiast canonical artifact_consumption z freshness gate; konkurujące źródło, nie dowiedziono f… |
| 09.02 | UNIFY | R07 | nieoznaczony osobno w ustaleniu | niezależna rekonstrukcja katalogu z symbols zamiast canonical_symbol_catalog; różnice unknown/kind i zakresu; porównać ownerów, nie mechanic… |
| 09.03 | REFINE | R08 | nieoznaczony osobno w ustaleniu | dwa pełne przebiegi modules/artifacts, eager materialization, globalne sortowanie przed exact-first/limit/fields; nieużywany lokalny repo_na… |
| 09.04 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | brak artifact ID, qualified module::symbol, path, reexport i fuzzy; brak artifact ID i signature w wynikach oraz consumer freshness. |
| 09.05 | REVIEW | R03 | nieoznaczony osobno w ustaleniu | exact match wyklucza wszystkie partial; search obejmuje moduły i artefakty, lookup tylko deklaracje; różne sort/ranking, a nie automatycznie… |
| 09.06 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | pusty term match-all, aliasy bez strip, ujemne limity zero, default limit/evidence 20 i compact cap 3; brak kind/public filters. |
| 09.07 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | brak indexed/auto, continuation i paginacji; fields późne, brak override guarda. |
| 09.08 | VERIFY | R01 | nieoznaczony osobno w ustaleniu | związanie registry odczytywanego bez jawnej read_transaction z rewizją stanu nieudowodnione. |
| 09.09 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler skanu, katalogu, consumer facts, rankingu, projekcji. |
| 10.01 | FIX | R05 | nieoznaczony osobno w ustaleniu | implementacja jako escaped JSON string zamiast naturalnego wielowierszowego kodu (prezentacja G15), zachować dosłowny wycinek AST z dekorato… |
| 10.02 | FIX | R07 | nieoznaczony osobno w ustaleniu | jedna kanoniczna identity build_graph, dwie AST deklaracje; ambiguous fail-closed prawidłowo nie zgaduje, lecz retry qualified jest niewykon… |
| 10.03 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | brak globals jako implementation i reexport resolution; ryzyko driftu nested class identity vs locator; brak canonical artifact_id/full_name… |
| 10.04 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | explicit path+leaf omija kanoniczne rozwiązywanie tożsamości; źródło bieżące nie musi być kanonicznym targetem. |
| 10.05 | FIX | R01 | nieoznaczony osobno w ustaleniu | source parse i późniejszy hash to dwa niezwiązane odczyty (TOCTOU hipoteza skutku); verified nie jest dowodem fingerprintu dokładnie parsowa… |
| 10.06 | FIX | R07 | nieoznaczony osobno w ustaleniu | static_context korzysta z raw consumers jak MCP-09, nie canonical consumption gate; signature z osobnego AST producenta, parytet z katalogie… |
| 10.07 | REFINE | R05 | nieoznaczony osobno w ustaleniu | preview/auto 5120 B ogranicza transmisję nie koszt parse/hash; fetch dużego symbolu zatrzymuje 15 KiB guard bez bezstratnej kontynuacji. |
| 10.08 | REFINE | R03 | nieoznaczony osobno w ustaleniu | nieprawidłowy parametr zwraca pełną dokumentację; zwięzły wykonywalny fallback bez flood. |
| 10.09 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler identity/scope, source I/O, AST parse, fingerprint, preview/fetch, serializacja. |
| 11.01 | FIX/REVIEW | R01 | nieoznaczony osobno w ustaleniu | canonical scope resolver i fallback wymagają weryfikacji spójności ścieżek (w tym absolute path); odpowiedź nie akceptuje zwykłej ścieżki ab… |
| 11.02 | REFINE | R08 | nieoznaczony osobno w ustaleniu | dla jednej linii możliwa pełna hydratacja silnika, skan modułów, drugi fallback scan i odczyt całego pliku; koszt liczenia fizycznych linii … |
| 11.03 | FIX | R01 | nieoznaczony osobno w ustaleniu | brak związania aktualnego source text z canonical revision/fingerprint/workspace_sync; parse freshness to inny fakt, brak rewizji/provenance… |
| 11.04 | REFINE | R05 | nieoznaczony osobno w ustaleniu | splitlines/join normalizuje terminatory do LF, usuwa końcowy newline; fizyczna linia a splitlines dla nietypowych separatorów wymaga zachowa… |
| 11.05 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | brak paginacji, wielozakresowości i stabilnego fingerprintu między porcjami; guard pozwala na jawne allow_large_output, nie gwarantuje zmies… |
| 11.06 | REFINE | R05 | nieoznaczony osobno w ustaleniu | naturalny kod zamiast escaped text; oddzielić metadata, zachować wcięcia, puste linie i terminatory według kontraktu. Past EOF poprawnie zwr… |
| 11.07 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler scope lookup, source read/decode/range, serialization/guard/diagnostics. |
| 12.01 | REFINE | R08 | nieoznaczony osobno w ustaleniu | pełny repo-wide odczyt/parsing AST przed dopasowaniem literalnym; obserwacje czasu kilkanaście–kilkadziesiąt sekund, nie benchmark vs grep. |
| 12.02 | EXTEND | R08 | nieoznaczony osobno w ustaleniu | brak scope po ścieżce/katalogu i odpowiedniego zawężenia pracy; wyszukiwanie tylko canonical Python scope, nie ogólny grep. |
| 12.03 | FIX | R07 | nieoznaczony osobno w ustaleniu | dwa wystąpienia na jednej linii dają jeden numer matched_lines; brak offsetów mimo dokumentacji. |
| 12.04 | REFINE | R07 | nieoznaczony osobno w ustaleniu | nakładające się logiczne spany powielają tę samą linię; total_matches liczy spany, nie substring occurrences ani unikalne linie; zachować od… |
| 12.05 | REFINE | R05 | nieoznaczony osobno w ustaleniu | line_map dla >20 linii skraca niepasujące linie i może rozbijać operatory/stringi; 73 rekordy mogą być bardziej hałaśliwe od całego kodu; ni… |
| 12.06 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | brak bezstratnej kontynuacji ponad limit/guard; limit20 szerokiego def zwrócił 3/20 z estimate 53 962 B, pojedynczy span 66 934 B zatrzymał … |
| 12.07 | FIX/REFINE | R05 | nieoznaczony osobno w ustaleniu | expand nie jest związane z wersją źródła; odczyt w innym wywołaniu może dotyczyć zmienionego pliku; argument repo trzeba zachować. |
| 12.08 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler repo enumeration, read/parse, matching/spans, sort/dedup, line_map/preview, output bounding. Zachować logiczne zakresy, które stano… |
| 13.01 | FIX | R01 | nieoznaczony osobno w ustaleniu | minimal i legacy mają różne kontrakty tożsamości, facts i freshness; nie są tylko dwoma rozmiarami tej samej odpowiedzi. Legacy nie przyjmuj… |
| 13.02 | FIX | R07 | nieoznaczony osobno w ustaleniu | minimal automatycznie wybiera kandydatów przy ambiguous basename/leaf: graph.py wskazał inny moduł, get_mcp_documentation wybrał jeden artef… |
| 13.03 | FIX | R05 | nieoznaczony osobno w ustaleniu | minimal ignoruje fields; max_items=None nadal sample5; ujemny limit bez walidacji uruchomił guard, którego retry nie da się wykonać w minima… |
| 13.04 | FIX | R01 | nieoznaczony osobno w ustaleniu | minimal tylko live_revision, bez workspace_sync/family freshness jak legacy; nie wolno wnioskować verified. |
| 13.05 | REFINE | R07 | nieoznaczony osobno w ustaleniu | tests_covering to statyczna reverse HARD+SOFT reachability do depth6, nie pytest coverage; minimal gubi evidence_path/distance/depth/scope. … |
| 13.06 | VERIFY | R03 | nieoznaczony osobno w ustaleniu | dokładne zachowanie unavailable graph vs empty w obu widokach; raport potwierdza fail-closed minimal, nie należy bez dodatkowego dowodu dekl… |
| 13.07 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | limity depth6/sample5, brak paginacji i odzyskania pełnych wyników minimal; legacy expand może uderzyć w guard bez escape. |
| 13.08 | REFINE | R07 | nieoznaczony osobno w ustaleniu | module consumers i transitive reachability różne od symbol consumption; public_api to leksykalna powierzchnia modułu, nie eksport fasady ani… |
| 13.09 | REFINE | R03 | nieoznaczony osobno w ustaleniu | niejednolity error/typo fallback (puste suggestions, plain text); poprawny artifact redirect zachować. |
| 13.10 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler resolution, graph/test BFS, layer/risk, kanoniczny katalog, oba widoki i guard. |
| 14.01 | FIX | R07 | nieoznaczony osobno w ustaleniu | utrata odrębnych call occurrences na tej samej linii: SymbolVisitor zapisuje (callee,line,caller), SymbolCallFact i klucz krawędzi bez col_o… |
| 14.02 | REFINE | R05 | nieoznaczony osobno w ustaleniu | nadmiar powtarzanych caller/callee/kind/depth; grupowanie wierszy może być bezstratne wyłącznie przy zachowaniu identity wystąpień (42 edges… |
| 14.03 | REFINE | R05 | nieoznaczony osobno w ustaleniu | rekurencyjna krawędź powtarzana w obu widokach, globalnie liczona raz; globalny prefix max_items może wyzerować items jednego kierunku mimo … |
| 14.04 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | intra-module scope, brak reexport resolution/unique leaf resolver, pełnych source spanów/kolumn; nie mylić call graph z artifact consumer gr… |
| 14.05 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | brak bezstratnej paginacji, expand częściowy i ponownie pobiera prefix; depth jest jawnym zakresem semantycznym, nie automatycznym limitem r… |
| 14.06 | FIX/VERIFY | R05 | nieoznaczony osobno w ustaleniu | guard/auto-bounding może utracić freshness; named ceiling 50 KiB nieprzekraczalny samą flagą; D1 nie wywołał guard w LIVE. Sprawdzić docelow… |
| 14.07 | REFINE | R08 | nieoznaczony osobno w ustaleniu | oba candidates do size negotiation, niepotrzebna praca w explicit mode do sprawdzenia; zachować udowodnioną równoważność named/indexed. |
| 14.08 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler resolution, canonical calls, BFS, dedup/representation, serialization/guard. |
| 15.01 | FIX | R08 | nieoznaczony osobno w ustaleniu | pełne SymbolLineageFacts materializowane przed wyborem sekcji i przesyłane przez IPC jako SelectedSymbolLineageFacts.facts nawet dla jednej … |
| 15.02 | REFINE | R08 | nieoznaczony osobno w ustaleniu | budowanie named/indexed candidates również przy jawnej reprezentacji, pełnych payloadów dla preview i ponownie przy auto→preview; koszt nazw… |
| 15.03 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | brak paginacji wewnątrz sekcji; pojedyncze bindings estimate 548 279 B wobec 15 360 B guardu; retry z mniejszą liczbą sekcji niemożliwe przy… |
| 15.04 | REFINE | R05 | nieoznaczony osobno w ustaleniu | named/indexed różnią się tylko kodowaniem semantic endpoints; dla facade interface warianty równe semantycznie, bez rzeczywistych indexed en… |
| 15.05 | REFINE | R05 | nieoznaczony osobno w ustaleniu | powielone flow IDs: unresolved_dynamic_boundaries vs główne relacje, interface.default_flows vs parameter_flows, możliwe connections vs lexi… |
| 15.06 | VERIFY | R07 | nieoznaczony osobno w ustaleniu | has_default=false i puste default_flows dla ContextorFacade.analyze_project mimo parametrów domyślnych w kodzie; complete=true. Rozróżnić de… |
| 15.07 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | interface/definitions/occurrence IDs bez pełnych source anchors w niektórych widokach, ograniczony manifest/provenance; complete=false/scope… |
| 15.08 | REFINE | R03 | nieoznaczony osobno w ustaleniu | guard gubi target/revision, globalne diagnostics niezwiązane z query; invalid section/empty fetch/preview conflict powinny wskazywać prawidł… |
| 15.09 | REVIEW | R08 | nieoznaczony osobno w ustaleniu | pełne materializowane lineage vs osobny contextor_fact_lineage; decyzja o usunięciu tego drugiego lub konsolidacji w get_symbol_lineage pozo… |
| 15.10 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler narrow LIVE query, source/owner slice selection, materializacji sekcji, origin/name resolution, IPC, obu candidates, preview/guard.… |
| 16.01 | FIX | R02 | nieoznaczony osobno w ustaleniu | zapis analysis_jobs w analizowanym repo mimo deklaracji read-only (zapis raportów poza repo to odrębna kwestia). |
| 16.02 | EXTEND | R02 | nieoznaczony osobno w ustaleniu | brak ustalonej polityki retencji jobów; brak usuwania w analysis_jobs.py, nie przesądzać o wszystkich innych konsumentach. |
| 16.03 | FIX | R02 | nieoznaczony osobno w ustaleniu | brak cleanupu .tmp po ostatecznej porażce os.replace. |
| 16.04 | EXTEND | R02 | nieoznaczony osobno w ustaleniu | brak żądanych excludes w publicznym rekordzie. |
| 16.05 | EXTEND | R02 | nieoznaczony osobno w ustaleniu | brak informacji o faktycznych wykluczeniach; skipped_python_files to błędy/pominięcia analizy, nie lista celowych excludes. |
| 16.06 | REFINE | R03 | nieoznaczony osobno w ustaleniu | nadmiar pól null w odpowiedzi queued (22 pola, 13 null w badanym przypadku). |
| 16.07 | REFINE | R02 | nieoznaczony osobno w ustaleniu | metadane protokołu publikacji zbędne domyślnie, lecz potrzebne wewnętrznie do exact receipt/recovery. |
| 16.08 | UNIFY | R03 | nieoznaczony osobno w ustaleniu | niejednolita reprezentacja błędów, np. missing repo plain text. |
| 16.09 | REFINE | R02 | nieoznaczony osobno w ustaleniu | reused=false w statusie nie jest historią reuse; tożsamość requestu zależy od surowej uporządkowanej listy excludes, mimo późniejszej normal… |
| 16.10 | EXTEND | R02 | nieoznaczony osobno w ustaleniu | OSError progress/terminal persistence może być logowany bez informacji agentowi; terminal record może nie odzwierciedlać rzeczywistego końca… |
| 16.11 | REFINE | R02 | nieoznaczony osobno w ustaleniu | rozdzielić wykonanie, trwały snapshot i publikację LIVE; running może obejmować oczekiwanie na globalną blokadę, completed nie oznacza publi… |
| 16.12 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler MCP admission, queued write, worker scheduling, global lock wait, lease, FULL stages, persistence, publish, hydration, verification… |
| 16.13 | REVIEW | R02 | nieoznaczony osobno w ustaleniu | globalna serializacja niezależnych repo w jednym MCP; nie usuwać bez dowodu bezpieczeństwa współdzielonego stanu. |
| 16.14 | UNIFY | R06 | nieoznaczony osobno w ustaleniu | powtarzana globalna diagnostyka. |
| 17.01 | FIX | R02 | nieoznaczony osobno w ustaleniu | ignorowanie nowych excludes przy canonical reuse (runtime: pkg/core.py pozostaje w raportach mimo wykluczenia; cztery raporty identyczne baj… |
| 17.02 | FIX | R02 | nieoznaczony osobno w ustaleniu | utrata coverage źródłowego FULL przez skipped_files=[]. |
| 17.03 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | soft edges przekraczające granicę warstwy nie są materializowane; hard boundary rozdzielone internal/inbound/outbound, soft tylko internal. |
| 17.04 | VERIFY | R01 | nieoznaczony osobno w ustaleniu | możliwe rozszerzenie zakresu o historyczne module identities z registry.list_modules; kontrakt aktywnych wpisów do sprawdzenia. |
| 17.05 | FIX | R02 | nieoznaczony osobno w ustaleniu | skipped files dopasowywane do istniejących layer modules, błąd składni niezindeksowanego pliku może nie trafić do warstwy. |
| 17.06 | FIX | R01 | nieoznaczony osobno w ustaleniu | wrapper authoritative state ma revision=0 dla snapshot branch; nie traktować jako rzeczywistej rewizji snapshotu. |
| 17.07 | FIX | R02 | nieoznaczony osobno w ustaleniu | worker gubi zwracany pattern raportów. |
| 17.08 | FIX | R01 | nieoznaczony osobno w ustaleniu | kolizje raportów przy identycznym basename warstwy/repo; timestamp sekundowy też może kolidować. |
| 17.09 | REVIEW | R02 | nieoznaczony osobno w ustaleniu | brak atomowości pakietu raportów, możliwe mieszane generacje przy częściowym błędzie; atomowość pliku nie jest atomowością pakietu. |
| 17.10 | EXTEND | R02 | nieoznaczony osobno w ustaleniu | brak powiązania raportów z job_id i source revision oraz zastosowanymi excludes. |
| 17.11 | REFINE | R02 | nieoznaczony osobno w ustaleniu | walidacja outside/root po admission; istniejący outside przyjęty, następnie failed (runtime). |
| 17.12 | FIX | R02 | nieoznaczony osobno w ustaleniu | niekanonizowana tożsamość ścieżki warstwy przed admission; aliasy mogą różnić reuse. |
| 17.13 | EXTEND | R02 | nieoznaczony osobno w ustaleniu | brak provenance/freshness, dokładnego scope i actual excludes w publicznym wyniku; reuse nie sprawdza wszystkich hashy workspace. |
| 17.14 | REVIEW | R08 | nieoznaczony osobno w ustaleniu | ponowne global metrics/debt/hotspots przed slicing, registry writes i compaction; warstwa nie jest wyłącznie lokalnym analizatorem, fallback… |
| 17.15 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler canonical resolution, reuse/fallback, indexing/graph, metrics/debt, artifact projection, compaction, slicing, pipeline i writes. |
| 18.01 | FIX | R07 | nieoznaczony osobno w ustaleniu | hardcode ImportContextBuilder key.replace("core.", "contextor.core."), może klasyfikować zewnętrzne importy jako wewnętrzne w innym projekci… |
| 18.02 | FIX | R02 | nieoznaczony osobno w ustaleniu | ignorowanie excludes przy state_only/hydrated, wykluczony target nadal analizowany; fallback stosuje excludes. |
| 18.03 | FIX | R02 | nieoznaczony osobno w ustaleniu | MCP nie przekazuje publication_result i zwraca not_applicable mimo możliwej rzeczywistej publikacji LIVE; nie rozróżnia sukcesu, recovery, f… |
| 18.04 | FIX | R02 | nieoznaczony osobno w ustaleniu | gubi zwróconą ścieżkę JSON i tożsamość pakietu raportów. |
| 18.05 | FIX | R07 | nieoznaczony osobno w ustaleniu | brak target_module_id → scope_modules=None → niesfiltrowane artifact data/hard edges mimo scope=single_file. |
| 18.06 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | bieżące AST targetu + potentially stale global context; has_changed sprawdza tylko target; brak global workspace verification. |
| 18.07 | FIX | R02 | nieoznaczony osobno w ustaleniu | hydrated bez LIVE: commit RAM, warunkowy zapis registry, FileState RAM, ale brak trwałego FileState/snapshot save; możliwość niespójności re… |
| 18.08 | FIX | R01 | nieoznaczony osobno w ustaleniu | kolizje single_<slug> między repozytoriami, snapshot basename i sekunda; dotted slug usuwa niektóre wewnątrzrepozytoryjne kolizje stem, nie … |
| 18.09 | FIX | R02 | nieoznaczony osobno w ustaleniu | graph_analytics exception przechwytywany; zwykły open(w), możliwy stary/niepełny raport obok nowego JSON/MD, a status completed. |
| 18.10 | EXTEND | R02 | nieoznaczony osobno w ustaleniu | brak informacji o ścieżce state_only/hydrated/fallback, update status, scope, source/revision, pokryciu i wyniku publikacji. |
| 18.11 | REVIEW | R08 | nieoznaczony osobno w ustaleniu | ponowne obliczenia globalnych metryk/hotspots i wielu deep-context builderów, także po canonical reuse. |
| 18.12 | DISCOVERY | R05 | nieoznaczony osobno w ustaleniu | pełna inwentaryzacja limitów transitive helpers nieukończona: sampling 80, cluster 25 w graph analytics, aktywacja dla konkretnego single-fi… |
| 18.13 | EXTEND | R02 | nieoznaczony osobno w ustaleniu | brak powiązania raportów z rewizją i jobem. |
| 18.14 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler trzech ścieżek: canonical resolution/eligibility/fingerprint, hydration/update/publish, fallback indexing/graph, deep context, comp… |
| 18.15 | VERIFY | R07 | nieoznaczony osobno w ustaleniu | _collision_applies_to_module dopasowuje substring/suffix; potencjalne fałszywe przypisanie kolizji, kontrprzykład niepotwierdzony. |
| 18.16 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | konkurujące źródła facts w fallback: SymbolContext canonical current vs extract_file_symbols/find_symbol_usage/build_symbol_index/references… |
| 18.17 | REFINE | R08 | nieoznaczony osobno w ustaleniu | powielanie faktów w JSON, llm_summary, MD; graph analytics to dodatkowe obliczenie, nie tylko projekcja; rozdzielić reprezentację i obliczen… |
| 18.18 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | arbitralne progi radius>15, complexity>5 i domyślna porada o stabilności; heurystyki, nie reguły semantyki Python. |
| 18.19 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | pomiary każdego z 15 builderów (ModuleIntent, Symbol, Import, Semantic, Function, State, Architecture, ApiSurface, ImportUsers, Git, PublicA… |
| 18.20 | REVIEW | R07 | UNKNOWN | brak użycia semantic lineage w deep report; odmienny zakres, nie wymuszać połączenia bez decyzji. |
| 19.01 | FIX | R01 | nieoznaczony osobno w ustaleniu | historyczny skipped list i aktualne LIVE/cache collisions/cycles bez revision binding; mieszanie temporalnych autorytetów. |
| 19.02 | FIX | R01 | nieoznaczony osobno w ustaleniu | fresh w enrichment historycznej liczby syntax errors nie oznacza świeżości workspace/aktualnej rewizji. |
| 19.03 | UNIFY | R06 | nieoznaczony osobno w ustaleniu | globalny injector dodaje diagnostykę do not_found, ambiguous, failed/interrupted/rejected; niepotrzebny transport/praca. Przy invalid ID pon… |
| 19.04 | REMOVE | R06 | nieoznaczony osobno w ustaleniu | powielony diagnostics_attention_required/nested attention_required; false przy niedostępnych rodzinach nie dowodzi braku usterek. |
| 19.05 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | wybór latest według mtime, historyczna reconciliation może zmienić latest; active ma pierwszeństwo, unverifiable foreign owner to active can… |
| 19.06 | REFINE | R08 | nieoznaczony osobno w ustaleniu | skan wszystkich JSON i process probes, przy zero active drugi scan/sort O(N log N); repeated reads/probes; stat failure w latest sort nieobs… |
| 19.07 | FIX | R05 | nieoznaczony osobno w ustaleniu | ambiguous_job limit 5, brak dostępu do dalszych ID. |
| 19.08 | FIX | R03 | nieoznaczony osobno w ustaleniu | invalid/empty ID, missing, corrupt/unreadable rekord mogą dać identyczne not_found; brak czytelnego fallback. |
| 19.09 | UNIFY | R02 | nieoznaczony osobno w ustaleniu | interrupted write fail zwraca ostrzeżenie, recovered mutation ID write fail ignorowany, exact receipt final write fail propaguje wyjątek; ro… |
| 19.10 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | unverified_authority_changed zwracany bez zapisu; explicit job_id wymagany do reconciliation publikacji, no-ID może pozostać pending. Zachow… |
| 19.11 | REVIEW | R08 | nieoznaczony osobno w ustaleniu | współbieżni czytelnicy niezależnie weryfikują i zapisują receipt, bez single-flight; brak dowodu rzeczywistego wyścigu w eksperymencie. |
| 19.12 | FIX | R05 | nieoznaczony osobno w ustaleniu | auto-bounded odbudowuje public_job bez diagnostics_summary i attention flag. |
| 19.13 | FIX | R05 | nieoznaczony osobno w ustaleniu | retry allow_large_output nie usuwa max_skipped_files; aby odzyskać wszystkie wymagane również None, jeśli pierwotny limit był skończony. |
| 19.14 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | default 10 skipped files, ujemne/0 dają puste items, brak walidacji; count po pełnej materializacji; syntax_error_count rozpoznawany po tekś… |
| 19.15 | EXTEND | R05 | nieoznaczony osobno w ustaleniu | brak pagination; ambiguous branch wraca przed tool-local guardem, wrapper ma własny guard. |
| 19.16 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler history scan, process probes, reconciliation, connect, receipt/authority, write, diagnostics, projection/bounding; odróżnić simple … |
| 19.17 | REFINE | R03 | nieoznaczony osobno w ustaleniu | reused=false z defaultu public_job nie dowodzi, czy request był reused. |
| 20.01 | FIX | R02 | nieoznaczony osobno w ustaleniu | po skutecznym commicie błąd hydration/diff/projection może dać ERROR; agent nie rozróżnia wyniku mutacji od błędu odpowiedzi, powtórzenie mo… |
| 20.02 | FIX | R02 | nieoznaczony osobno w ustaleniu | signatures.get porównuje asymetryczną dostępność, następnie indeksuje oba dict bezpiecznie tylko gdy oba klucze istnieją; możliwy KeyError p… |
| 20.03 | FIX | R01 | nieoznaczony osobno w ustaleniu | brak gwarancji porównania sąsiednich rewizji old/new artifacts w LIVE; initial cached state i remote update mogą dotyczyć różnych generacji/… |
| 20.04 | FIX | R02 | nieoznaczony osobno w ustaleniu | post-LIVE cold migration ma exact revision check, warm refresh nie ma równoważnego jawnego sprawdzenia w tej funkcji. |
| 20.05 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | semantic_diff obejmuje wąskie name/signature/body facts, nie pełny semantic diff; decorators, class bases, global values, side effects, nest… |
| 20.06 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | unia nazw classes/functions/methods/globals bez kategorii; Class.method i brak pełnej nested identity. Nie utożsamiać nazw z kanoniczną iden… |
| 20.07 | REFINE | R07 | nieoznaczony osobno w ustaleniu | unconditional body_only_changes_tracked=true, brak fingerprints po którejkolwiek stronie pomija body change. |
| 20.08 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | brak error/location syntax diagnostics z IncrementalUpdateResult; statusy obejmują DELETED/RECOVERED obok UPDATED/UNCHANGED/SYNTAX_ERROR/ERR… |
| 20.09 | EXTEND | R01 | nieoznaczony osobno w ustaleniu | brak before/after revision, provenance, authority, resync_required i pełnego evidence scope/commit receipt; affected_modules empty może ozna… |
| 20.10 | REFINE | R01 | nieoznaczony osobno w ustaleniu | live_state_persisted=true w LIVE po remote ok i w lokalnej ścieżce po exact snapshot save; nie ta sama gwarancja ani dowód istnienia LIVE. |
| 20.11 | REVIEW | R02 | nieoznaczony osobno w ustaleniu | brak kontroli excludes przed update; ręczna aktualizacja wykluczonego .py może wprowadzić go do modelu. |
| 20.12 | FIX | R03 | nieoznaczony osobno w ustaleniu | get_or_init_engine i część walidacji poza try; wyjątki mogą wyjść bez struktury błędu. |
| 20.13 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | max_items=30, compact cap3 niezależnie od budżetu; None, 0, ujemne niespójne. |
| 20.14 | FIX | R05 | nieoznaczony osobno w ustaleniu | nieograniczone kolekcje delta, brak końcowego byte guard przy niepustej fields. |
| 20.15 | REFINE | R08 | nieoznaczony osobno w ustaleniu | fields to późna projekcja; wszystkie fakty obliczane wcześniej. |
| 20.16 | FIX | R02 | nieoznaczony osobno w ustaleniu | fields=[] może wykonać mutację, a zwrócić {} lub samą diagnostykę; można wyprojektować status i commit. |
| 20.17 | FIX | R05 | nieoznaczony osobno w ustaleniu | brak własnego guarda i allow_large_output; niepuste fields omija injector i jego guard, zwykła duża odpowiedź może zostać zatrzymana po muta… |
| 20.18 | EXTEND | R02 | nieoznaczony osobno w ustaleniu | brak niemutującego pobrania rozszerzonego wyniku tej samej operacji; retry z większym limitem nie powinno ponawiać commitu. |
| 20.19 | REFINE | R03 | nieoznaczony osobno w ustaleniu | affected_symbols powiela listy component diffs, wiele totals/truncated; zachować jednoznaczne liczniki i kompletność. |
| 20.20 | REFINE | R10 | nieoznaczony osobno w ustaleniu | runtime_restart_required=false dotyczy targetu i import-time fingerprintów domeny MCP, nie aktualności całego backendu. Początkowa enumeracj… |
| 20.21 | UNIFY | R02 | nieoznaczony osobno w ustaleniu | osobne orkiestracje incremental update w single_file i update_file; single-file omija lokalną exact snapshot transakcję i część authority/ro… |
| 20.22 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | profiler input/hydration/connect, admission/cache/domain waits, baseline, clone/checkpoint, update (różne statusy), persist/rollback, LIVE r… |
| 21.01 | FIX | R07 | nieoznaczony osobno w ustaleniu | Projektowy hardcode _LAYER_RULES |
| 21.02 | FIX | R07 | nieoznaczony osobno w ustaleniu | Hardkodowana polityka _LAYER_ORDER |
| 21.03 | FIX | R07 | nieoznaczony osobno w ustaleniu | Domyślna klasyfikacja adapter |
| 21.04 | FIX | R07 | nieoznaczony osobno w ustaleniu | Propagacja hardcode do innych faktów |
| 21.05 | FIX | R07 | nieoznaczony osobno w ustaleniu | Niejednoznaczne dopasowanie prefiksów |
| 21.06 | FIX | R07 | nieoznaczony osobno w ustaleniu | Nierównoważne boundary_violations |
| 21.07 | FIX | R07 | nieoznaczony osobno w ustaleniu | Nierównoważne dependency_types |
| 21.08 | FIX | R07 | nieoznaczony osobno w ustaleniu | Brak polityki dla granicy targetu |
| 21.09 | FIX | R01 | nieoznaczony osobno w ustaleniu | Kolizje tożsamości raportów |
| 21.10 | FIX | R01 | nieoznaczony osobno w ustaleniu | Historyczny raport ma pierwszeństwo |
| 21.11 | FIX | R01 | nieoznaczony osobno w ustaleniu | Nieprawidłowa etykieta provenance |
| 21.12 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak kontroli świeżości grafu |
| 21.13 | FIX | R01 | nieoznaczony osobno w ustaleniu | Historyczne IDs a aktualny registry |
| 21.14 | FIX | R01 | nieoznaczony osobno w ustaleniu | Fałszywe ids_resolved=true |
| 21.15 | FIX | R03 | nieoznaczony osobno w ustaleniu | Nierównoważny summary fallback |
| 21.16 | FIX | R07 | nieoznaczony osobno w ustaleniu | Utrata semantyki ścieżki |
| 21.17 | UNIFY | R03 | nieoznaczony osobno w ustaleniu | Walidacja zależna od ścieżki |
| 21.18 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Algorytm klastrowania |
| 21.19 | FIX | R07 | nieoznaczony osobno w ustaleniu | Trwała utrata członków klastrów |
| 21.20 | FIX | R07 | nieoznaczony osobno w ustaleniu | Trwała utrata wspólnych artefaktów |
| 21.21 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Canonical cluster reuse |
| 21.22 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Niejednoznaczna kompletność |
| 21.23 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | Arbitralne limity outputu |
| 21.24 | FIX | R05 | nieoznaczony osobno w ustaleniu | Niepełne expand i output guard |
| 21.25 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Późna projekcja |
| 21.26 | UNIFY | R06 | nieoznaczony osobno w ustaleniu | Diagnostyka globalna |
| 21.27 | EXTEND | R01 | nieoznaczony osobno w ustaleniu | Brak provenance i scope |
| 21.28 | REFINE | R05 | nieoznaczony osobno w ustaleniu | Redundancja layer/report_layer |
| 21.29 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | Profiler |
| 22.01 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak wiarygodnej tożsamości baseline |
| 22.02 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak powiązania generacji modelu |
| 22.03 | FIX | R01 | nieoznaczony osobno w ustaleniu | Nieudowodniona ciągłość porównania |
| 22.04 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak kontroli porównywalności zakresu |
| 22.05 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Brak kontroli porównywalności schematów |
| 22.06 | FIX | R01 | nieoznaczony osobno w ustaleniu | Niespójność generacji raportów |
| 22.07 | FIX | R02 | nieoznaczony osobno w ustaleniu | Pozostawienie starego report_diff |
| 22.08 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Alternatywny supplied diff_report |
| 22.09 | FIX | R03 | nieoznaczony osobno w ustaleniu | Brak danych interpretowany jako zero |
| 22.10 | FIX | R03 | nieoznaczony osobno w ustaleniu | Brak raportu interpretowany jako pusta kolekcja |
| 22.11 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Niepełny zakres porównania |
| 22.12 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | Brak porównania tożsamości modułów |
| 22.13 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | Brak porównania topologii |
| 22.14 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | Brak porównania składu warstw |
| 22.15 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | Brak tożsamości cykli |
| 22.16 | FIX | R07 | nieoznaczony osobno w ustaleniu | Niezgodność dokumentacji hotspotów |
| 22.17 | EXTEND | R07 | nieoznaczony osobno w ustaleniu | Pominięte rodziny faktów |
| 22.18 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Heurystyka detect_regression |
| 22.19 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Niejednoznaczne UNCHANGED |
| 22.20 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Zaokrąglenie przed klasyfikacją |
| 22.21 | REVIEW | R05 | nieoznaczony osobno w ustaleniu | Redundancja projekcji report_diff |
| 22.22 | UNIFY | R04 | nieoznaczony osobno w ustaleniu | Niestabilna biblioteka pól |
| 22.23 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | Arbitralne ograniczenia transmisji |
| 22.24 | FIX | R05 | nieoznaczony osobno w ustaleniu | Niepełna ochrona rozmiaru |
| 22.25 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Późna projekcja |
| 22.26 | UNIFY | R06 | nieoznaczony osobno w ustaleniu | Bieżąca diagnostyka w historycznym diff |
| 22.27 | UNIFY | R03 | nieoznaczony osobno w ustaleniu | Niejednoznaczne błędy |
| 22.28 | EXTEND | R01 | nieoznaczony osobno w ustaleniu | Brak provenance i coverage |
| 22.29 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | Profiler |
| 23.01 | REFINE | R04 | nieoznaczony osobno w ustaleniu | Nazwa i rzeczywisty zakres narzędzia |
| 23.02 | UNIFY | R04 | nieoznaczony osobno w ustaleniu | Powielone katalogi wersji |
| 23.03 | UNIFY | R04 | nieoznaczony osobno w ustaleniu | Niepełna centralizacja kontraktu |
| 23.04 | FIX | R04 | nieoznaczony osobno w ustaleniu | Niezgodne required_request_fields |
| 23.05 | FIX | R04 | nieoznaczony osobno w ustaleniu | Niepełna deklaracja parametrów V1.0 |
| 23.06 | FIX | R04 | nieoznaczony osobno w ustaleniu | Niepoprawne przykłady dokumentacji |
| 23.07 | REFINE | R04 | nieoznaczony osobno w ustaleniu | Rozbieżna obsługa wersji |
| 23.08 | EXTEND | R04 | nieoznaczony osobno w ustaleniu | Niepełna gramatyka zapytań |
| 23.09 | EXTEND | R04 | nieoznaczony osobno w ustaleniu | Brak struktury ImportRef |
| 23.10 | FIX | R04 | nieoznaczony osobno w ustaleniu | Niepełna definicja kind=ambiguous |
| 23.11 | REVIEW | R03 | nieoznaczony osobno w ustaleniu | Legacy artifact projection |
| 23.12 | FIX | R03 | nieoznaczony osobno w ustaleniu | Consumer availability i brak danych |
| 23.13 | REVIEW | R04 | nieoznaczony osobno w ustaleniu | Tożsamość modułów i artefaktów |
| 23.14 | EXTEND | R03 | nieoznaczony osobno w ustaleniu | Brak kontraktu freshness |
| 23.15 | REVIEW | R04 | nieoznaczony osobno w ustaleniu | Ograniczony zakres języka |
| 23.16 | UNIFY | R04 | nieoznaczony osobno w ustaleniu | Ograniczenia liczby wyników |
| 23.17 | REVIEW | R04 | nieoznaczony osobno w ustaleniu | Ograniczenia zasobów zapytania |
| 23.18 | REVIEW | R04 | nieoznaczony osobno w ustaleniu | Mutowalność katalogu kontraktu |
| 23.19 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Redundancja reprezentacji |
| 23.20 | EXTEND | R04 | nieoznaczony osobno w ustaleniu | Brak selektywnego discovery |
| 23.21 | FIX | R05 | nieoznaczony osobno w ustaleniu | Brak wspólnej ochrony outputu |
| 23.22 | EXTEND | R03 | nieoznaczony osobno w ustaleniu | LLM fallback completeness |
| 23.23 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | Profiler |
| 24.01 | FIX | R07 | nieoznaczony osobno w ustaleniu | Projektowy hardcode konsumentów |
| 24.02 | FIX | R08 | nieoznaczony osobno w ustaleniu | Pozyskanie engine przed walidacją |
| 24.03 | FIX | R04 | nieoznaczony osobno w ustaleniu | AssertionError dla null version |
| 24.04 | FIX | R04 | nieoznaczony osobno w ustaleniu | TypeError dla niehashowalnych wersji |
| 24.05 | REVIEW | R04 | nieoznaczony osobno w ustaleniu | Kolejność kontroli request budget |
| 24.06 | FIX | R03 | nieoznaczony osobno w ustaleniu | Niejednoznaczna niedostępność modelu |
| 24.07 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak provenance i revision |
| 24.08 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Spójność współbieżnego odczytu |
| 24.09 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak kontroli family freshness |
| 24.10 | FIX | R01 | nieoznaczony osobno w ustaleniu | Freshness sprawdzana po filtracji |
| 24.11 | REVIEW | R03 | nieoznaczony osobno w ustaleniu | Zakres fail-closed freshness |
| 24.12 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Domyślna module parse truth |
| 24.13 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak freshness konsumentów |
| 24.14 | FIX | R03 | nieoznaczony osobno w ustaleniu | Brak grafu a pusty wynik |
| 24.15 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Semantyka negative results |
| 24.16 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Legacy consumer projection |
| 24.17 | FIX | R07 | nieoznaczony osobno w ustaleniu | Niespójność count/list |
| 24.18 | FIX | R07 | nieoznaczony osobno w ustaleniu | Nieuzasadnione consumers_truncated=false |
| 24.19 | UNIFY | R01 | nieoznaczony osobno w ustaleniu | Niespójne systemy tożsamości |
| 24.20 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Eager materialization |
| 24.21 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Brak selektywności pól |
| 24.22 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Powtarzane freshness checks |
| 24.23 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | Arbitralne ograniczenia transmisji |
| 24.24 | FIX | R05 | nieoznaczony osobno w ustaleniu | Brak kompletnej kontynuacji |
| 24.25 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Expand powtarza całe zapytanie |
| 24.26 | UNIFY | R06 | nieoznaczony osobno w ustaleniu | Globalna diagnostyka |
| 24.27 | EXTEND | R04 | nieoznaczony osobno w ustaleniu | Output contract i LLM fallback |
| 24.28 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | Profiler |
| 25.01 | FIX CRITICAL | R01 | nieoznaczony osobno w ustaleniu | Cross-repository false facts |
| 25.02 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak zgodności definer/artifact identity |
| 25.03 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak admission kontraktu raportu |
| 25.04 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak tożsamości generacji producenta |
| 25.05 | FIX | R01 | nieoznaczony osobno w ustaleniu | Historyczna interpretacja aktualnym registry |
| 25.06 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Active/recovery precedence |
| 25.07 | FIX | R01 | nieoznaczony osobno w ustaleniu | Mieszanie historycznych i aktualnych paths |
| 25.08 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Niejednoznaczna authority acquisition |
| 25.09 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Zakres compact report |
| 25.10 | REVIEW | R03 | nieoznaczony osobno w ustaleniu | Zakres zachowanych faktów |
| 25.11 | FIX | R07 | nieoznaczony osobno w ustaleniu | Public API jako heurystyka nazewnicza |
| 25.12 | FIX | R03 | nieoznaczony osobno w ustaleniu | Nierozpoznane ID a public API filter |
| 25.13 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Ranking resolvera |
| 25.14 | KEEP | R01 | nieoznaczony osobno w ustaleniu | Jawna niejednoznaczność resolvera |
| 25.15 | FIX | R01 | nieoznaczony osobno w ustaleniu | Identity resolution a block availability |
| 25.16 | FIX | R07 | nieoznaczony osobno w ustaleniu | Utrata nierozpoznanych bloków |
| 25.17 | FIX | R07 | nieoznaczony osobno w ustaleniu | Utrata nierozpoznanych referencji |
| 25.18 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Typowanie nested usage references |
| 25.19 | FIX | R03 | nieoznaczony osobno w ustaleniu | Niepełne znaczenie total_artifact_count |
| 25.20 | FIX | R03 | nieoznaczony osobno w ustaleniu | Niespójność count i nested truncation |
| 25.21 | FIX | R03 | nieoznaczony osobno w ustaleniu | Niepełna agregacja diagnostics |
| 25.22 | FIX | R05 | nieoznaczony osobno w ustaleniu | Representation scope parity |
| 25.23 | UNIFY | R08 | nieoznaczony osobno w ustaleniu | Powielona implementacja outputu |
| 25.24 | REFINE | R05 | nieoznaczony osobno w ustaleniu | Niepełna kontrola auto parity |
| 25.25 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Eager report acquisition |
| 25.26 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Eager catalog i resolver |
| 25.27 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Wielokrotne kopiowanie i rewrite |
| 25.28 | REFINE | R05 | nieoznaczony osobno w ustaleniu | Redundancja representation negotiation |
| 25.29 | FIX | R01 | nieoznaczony osobno w ustaleniu | Nieograniczona ambiguity |
| 25.30 | FIX | R05 | nieoznaczony osobno w ustaleniu | Nieograniczone selection i diagnostics |
| 25.31 | UNIFY | R05 | nieoznaczony osobno w ustaleniu | Ograniczenia kolekcji |
| 25.32 | FIX | R05 | nieoznaczony osobno w ustaleniu | Brak rzeczywiście bezstratnego retry |
| 25.33 | FIX | R05 | nieoznaczony osobno w ustaleniu | Brak kompletnej paginacji |
| 25.34 | UNIFY | R06 | nieoznaczony osobno w ustaleniu | Globalna diagnostyka i fields |
| 25.35 | REFINE | R05 | nieoznaczony osobno w ustaleniu | Redundancja identyfikatorów i nazw |
| 25.36 | UNIFY | R03 | nieoznaczony osobno w ustaleniu | Błędy i biblioteka pól |
| 25.37 | EXTEND | R01 | nieoznaczony osobno w ustaleniu | Provenance i completeness |
| 25.38 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | Profiler |
| 26.01 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak walidacji gramatyki ID |
| 26.02 | UNIFY | R01 | nieoznaczony osobno w ustaleniu | Niespójna normalizacja ID |
| 26.03 | FIX | R01 | nieoznaczony osobno w ustaleniu | Whitespace |
| 26.04 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Niejawna deduplikacja kluczy |
| 26.05 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Warianty wielkości liter |
| 26.06 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Koszt pustego wejścia |
| 26.07 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Persistent registry authority |
| 26.08 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak canonical revision |
| 26.09 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak resync_required gate |
| 26.10 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak namespace/generation |
| 26.11 | FIX | R01 | nieoznaczony osobno w ustaleniu | ID nie są globalnie unikalne |
| 26.12 | REFINE | R01 | nieoznaczony osobno w ustaleniu | Znaczenie active |
| 26.13 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Znaczenie recovery |
| 26.14 | FIX | R01 | nieoznaczony osobno w ustaleniu | Niejednoznaczne missing |
| 26.15 | REVIEW | R08 | nieoznaczony osobno w ustaleniu | Fizyczne skutki odczytu |
| 26.16 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Puste fallback structures |
| 26.17 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Współistnienie generacji slotu |
| 26.18 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Restore checkpoint |
| 26.19 | REVIEW | R01 | nieoznaczony osobno w ustaleniu | Rejestracja referencji |
| 26.20 | FIX | R01 | nieoznaczony osobno w ustaleniu | Historyczne ID a GC |
| 26.21 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak trwałego report binding |
| 26.22 | UNIFY | R01 | nieoznaczony osobno w ustaleniu | Cross-tool ID authority |
| 26.23 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Dwukrotny load |
| 26.24 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Wszystkie rodziny |
| 26.25 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Powtarzana serializacja |
| 26.26 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Pełna materializacja |
| 26.27 | FIX | R03 | nieoznaczony osobno w ustaleniu | Duplicates a liczniki |
| 26.28 | FIX | R05 | nieoznaczony osobno w ustaleniu | Kolizja _output |
| 26.29 | FIX | R01 | nieoznaczony osobno w ustaleniu | Continuation bez generation |
| 26.30 | FIX | R03 | nieoznaczony osobno w ustaleniu | Niepełny retry dla LLM |
| 26.31 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Redundancja active |
| 26.32 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | Profiler |
| 27.01 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Mechanizm wykrywa powtarzające się |
| 27.02 | FIX | R07 | nieoznaczony osobno w ustaleniu | Myląca interpretacja NAME_COLLISION |
| 27.03 | FIX | R07 | nieoznaczony osobno w ustaleniu | Hardkodowane wykluczenia nazw w _ignore: |
| 27.04 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Brak uwzględnienia __all__ |
| 27.05 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Brak importów, aliasów i reexportów |
| 27.06 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Ograniczenie do wybranych deklaracji |
| 27.07 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Grupowanie według (name,type) |
| 27.08 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Brak analizy wykonalności gałęzi |
| 27.09 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Wielokrotne deklaracje w obrębie |
| 27.10 | FIX | R07 | nieoznaczony osobno w ustaleniu | Identyczność znormalizowanego tekstu |
| 27.11 | FIX | R07 | nieoznaczony osobno w ustaleniu | Brak dowodu wspólnej przestrzeni nazw |
| 27.12 | FIX | R07 | nieoznaczony osobno w ustaleniu | code_snippets/conflicting_code |
| 27.13 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Brak stabilnej tożsamości |
| 27.14 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Liczniki dotyczą grup deklaracji, |
| 27.15 | FIX | R07 | nieoznaczony osobno w ustaleniu | Severity jest heurystyką długości kodu |
| 27.16 | FIX | R03 | nieoznaczony osobno w ustaleniu | attention_required=true również |
| 27.17 | FIX | R03 | nieoznaczony osobno w ustaleniu | attention_required=false dla |
| 27.18 | FIX | R03 | nieoznaczony osobno w ustaleniu | Nieprawidłowy collision_type daje |
| 27.19 | REFINE | R07 | nieoznaczony osobno w ustaleniu | Filtr module wymaga dokładnej, |
| 27.20 | REFINE | R04 | nieoznaczony osobno w ustaleniu | Redundancja parametrów |
| 27.21 | FIX | R03 | nieoznaczony osobno w ustaleniu | Dokumentacja sugeruje canonical LIVE, |
| 27.22 | FIX | R01 | nieoznaczony osobno w ustaleniu | Brak canonical_revision, |
| 27.23 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Fresh zero dotyczy zakresu |
| 27.24 | UNIFY | R07 | nieoznaczony osobno w ustaleniu | Różnice autorytetu i zakresu |
| 27.25 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Layer health stosuje ALL modules |
| 27.26 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Zgodne wartości liczników |
| 27.27 | FIX | R05 | nieoznaczony osobno w ustaleniu | Indexed usuwa nazwę symbolu, |
| 27.28 | FIX | R01 | nieoznaczony osobno w ustaleniu | result_index jest pozycją w lokalnym |
| 27.29 | REFINE | R05 | nieoznaczony osobno w ustaleniu | Named i bounded mają te same |
| 27.30 | REFINE | R04 | nieoznaczony osobno w ustaleniu | Brak niezależnej projekcji |
| 27.31 | REFINE | R05 | nieoznaczony osobno w ustaleniu | Redundancja nazw modułów |
| 27.32 | REFINE | R05 | nieoznaczony osobno w ustaleniu | Powtarzanie artifact_type, |
| 27.33 | REFINE | R05 | nieoznaczony osobno w ustaleniu | Powtarzanie identycznych |
| 27.34 | REFINE | R05 | nieoznaczony osobno w ustaleniu | Domyślny limit 20 rekordów |
| 27.35 | FIX | R05 | nieoznaczony osobno w ustaleniu | Auto zmienia reprezentację named |
| 27.36 | FIX | R07 | nieoznaczony osobno w ustaleniu | Sortowanie MCP nie uwzględnia |
| 27.37 | FIX | R03 | nieoznaczony osobno w ustaleniu | truncated ma różne znaczenie |
| 27.38 | FIX | R03 | nieoznaczony osobno w ustaleniu | Summary może mieć truncated=true, |
| 27.39 | FIX | R03 | nieoznaczony osobno w ustaleniu | estimated_full_bytes pozostaje null. |
| 27.40 | REFINE | R05 | nieoznaczony osobno w ustaleniu | allow_large_output steruje |
| 27.41 | FIX | R05 | nieoznaczony osobno w ustaleniu | Paginacja offset/next_offset |
| 27.42 | REVIEW | R05 | nieoznaczony osobno w ustaleniu | min_count=0 może doprowadzić |
| 27.43 | FIX | R03 | nieoznaczony osobno w ustaleniu | Niekompletne instrukcje retry: |
| 27.44 | FIX | R03 | nieoznaczony osobno w ustaleniu | Guidance automatycznie sugeruje |
| 27.45 | REFINE | R06 | nieoznaczony osobno w ustaleniu | Broad diagnostics_summary |
| 27.46 | REFINE | R06 | nieoznaczony osobno w ustaleniu | Wrapper dodaje diagnostykę |
| 27.47 | REFINE | R06 | nieoznaczony osobno w ustaleniu | diagnostics_summary zawiera |
| 27.48 | REFINE | R03 | nieoznaczony osobno w ustaleniu | Powielanie liczników, |
| 27.49 | REFINE | R06 | nieoznaczony osobno w ustaleniu | Brak domyślnego OFF |
| 27.50 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Kopiowanie całego zbioru |
| 27.51 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Powtarzane tworzenie zbiorów |
| 27.52 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Wielokrotne przebiegi |
| 27.53 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Pełne sortowanie matched, |
| 27.54 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Auto materializuje i serializuje |
| 27.55 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Pełna materializacja strony |
| 27.56 | REFINE | R08 | nieoznaczony osobno w ustaleniu | Wielokrotna serializacja |
| 27.57 | REVIEW | R07 | nieoznaczony osobno w ustaleniu | Aktualizacja inkrementalna |
| 27.58 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | Brak atomowego profilowania: |
| 28.01 | REVIEW | R07 | CODE_PATH_PROVED | Nazwy contextor_fact_lineage i get_symbol_lineage sugerują podobną funkcjonalność, lecz ich kontrakty są semantycznie odmienne. CODE_PATH_PR… |
| 28.02 | REVIEW | R07 | CODE_PATH_PROVED | Fact lineage opisuje cykl życia rodziny faktów, nie pochodzenie konkretnej instancji faktu. CODE_PATH_PROVED. |
| 28.03 | REVIEW | R07 | CODE_PATH_PROVED | Graf jest deklaratywną mapą implementacji Contextora, nie rzeczywistym trace wykonania analizy. CODE_PATH_PROVED. |
| 28.04 | REPLACE | R07 | INFERENCE | Hardkodowane _FAMILIES i _SPECS nie odkrywają dynamicznie producentów, transformacji i projekcji. Rozbieżność po refaktoryzacji jest INFEREN… |
| 28.05 | REVIEW | R07 | CONTRACT_PROVED | Obsługiwane są tylko artifact_consumption, syntax_diagnostics i symbol_calls. CONTRACT_PROVED. |
| 28.06 | REVIEW | R07 | CODE_PATH_PROVED | Brak ogólnego adresowania dowolnej rodziny lub instancji. Collisions, cycles, lineage query index i report provenance nie są obsługiwane. CO… |
| 28.07 | FIX | R07 | CODE_PATH_PROVED | confidence=confirmed oznacza deklarowany kontrakt, nie dowód powstania konkretnego faktu. CODE_PATH_PROVED. |
| 28.08 | REVIEW | R07 | CODE_PATH_PROVED | Brak pierwotnego AST/source span konkretnej instancji faktu. CODE_PATH_PROVED. |
| 28.09 | REVIEW | R07 | CODE_PATH_PROVED | Brak pełnego łańcucha dowodowego od instancji faktów źródłowych do konkretnego faktu pochodnego. CODE_PATH_PROVED. |
| 28.10 | REVIEW | R07 | CODE_PATH_PROVED | Brak historii zmian faktu, receipt konkretnego joba i jawnych założeń analitycznych. CODE_PATH_PROVED. |
| 28.11 | FIX | R07 | CODE_PATH_PROVED, UNKNOWN | _add_edge deduplikuje po (source,target,type), zachowując pierwszy evidence. Możliwa utrata alternatywnego dowodu: CODE_PATH_PROVED; runtime… |
| 28.12 | REVIEW | R07 | CODE_PATH_PROVED | Traversal upstream/downstream/both dotyczy grafu deklaratywnego, nie historii wykonania ani value flow. CODE_PATH_PROVED. |
| 28.13 | KEEP | R08 | nieoznaczony osobno w ustaleniu | Wartościowa mapa producent → canonical state → store → public projection. Zachować potrzebną funkcjonalność przy usunięciu endpointu. |
| 28.14 | KEEP | R03 | nieoznaczony osobno w ustaleniu | Jawne unresolved i family coverage. Zachować rozróżnienie brakującego dowodu od niedostępnej wiedzy. |
| 28.15 | REVIEW | R07 | CODE_PATH_PROVED | Bez naturalnego adresu pojedynczego symbolu są: syntax_diagnostics_by_path, zależności consumer/artifact/module, occurrence-level symbol_cal… |
| 28.16 | REVIEW | R07 | CONTRACT_PROVED | Obecny get_symbol_lineage nie zastępuje funkcjonalnie contextor_fact_lineage. CONTRACT_PROVED. |
| 28.17 | KEEP | R07 | DIRECT_EVIDENCE | Unikalne w symbol lineage: source spans, occurrences, local IDs, endpoints, interface, connections i statyczny value/data flow. DIRECT_EVIDE… |
| 28.18 | REVIEW | R07 | DIRECT_EVIDENCE, CODE_PATH_PROVED | Wspólny producent lub artifact ID nie stanowi dowodu semantycznej równoważności odpowiedzi. DIRECT_EVIDENCE/CODE_PATH_PROVED. |
| 28.19 | REVIEW | R08 | CONTRACT_PROVED | Fact lineage wymaga znajomości wewnętrznych nazw rodzin; brak ich discovery wewnątrz narzędzia. CONTRACT_PROVED. |
| 28.20 | REVIEW | R08 | CONTRACT_PROVED | Brak adresowania przez ID, symbol, module, path lub source location; brak fuzzy matching i disambiguation. Oceniać względem rzeczywistego pr… |
| 28.21 | UNIFY | R07 | nieoznaczony osobno w ustaleniu | Fact lineage i symbol lineage osobno rozwiązują tożsamość. Uwzględnić MCP-25/26 i autorytet rejestru. |
| 28.22 | KEEP | R08 | DIRECT_EVIDENCE, CODE_PATH_PROVED | Snapshot fallback pozwala odczytać graf bez aktywnego LIVE; obecny get_symbol_lineage wymaga LIVE. DIRECT_EVIDENCE/CODE_PATH_PROVED. |
| 28.23 | FIX | R01 | CODE_PATH_PROVED | Registry może mieć inny autorytet niż canonical state; brak dowodu wspólnej generacji rejestru i modelu przy dołączaniu artifact ID. CODE_PA… |
| 28.24 | FIX | R03 | CODE_PATH_PROVED | Fallback registry do pustych map zaciera różnicę między brakiem ID i niedostępną lub uszkodzoną wiedzą. CODE_PATH_PROVED. |
| 28.25 | REVIEW | R03 | DIRECT_EVIDENCE | status=ok może współistnieć z unresolved identity; dostępność grafu nie oznacza kompletności materializacji. DIRECT_EVIDENCE. |
| 28.26 | REVIEW | R03 | DIRECT_EVIDENCE | unavailable może zawierać statyczne nodes i edges; odróżniać wiedzę deklaratywną od potwierdzonego stanu modelu. DIRECT_EVIDENCE. |
| 28.27 | FIX | R01 | CODE_PATH_PROVED | Edge evidence nie jest związane z source hash, job receipt ani rewizją powstania konkretnego dowodu. CODE_PATH_PROVED. |
| 28.28 | REVIEW | R01 | DIRECT_EVIDENCE | canonical_state=fresh wraz z workspace_sync=unverified nie dowodzi aktualności workspace. DIRECT_EVIDENCE. |
| 28.29 | REFINE | R03 | CODE_PATH_PROVED | Coverage jest różne: artifact exact coverage, syntax dict gate, symbol_calls scan modułów. Zachować kontrakt każdej rodziny. CODE_PATH_PROVE… |
| 28.30 | REFINE | R03 | CODE_PATH_PROVED | owner, entry_points i public_projections powtarzają informacje z nodes/edges. CODE_PATH_PROVED. |
| 28.31 | REFINE | R03 | CODE_PATH_PROVED | data_source i provenance częściowo się powtarzają; nie usuwać informacji o autorytecie. CODE_PATH_PROVED. |
| 28.32 | KEEP | R03 | CODE_PATH_PROVED | IDs nodes/edges, kind/type, unresolved i freshness są konieczne do interpretacji grafu. CODE_PATH_PROVED. |
| 28.33 | REFINE | R04 | CONTRACT_PROVED | Brak niezależnej projekcji pól i konfiguracji outputu. CONTRACT_PROVED. |
| 28.34 | REVIEW | R05 | CONTRACT_PROVED | Depth ma domyślne 3 i zakres 1–4. Limit traversal jest odrębny od budżetu transmisji; nie zakładać potrzeby nieograniczonej głębokości. CONT… |
| 28.35 | FIX | R03 | CODE_PATH_PROVED | Brak jawnego oznaczenia odcięcia przez depth; podgraf nie dowodzi pełnego lineage. CODE_PATH_PROVED. |
| 28.36 | FIX | R05 | DIRECT_EVIDENCE, CONTRACT_PROVED | Publiczne API nie obsługuje allow_large_output, choć guard podaje retry z tym parametrem. DIRECT_EVIDENCE/CONTRACT_PROVED. |
| 28.37 | FIX | R05 | DIRECT_EVIDENCE, CODE_PATH_PROVED | Guard zastępuje cały graf przez confirmation_required; istniejąca kontynuacja nie odzyskuje bezstratnie całości. DIRECT_EVIDENCE/CODE_PATH_P… |
| 28.38 | FIX | R05 | CONTRACT_PROVED | Brak paginacji, cursora i revision-pinned continuation. CONTRACT_PROVED. |
| 28.39 | FIX | R05 | CODE_PATH_PROVED | Mniejsze depth/direction nie dzielą bezstratnie pełnego grafu. CODE_PATH_PROVED. |
| 28.40 | REFINE | R05 | DIRECT_EVIDENCE | Powtórzone jednostki estimated_output_bytes/KiB oraz warning_threshold_bytes/KiB; uwzględnić wspólny kontrakt formatowania. DIRECT_EVIDENCE. |
| 28.41 | REFINE | R06 | DIRECT_EVIDENCE | Global diagnostics_summary i diagnostics_attention_required obciążają również błędy walidacji; nie są dowodem pochodzenia faktu. DIRECT_EVID… |
| 28.42 | REFINE | R06 | CODE_PATH_PROVED | Brak domyślnego OFF opcjonalnej diagnostyki globalnej; zachować niezbędny family gate, coverage i autorytet modelu. CODE_PATH_PROVED. |
| 28.43 | REVIEW | R05 | CODE_PATH_PROVED | Wrapper może powiększyć wynik po output guard; uwzględnić we wspólnym budżecie. CODE_PATH_PROVED. |
| 28.44 | REFINE | R08 | CODE_PATH_PROVED | Pełny graf _SPECS powstaje przed ograniczeniem direction/depth. CODE_PATH_PROVED. |
| 28.45 | REFINE | R08 | CODE_PATH_PROVED | Registry acquisition dotyczy wszystkich rodzin, choć nie każdy node potrzebuje artifact ID. CODE_PATH_PROVED. |
| 28.46 | REFINE | R08 | CODE_PATH_PROVED | Coverage symbol_calls skanuje wszystkie moduły; koszt zależy od projektu. CODE_PATH_PROVED. |
| 28.47 | REFINE | R08 | CODE_PATH_PROVED | Traversal wielokrotnie skanuje edges dla kolejnych głębokości. CODE_PATH_PROVED. |
| 28.48 | REFINE | R08 | CODE_PATH_PROVED | Przed guard zachodzi pełna materializacja, sortowanie i serializacja grafu. CODE_PATH_PROVED. |
| 28.49 | REVIEW | R09 | DIRECT_EVIDENCE, UNKNOWN | Mniejszy output nie przyniósł proporcjonalnego spadku czasu klienta; brak pomiaru faz i przypisania przyczyny. DIRECT_EVIDENCE/UNKNOWN. |
| 28.50 | EXTEND | R09 | CODE_PATH_PROVED | Brak atomowego profilowania input validation, repo resolution, engine acquisition/hydration, freshness evaluation, family gate, coverage per… |
| 28.51 | REVIEW | R07 | UNKNOWN, CODE_PATH_PROVED | Publiczne zależności: contextor/mcp_server.py, contextor/mcp/docs/contextor_fact_lineage.json, indeks docs, config_jsons/config.toml, tests/… |
| 28.52 | REMOVE | R08 | nieoznaczony osobno w ustaleniu | Kandydat do usunięcia samodzielnego publicznego endpointu po zachowaniu potrzebnej wiedzy, wartościowych mechanizmów, zależności publicznych… |
| 29.01 | FIX | R09 | CODE_PATH_PROVED | Domyślne mode=full uruchamia FULL i może opublikować nowy stan kanoniczny; nie jest pasywnym odczytem. CODE_PATH_PROVED. |
| 29.02 | EXTEND | R09 | CONTRACT_PROVED | Brak trybu odczytu istniejącego profilu bez nowego pomiaru. CONTRACT_PROVED. |
| 29.03 | REVIEW | R09 | CONTRACT_PROVED | Brak trwałego wyboru profilu po sesji, jobie lub analizie. CONTRACT_PROVED. |
| 29.04 | REFINE | R03 | CODE_PATH_PROVED | Błędy mają różne reprezentacje: invalid_profile_request, prose missing-root, worker/MCP error text. CODE_PATH_PROVED. |
| 29.05 | KEEP | R09 | DIRECT_EVIDENCE, CODE_PATH_PROVED | Catalog zwraca scopes, presets i safety bez workera i repo read. DIRECT_EVIDENCE/CODE_PATH_PROVED. |
| 29.06 | KEEP | R09 | CODE_PATH_PROVED | Walidacja przed workerem; fuzzy suggestions nie dokonują niejawnego wyboru. CODE_PATH_PROVED. |
| 29.07 | REVIEW | R09 | CODE_PATH_PROVED | Legacy FULL i atomic probe są odrębnymi mechanizmami i kontraktami pomiaru. CODE_PATH_PROVED. |
| 29.08 | EXTEND | R09 | DIRECT_EVIDENCE | Istnieją tylko trzy atomic scopes: reports.summary, live.ping, snapshot.metadata. DIRECT_EVIDENCE. |
| 29.09 | EXTEND | R09 | CODE_PATH_PROVED | Brak dedykowanego atomowego profilowania MCP-01–28. CODE_PATH_PROVED. |
| 29.10 | REVIEW | R09 | CODE_PATH_PROVED | Generic runtime_trace MCP CALL_* nie jest publicznym atomowym profilem konkretnego tool. CODE_PATH_PROVED. |
| 29.11 | UNIFY | R09 | nieoznaczony osobno w ustaleniu | Rozróżniać producenta wiedzy, acquisition, consumer MCP, wrapper, output, IPC i transport. |
| 29.12 | KEEP | R09 | CODE_PATH_PROVED | Atomic mierzy wewnętrznie perf_counter_ns z precyzją ns; prezentacja nie powinna obniżać precyzji pomiaru. CODE_PATH_PROVED. |
| 29.13 | REVIEW | R09 | CODE_PATH_PROVED | Atomic wall obejmuje run_scope, lecz wyklucza worker startup, validation, aggregation, serialization, wrapper i transport. CODE_PATH_PROVED. |
| 29.14 | EXTEND | R09 | CODE_PATH_PROVED | Brak odrębnych CPU, self/exclusive, wait, I/O i lock timings; nie każdy profil wymaga każdej wielkości. CODE_PATH_PROVED. |
| 29.15 | REVIEW | R09 | CODE_PATH_PROVED | Selected presets kontrolują rekordy timing, a nie wykonywane kroki scope. CODE_PATH_PROVED. |
| 29.16 | KEEP | R09 | CODE_PATH_PROVED | Warmup wykonuje operację i nie wchodzi do statystyk właściwych próbek. CODE_PATH_PROVED. |
| 29.17 | REVIEW | R09 | CODE_PATH_PROVED, UNKNOWN | Warmup może zmienić cache; brak potwierdzonej klasyfikacji cold/warm. CODE_PATH_PROVED/UNKNOWN. |
| 29.18 | REVIEW | R09 | CODE_PATH_PROVED | Stats obejmują udane iteracje; udane spany nieudanej operacji widać jedynie w spans view. CODE_PATH_PROVED. |
| 29.19 | REVIEW | R09 | CODE_PATH_PROVED | p95 nearest rank dopiero przy count>=5, najwyżej 10 próbek; ograniczona wartość statystyczna dla benchmarków. CODE_PATH_PROVED. |
| 29.20 | REVIEW | R09 | CODE_PATH_PROVED | Reentry tego samego preset może podnieść count ponad liczbę udanych iteracji; count liczy pomiary. CODE_PATH_PROVED. |
| 29.21 | EXTEND | R09 | CODE_PATH_PROVED | Atomic output nie ma parent/child ID, start timestamp ani korelacji spanów, więc nie odtwarza pełnej hierarchii/krytycznej ścieżki. CODE_PAT… |
| 29.22 | REVIEW | R09 | CODE_PATH_PROVED | Lease/body/total, stage/component i lineage materialization nakładają się; nie sumować ich jako rozłącznych. CODE_PATH_PROVED. |
| 29.23 | KEEP | R09 | CODE_PATH_PROVED | Worker aggregate timings są jawnie aggregate_file_task_not_critical_path; zachować różnicę od ścieżki krytycznej. CODE_PATH_PROVED. |
| 29.24 | FIX | R09 | CODE_PATH_PROVED | max(0,body-stage_sum) i coverage_pct<=100 mogą maskować overlap; odróżniać poprawne nakładanie od niespójnego modelu. CODE_PATH_PROVED. |
| 29.25 | REVIEW | R09 | CODE_PATH_PROVED | Suma share_of_analysis_pct może przekroczyć 100 przy overlap; samo to nie dowodzi błędu. CODE_PATH_PROVED. |
| 29.26 | REVIEW | R09 | CODE_PATH_PROVED | reason_codes i dominant_component są heurystyczną atrybucją, nie dowodem przyczyny. CODE_PATH_PROVED. |
| 29.27 | KEEP | R09 | CODE_PATH_PROVED | Missing/duplicate required FULL events powodują incomplete. CODE_PATH_PROVED. |
| 29.28 | EXTEND | R09 | CODE_PATH_PROVED | Brak ogólnej jawnej hierarchii i inclusive/exclusive timing. CODE_PATH_PROVED. |
| 29.29 | REVIEW | R09 | CODE_PATH_PROVED | AtomicRecorder nie synchronizuje ogólnie wątków/tasków; obecne sekwencyjne scopes nie certyfikują przyszłych współbieżnych. CODE_PATH_PROVED… |
| 29.30 | REVIEW | R09 | CODE_PATH_PROVED | ContextVar i operation_id nie korelują automatycznie wszystkich wątków i procesów. CODE_PATH_PROVED. |
| 29.31 | EXTEND | R09 | CODE_PATH_PROVED | Brak pełnego połączenia timing worker/backend/client/transport jednego requestu. CODE_PATH_PROVED. |
| 29.32 | REVIEW | R09 | UNKNOWN | Trace append może dodawać lock/I/O do analizy; rzeczywisty narzut UNKNOWN. |
| 29.33 | KEEP | R09 | CODE_PATH_PROVED | Izolowane workery i termination/cleanup przy anulowaniu. CODE_PATH_PROVED. |
| 29.34 | REVIEW | R09 | CODE_PATH_PROVED | Termination/crash może pozostawić niedokończony zakres bez rekordu; BaseException/awaria procesu nie musi dać failed sample. CODE_PATH_PROVE… |
| 29.35 | EXTEND | R09 | CODE_PATH_PROVED | Brak pełnej tożsamości: repo ID, trwały profile/session ID, job, revision/state ID, code/profiler version, config, process/backend instance,… |
| 29.36 | REVIEW | R09 | CODE_PATH_PROVED | Legacy operation_id to lokalny pid/licznik, nie trwała globalna tożsamość. CODE_PATH_PROVED. |
| 29.37 | REVIEW | R09 | CODE_PATH_PROVED | Brak trwałego katalogu profili; atomic records giną po workerze, runtime trace nie jest utrwalonym profilem. CODE_PATH_PROVED. |
| 29.38 | FIX | R01 | CODE_PATH_PROVED | reports.summary czyta historyczny raport po basename repo, z ryzykiem kolizji i bez obecnego canonical binding. CODE_PATH_PROVED. |
| 29.39 | REVIEW | R09 | CODE_PATH_PROVED | observed_revisions_equal w live.ping nie gwarantuje stabilności przez cały przedział. CODE_PATH_PROVED. |
| 29.40 | REVIEW | R09 | CODE_PATH_PROVED | Podwójny odczyt metadanych snapshot nie blokuje generacji i nie mierzy hydration. CODE_PATH_PROVED. |
| 29.41 | EXTEND | R10 | INFERENCE | Obecny kontrakt nie wystarcza do reprodukowalnych benchmarków między repo i uruchomieniami. INFERENCE z braków identity. |
| 29.42 | REPLACE | R09 | CODE_PATH_PROVED | _SCOPES, preset names, registration, docs i tests wymagają ręcznej synchronizacji; rozróżnić jawną deklarację od redundancji wiedzy. CODE_PA… |
| 29.43 | REPLACE | R09 | CODE_PATH_PROVED | Ręczna synchronizacja FULL_ANALYSIS_STAGES, _REQUIRED_SINGLE_EVENTS, _REQUIRED_STAGE_COMPONENTS, _COMPONENT_REASON_CODES i emitters. CODE_PA… |
| 29.44 | KEEP | R09 | CODE_PATH_PROVED | Istniejące profiling/atomic.py, registry.py, runner.py oraz scopes/reports.py, live_ipc.py, snapshot_metadata.py są modularną podstawą; nie … |
| 29.45 | REVIEW | R09 | CODE_PATH_PROVED | Techniczne limity: MAX_RECORDS=30, samples=1–10, warmup=0–3, p95 count>=5, worker wait=2s, stderr tail=4000 znaków, output=15360 B. Nie usuw… |
| 29.46 | REVIEW | R09 | CODE_PATH_PROVED | MAX_RECORDS może rzucić wyjątek wewnątrz span; finally może dopisać failed record. CODE_PATH_PROVED. |
| 29.47 | REFINE | R09 | CODE_PATH_PROVED | Top-five bottlenecks jest sztywny, lecz stage_breakdown nadal ma wszystkie 11 etapów. CODE_PATH_PROVED. |
| 29.48 | REFINE | R04 | CONTRACT_PROVED | Brak niezależnej projekcji pól, scopes i kolejności outputu. CONTRACT_PROVED. |
| 29.49 | REFINE | R05 | CODE_PATH_PROVED | Timing powtarza się w measurement, stage_breakdown, stage_attribution i bottlenecks. CODE_PATH_PROVED. |
| 29.50 | UNIFY | R05 | CODE_PATH_PROVED | Legacy zaokrągla do 3 miejsc, atomic prezentuje float bez zaokrąglania; kontrakt 2 miejsc rozważać tylko w prezentacji, bez obniżenia precyz… |
| 29.51 | REFINE | R03 | CODE_PATH_PROVED | Redundantne metadane i pozytywne potwierdzenia; zachować pola konieczne dla wiarygodności i semantyki. CODE_PATH_PROVED. |
| 29.52 | FIX | R05 | CODE_PATH_PROVED | Atomic guard zastępuje wynik przez confirmation_required; brak paginacji i odczytu pominiętego profilu bez nowego pomiaru. CODE_PATH_PROVED. |
| 29.53 | FIX | R05 | CODE_PATH_PROVED | Retry „summary” nie pomaga, jeśli summary już przekracza budżet. CODE_PATH_PROVED. |
| 29.54 | EXTEND | R05 | CONTRACT_PROVED | Brak bezstratnego dzielenia i continuation przypiętego do profilu. CONTRACT_PROVED. |
| 29.55 | REFINE | R05 | CODE_PATH_PROVED | Pełna materializacja/agregacja/serializacja poprzedzają guard; następnie serializacja worker/MCP. CODE_PATH_PROVED. |
| 29.56 | KEEP | R06 | CODE_PATH_PROVED | Atomic schema jest wyłączony z generic LIVE diagnostics injection. CODE_PATH_PROVED. |
| 29.57 | REFINE | R06 | CODE_PATH_PROVED | Legacy FULL otrzymuje globalną diagnostykę po workerze; koszt poza profilem. CODE_PATH_PROVED. |
| 29.58 | REFINE | R09 | CODE_PATH_PROVED | live.ping.connect łączy authority verification, connection, IPC i możliwy wait. CODE_PATH_PROVED. |
| 29.59 | REFINE | R09 | CODE_PATH_PROVED | snapshot.metadata.validate_identity łączy dwa read, byte compare, JSON decode oraz identity/revision validation. CODE_PATH_PROVED. |
| 29.60 | REFINE | R09 | CODE_PATH_PROVED | Legacy aggregator wielokrotnie przeszukuje listę events po stages/components. CODE_PATH_PROVED. |
| 29.61 | REVIEW | R09 | CONTRACT_PROVED | Disabled atomic spans nadal robią registry lookup, preset validation i nullcontext; test potwierdza brak clock read. CONTRACT_PROVED. |
| 29.62 | EXTEND | R09 | CODE_PATH_PROVED | Brak pomiaru narzutu włączonej i wyłączonej instrumentacji. CODE_PATH_PROVED. |
| 29.63 | EXTEND | R09 | UNKNOWN | Brak kontrolowanych porównań ON/OFF przy identycznym workload/warunkach. UNKNOWN. |
| 29.64 | EXTEND | R09 | CODE_PATH_PROVED | Brak pomiarów clock reads, context management, record allocation/append, synchronization, copying, aggregation, sorting, serialization i tra… |
| 29.65 | EXTEND | R09 | CODE_PATH_PROVED | Brak pełnego profilowania contextor_profile_analysis: validation, repo resolution, registry/catalog lookup, worker spawn/registration, stdin… |
| 29.66 | REVIEW | R09 | INFERENCE, UNKNOWN | Self profiling tą samą infrastrukturą może dać rekurencję/podwójne zliczenie; brak zweryfikowanego rozwiązania. INFERENCE/UNKNOWN. |
| 29.67 | EXTEND | R09 | nieoznaczony osobno w ustaleniu | Atomizować rzeczywiste narzędzia MCP zgodnie z MCP-01–28; nie powielać inventory, zachować numerację rejestru. |
| 29.68 | REVIEW | R10 | INFERENCE | Obecny profiler nie wystarcza sam do benchmarku całego Contextora na innym repo; FULL stages i trzy bounded probes pozostają użyteczne. INFE… |

| ID | Klasyfikacja źródłowa | R |
|---|---|---|
| G01 | UNIFY | R06 |
| G02 | REFINE | R03 |
| G03 | REFINE | R05 |
| G04 | UNIFY | R04 |
| G05 | UNIFY | R05 |
| G06 | FIX | R05 |
| G07 | EXTEND | R05 |
| G08 | REFINE | R08 |
| G09 | UNIFY | R04 |
| G10 | EXTEND | R04 |
| G11 | UNIFY | R03 |
| G12 | UNIFY | R01 |
| G13 | REVIEW | R08 |
| G14 | EXTEND | R09 |
| G15 | REFINE | R05 |
| G16 | REVIEW | R02 |
| G17 | REVIEW | R10 |

**Wymagają decyzji audytora:** 18.12 (granica algorytmiczna czy transmisyjna), 21.18 i 21.21 (semantyka klastrów i reuse), 28.52 (kontrakt zachowania wiedzy przed usunięciem endpointu), 29.41 i 29.68 (zakres benchmarku). Przypisanie podstawowe nie rozstrzyga tych kwestii. MCP-21 to get_layer_isolation, MCP-24 to query_canonical_projection; rejestr odnotowuje wcześniejszy sprzeczny prompt.

## Zależności

```text
R01 → R02
R01 → R03 → R04
R01 + R02 + R03 + R04 → R05
R03 + R05 → R06
R01 → R07
R04 + R07 → R08
R09 — rozwijany przekrojowo podczas refaktoryzacji
R10 — po zamknięciu pozostałych obszarów
```

Zależność jest wymaganiem architektonicznym, a nie nakazem zakończenia całego obszaru przed jakąkolwiek pracą w następnym. Pilne naruszenie integralności można naprawić wcześniej bez tworzenia konkurującego kontraktu.

## Nadrzędne kryteria akceptacji

- Brak fałszywych faktów cross-repository, niejawnego mieszania generacji i niejawnego wyboru ambiguous identity.
- Brak utraty faktów przez reprezentację lub transmisję oraz wykonalne continuation dużych odpowiedzi.
- `unavailable` nie jest `empty`; semantyczne granice analizy pozostają jawne.
- Wynik mutacji można odzyskać bez ponawiania mutacji.
- Dokumentacja odpowiada rzeczywistemu kontraktowi; brak projektowych hardkodów i zbędnego powielania wiedzy.
- Koszt i narzut profilera są mierzalne.

Kryteria szczegółowe audytor ustali przed implementacją każdego mechanizmu. Ta synteza nie jest FINAL PASS refaktoryzacji.

## Pierwszy etap implementacyjny — decyzja audytora

R01 zaczyna się od mechanizmu odpowiedzialnego za **MCP-25.01**, potwierdzone fałszywe fakty między repozytoriami. Pierwsza podfaza ustala wspólny kontrakt tożsamości raportu, repozytorium i registry. Nie jest to lokalny warunek w `extract_indexed_report_context`. Całe registry, storage i LIVE nie są przebudowywane bez dowodu potrzeby. Zamknięte wcześniej mechanizmy storage security i admission pozostają poza zakresem, chyba że pojawi się nowy dowód usterki.

## Stan R01-I1 — historyczny indeks raportu compact

R01-I1 ma PASS implementacyjny. `contextor/core/report_identity.py` wiąże raport compact schema-v4 z `repo_id`, `report_id`, digestem treści oraz digestem utrwalonego historycznego katalogu module/artifact ID i ścieżek modułów. Producent FULL oraz producent layer tworzą to wiązanie w transakcji registry. Odczyt przez `read_bound_report` odmawia niezgodnego repozytorium, zmienionej treści, brakującego lub uszkodzonego indeksu, duplikatów kluczy JSON, niepoprawnych referencji ID i błędnego przypisania definer. MCP i GUI używają tego historycznego katalogu; indexed MCP zachowuje identyfikatory, named je rozwiązuje, a odpowiedzi dołączają `report_identity` i `source_report_digest`. Current i snapshot są odczytywane przez ten sam admission contract.

Celowany projektowy CPython 3.15.2: 117 testów przeszło (2 ostrzeżenia zależności); późniejszy celowany przebieg trzech modułów po uzupełnieniu regresji GUI: 68 testów przeszło (te same 2 ostrzeżenia). Pokryto ścisłą granicę JSON, integralność treści, podstawienie indeksu, repozytoria z identycznymi tekstowymi ID, rzeczywiste usunięcie ID przez GC, selekcję MCP i GUI oraz admission current/snapshot FULL i layer. Pełnego suite ani produkcyjnego FULL nie uruchamiano.

Otwarte ograniczenia: runtime MCP nie został przeładowany ani zweryfikowany; PASS implementacyjny nie jest certyfikacją LIVE. R01-I1 wiąże raport compact z repozytorium i historycznym katalogiem ID, lecz nie izoluje całej przestrzeni plików output ani pozostałych rodzajów raportów. Wspólne current/snapshot i basename lookup pozostają przedmiotem R01-I2 discovery. Klasyfikacje źródłowe w traceability pozostają bez zmian; ta sekcja nie zamyka całego R01.

## R01.5-A-I1-R1 — infrastruktura logowania semantycznego

Status: focused implementation verified, bez instrumentacji get_project_architecture i bez suwaka GUI. W `contextor/core/semantic_logging.py` powstał niezależny rekorder JSONL z ustawieniem T 0–100, domyślnie 0, osobnym plikiem per wywołanie i limitem pierwszych T udanych zapisów na punkt. `paths.py` udostępnia resolver. Obecne entrypointy FULL/probe wyciszają semantyczne logowanie; CLI worker ustawia marker procesu potomnego. Nie zmieniono trace ani kontraktu odpowiedzi MCP.

Dowód przedimplementacyjny na lokalnym CPythonie: wyjątek handlera nie propaguje się przez chronioną emisję ostrzeżenia; short write i wyjątek po zapisaniu prefiksu przywracają poprzedni kompletny wiersz; awaria rollbacku kieruje do .partial, jeśli rename działa. Celowane testy: 34 passed. Szczegóły i pełne diffy: walkthrough.md etapu R01.5-A-I1-R1.

Otwarte: instrumentacja punktów get_project_architecture, GUI, restart/adopcja runtime, LIVE i koszt ON/OFF. Nie ma gwarancji kompletności logu po awarii procesu, dysku lub jednoczesnej awarii rollbacku i kwarantanny. 01.09/G14 oraz cały R01 pozostają otwarte; logowanie semantyczne nie zastępuje profilera.

## R01.5-A-I2 — instrumentacja get_project_architecture

Status: lokalnie zaimplementowano logowanie decyzji dla MCP-01 przez recorder tworzony na początku bezpośredniego wywołania. Prywatne helpery otrzymują go jawnie. Punkty obejmują selekcję, odczyt raportów, walidację historycznego cycle_semantics, projekcję, LIVE lookup/derivation/overlay, materializację, guard, błędy i przygotowanie odpowiedzi. Nie loguje się pełnych raportów ani surowych komunikatów wyjątków. Publiczna sygnatura i odpowiedzi pozostają bez zmian według testów celowanych.

W pierwszym przebiegu 158 testów przeszło, jeden zawiódł przez błędne miejsce wstawienia nowego bloku testów: pierwotna asercja `snapshot.graph_sha256` znalazła się w nowym teście. Przywrócono ją do istniejącego testu bez zmiany treści; oba dotknięte testy przeszły potem. Pełny zestaw nie był powtarzany. `git diff --check` dla plików I2 przeszedł. Pełny diff I2 i wynik są w walkthrough.md etapu R01.5-A-I2.

Otwarte: suwak GUI, restart/adopcja runtime, LIVE i koszt loggera. Instrumentacja nie rozwiązuje pozostałych punktów MCP-01 ani 01.09/G14 i nie zamyka R01. Brak rekordu może wynikać z limitu T lub awarii loggera; nawet rekord response nie potwierdza dostarczenia odpowiedzi klientowi.

## R01.5-A-I3 — suwak T w Desktopie

Status: lokalnie dodano suwak 0–100 bezpośrednio obok MCP Logs w osobnym wierszu kontrolek pod tytułem. Odczytuje istniejące globalne ustawienie T przy tworzeniu okna. Callback zaokrągla przez Python round i wywołuje atomowy zapis tylko po zmianie wartości całkowitej. Po nieudanym zapisie przywraca ostatnią pomyślnie zapisaną wartość w tym oknie oraz pokazuje błąd. Używa ttk i konfiguracji motywów; nie zmienia minsize ani geometry.

Przed implementacją izolowany CPython/Tk potwierdził, że DoubleVar.set nie wywołuje callbacku ttk.Scale, natomiast Scale.set go wywołuje. Celowany zestaw: 27 passed, dwa ostrzeżenia zależności. Izolowany root Tk pokazał requested width nagłówka 639 px i wiersza kontrolek 567 px w obu motywach przy minsize 680x560. To nie jest weryfikacja rzeczywistego Desktopu ani DPI użytkownika.

Otwarte: adopcja runtime, LIVE, pełna integracja R01.5, 01.09/G14, MCP-01 i R01. GUI nie obserwuje zmian ustawienia wykonanych poza oknem podczas jego życia. Backend odczytuje ustawienie przy rozpoczęciu następnego wywołania, o ile działa aktualna wersja kodu. Pełny diff I3 znajduje się w walkthrough.md etapu.

## R01.5-A-FINAL-RUNTIME-V1 — weryfikacja rzeczywistego MCP

Audytor uznał PASS badanego mechanizmu logowania semantycznego w dotychczasowej lokalizacji per-user. Cztery wywołania MCP przy T=0/1/100/0 zakończyły się poprawnie. Przy T>0 powstały dwa odrębne JSONL (8 i 14 rekordów), których odczyty katalogu i fakty LIVE zgadzały się z odpowiedziami; przy T=0 nie powstał nowy log. Tożsamość backendu z rekordu i readiness probe była stabilna, a T wróciło do 0. Nie jest to atestacja całego backendu, pomiar narzutu ani FINAL PASS MCP-01/R01/01.09-G14. Szczegóły w opublikowanym walkthrough.md etapu V1.

## R01.5-A-I4 — resolver i zasady publikacji logów

Lokalny resolver kieruje nowe surowe logi do `semantic_logs/raw/` w źródłowym checkoutcie samego Contextora; katalog raw jest ignorowany przez Git. Instalacja bez checkoutu zachowuje dotychczasowy per-user fallback. Resolver zależy od położenia pakietu, a nie od `cwd` lub analizowanego `repo_path`; odmawia zapisu przy symlink/junction w parent lub raw. Nie zmieniono ustawienia T, trace, IPC, backendu ani automatycznego publikowania logów.

Celowany zestaw ścieżek, logowania, GUI i MCP: 133 passed, dwa ostrzeżenia zależności. Wcześniejszy PASS runtime dotyczy starej lokalizacji; nowy resolver nie został przeładowany ani sprawdzony w działającym backendzie. Nie uruchomiono FULL, pełnego pytest, profilera ani restartu. Nie ma gwarancji kompletności po awarii ani odporności na wyścig podmiany katalogu.

`semantic_logs/published/` jest przewidziane tylko dla jawnie wybranych, zweryfikowanych i zatwierdzonych kopii. W I4 nie opublikowano żadnej kopii V1: wcześniejsza bezpośrednia instrukcja użytkownika ogranicza push do `walkthrough.md`; instrukcja GPT Web nie jest dowodem zmiany tej decyzji. R01, MCP-01, 01.09/G14 i integracja R01.5 pozostają otwarte.

## R01.5-A-D2-EVIDENCE-AND-ORACLE — dowody i niezależne orakle

Po ograniczonej zgodzie użytkownika przygotowano do publikacji dwie konkretne kopie historycznych logów V1: `semantic_logs/published/get_project_architecture_20261211T202027286904Z_baa6984f968a4d049faf399482f821cd.jsonl` (B, T=1, 8 rekordów) oraz `semantic_logs/published/get_project_architecture_20261211T202035383918Z_12e22d078e3c415c9c0668b72620bc10.jsonl` (C, T=100, 14 rekordów). Walidacja ponownie sprawdziła UTF-8, LF, ścisły JSON, schemat, ID, sekwencje i limity; w kopiach tylko `selection.facts.repository` zastąpiono znacznikiem `<REDACTED_REPOSITORY>`. Oryginały pozostały w dawnej lokalizacji per-user. Hash i dokładny zakres publikacji są w walkthrough.md D2. Kopie nie dowodzą adopcji resolvera I4.

Macierz pokrycia: realny FULL na małym tmp repo istnieje w testach producenta, lecz end-to-end z publicznym `get_project_architecture` i niezależnymi oczekiwaniami jest ABSENT. `_small_bundle`/`_install_runtime` dają PARTIAL dla kontraktu odczytu, nie trafności analizy. Braki/uszkodzenia raportu, selekcja, historyczne-vs-LIVE, guard i awaria loggera mają kontrolowane testy kontraktowe (COVERED w sprawdzonych scenariuszach). Dwa repozytoria z tym samym basename są COVERED na poziomie resolvera raportów, PARTIAL dla publicznego MCP-01. Istniejące fixture pozwalają przygotować izolowany pomiar A/B całego wywołania z T=0/1/MAX; nie wykonano go, nie ustalono wyniku narzutu ani progu.

Użytkownik po poprzednim raporcie potwierdził restart Desktopu i backendu oraz T=0. To oświadczenie użytkownika, nie niezależny dowód załadowania nowego resolvera. W D2 nie uruchomiono FULL, pełnego pytest, profilera, restartu ani próby runtime I4. R01.5, MCP-01, R01 i 01.09/G14 pozostają otwarte.

## R01.5-A-I5-ORACLE-OVERHEAD-RUNTIME

### A — ręczny oracle source→FULL→MCP

Test na dwóch małych repozytoriach o basename `project` spełnił dodatnie oczekiwania policzone z kodu źródłowego: left nodes=2, hard edges=1, collisions=0; right nodes=3, hard edges=2, collisions=0. Publiczne MCP .fn zwróciło właściwe wybrane raporty, z kontrolowanym LIVE unavailable. Negatywny brak lewego summary dał PARTIAL i `report_catalog.summary.available=false`; dostarczony test następnie zawiódł, bo oczekiwał `reports.summary is None`, podczas gdy kontrakt zwrócił obiekt unavailable z `available=false`, `state=unavailable` i reason. Asercji nie zmieniono, production nie zmieniono. Wspólny run oracle + istniejące pełne raporty + test ścieżek: 90 passed, 1 failed, błąd w tej jednej asercji. Niezależny oracle semantyczny pozostaje PARTIAL; metryki nie obejmują całego graph/artifacts/cycles.

### B — obserwacja kosztu A/B

Izolowany test obserwacyjny z 12 sparowanymi blokami i rotowaną kolejnością przeszedł. Mediany całego wywołania: T=0 3.393 ms (min 2.624, max 4.168); T=1 7.363 ms (min 6.573, max 10.577), sparowany przyrost mediany 4.040 ms czyli 119.1% mediany T=0; T=100 10.133 ms (min 8.703, max 13.176), sparowany przyrost 7.256 ms czyli 213.9%. T=0 tworzyło 0 rekordów/0 B, T=1 8 rekordów/2304 B, T=100 14/3865 B. To obserwacja całego wywołania na ręcznym małym bundle, obejmująca I/O JSONL i niezmienny koszt odczytu T=0; nie izoluje czystego kosztu loggera, nie jest benchmarkiem produkcyjnym i nie ustala progu/p99.

### C — adopcja nowej lokalizacji

Rzeczywisty MCP przy T=0/100/0 zwrócił poprawne odpowiedzi; wyłącznie środkowa faza dodała jeden JSONL do `semantic_logs/raw/`, bez zmiany starego per-user katalogu i bez .partial. Końcowe T=0. Backend przed/po był running i ready z tą samą obserwowaną tożsamością. Log zgadzał się z odpowiedzią i katalogiem: fields=[], wszystkie report_read w kolejności katalogu, response=ok, overlay zgodny; LIVE fresh, provenance live, workspace_sync unverified, cycle semantics stale, historyczne binding false. Dowód dotyczy badanej ścieżki MCP, nie całego bytecode.

Jedna kopia fazy C została opublikowana w `semantic_logs/published/get_project_architecture_20261211T210252672106Z_e8612cf748a44aefbec5dee779b914cd.jsonl` po walidacji i redakcji wyłącznie `selection.facts.repository`. SHA256 źródła: `505359df52b7bb779250bc7f5b664c087b4dddc28e0add8c7d9745000296f651`; kopii: `e8bd3136b56cb046d3f5016c6d2a210a8776d7522e70d2dd2716749bf34f37e4`.

I5 nie zamyka R01.5, MCP-01, R01 ani 01.09/G14. Semantyczna trafność pozostaje częściowo sprawdzona, a pomiar nie oddziela kosztu loggera od reszty funkcji.

## R01.5-A — polityka autonomii i granic operacyjnych

- Prompty architektoniczne i oczekiwane wyniki traktuj jako hipotezy. Przed zmianą sprawdzaj źródło, kontrakt, niezależne oczekiwania oraz wpływ na istniejące mechanizmy.
- Kontynuuj samodzielnie w zatwierdzonym, odwracalnym zakresie. `HUMAN_REQUIRED` stosuj przy rzeczywistym konflikcie instrukcji, wyjściu poza zakres, decyzji o uprawnieniach lub autorytecie, nieodwracalnym skutku albo nierozstrzygniętej blokadzie środowiska/komunikacji.
- Uzasadniaj zmiany mierzalną bazą, niezależnym oracle i regresjami. Wybieraj najmniejszą odwracalną zmianę; zachowuj wynik nieudanych prób i nie zmieniaj testów wyłącznie po to, by uzyskać zielony wynik.
- Zachowuj `UNKNOWN`, dopóki brakujące dowody nie rozstrzygną pytania. Nie utożsamiaj parzystości logów, zgodności z własnymi testami i raportu diagnostycznego z trafnością semantyczną.
- Nie ustanawiaj arbitralnych limitów wywołań MCP ani budżetów tokenów, które blokują konieczne discovery. Ograniczaj wyłącznie zbędne powtórzenia i objętość odpowiedzi.
- Ogranicz publikację dowodów do jawnie zatwierdzonego zakresu. W iteracjach uruchamiaj testy celowane; pełny pytest, restart Desktop/backendu i produkcyjny FULL wykonuj dopiero w odpowiednim, zatwierdzonym etapie.

## BLOK FLOW / I06 — transport raportu

- Zakres: wyłącznie transport walkthrough.md dla I6/OPS-D1; bez commitowania zmian implementacyjnych, testu i tej dokumentacji.
- Proponowana nazwa: FLOW / I06 / FLOW — transport walkthrough I6.
- Zależności: focused suite I6 91 passed, 2 warnings; OPS-D1 read-only discovery. Wynik nie zamyka semantycznego oracle ani pełnego R01.5.
- Weryfikacja transportu: commit b4586ba1e8b67dde68325173f01683e5fbf02110 zawiera wyłącznie walkthrough.md i został wypchnięty na origin/main.
- Rzeczywista wiadomość tego commita: docs: record I6 oracle and OPS discovery. Został utworzony przed dostarczeniem reguły 21; nie przepisano historii. Proponowaną nazwę stosować przy kolejnych autoryzowanych commitach FLOW.
