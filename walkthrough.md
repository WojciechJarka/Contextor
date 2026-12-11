# R01.5-A-I6-ORACLE-FIX_AND_OPS-D1

Data: 2026-12-11
Zakres: naprawa jednej niezgodnej asercji testu oraz read-only discovery granicy Desktop/backend/LIVE, zmiany repozytorium i parzystości FULL.

## STATUS

I6: poprawiona jedna asercja testowa, testy celowane PASS (91 passed, 2 warnings).
OPS-D1: discovery źródłowe zakończone w opisanym zakresie; nie uruchamiano Desktopu, backendu, LIVE ani produkcyjnego FULL.
To nie jest FINAL PASS R01.5, MCP-01, R01 ani 01.09/G14. Pełny suite R01 po F4 pozostaje nieudokumentowany.

## ETAP A — korekta negatywnej asercji oracle

### Findings i klasyfikacja

- DIRECT_EVIDENCE: contextor/mcp/tools/get_project_architecture.py:126-133 tworzy dla brakującego ukończonego raportu obiekt z available=false, state="unavailable" i reason zawierającym nazwę raportu.
- CODE_PATH_PROVED: przypadek braku summary w teście zwraca dokładnie ten obiekt; wcześniejsza asercja oczekująca None nie odpowiadała ścieżce implementacji.
- Zmieniono wyłącznie asercję w nowym teście tests/mcp/tools/test_project_architecture_source_oracle.py. Nie zmieniono produkcji ani innych oczekiwań.
- Pozytywne oczekiwania oracle pozostają policzone niezależnie z małych grafów źródłowych: left nodes=2, hard edges=1, collisions=0; right nodes=3, hard edges=2, collisions=0. Kontrolowany LIVE unavailable jest osobnym warunkiem testu.
- NEGATIVE_SCOPE: korekta kształtu odpowiedzi nie rozszerza niezależnego oracle na wszystkie metryki graph/artifacts/cycles ani wszystkie warianty błędów. Semantyczna ocena MCP-01 pozostaje PARTIAL.

### Test

Uruchomiono dokładnie:

    .venv\Scripts\python.exe -m pytest tests/mcp/tools/test_project_architecture_source_oracle.py tests/mcp/tools/test_get_project_architecture_full_reports.py tests/test_semantic_log_paths.py -q --tb=short

Wynik: 91 passed, 2 warnings in 10.10s. Ostrzeżenia to deprecations Authlib; nie są failure testu.

## ETAP B — przeniesione dowody I5

- I5 pomiar A/B: 12 sparowanych bloków, rotowana kolejność, jedna rozgrzewka na wariant. Mediany całego wywołania: T=0 3.393 ms; T=1 7.363 ms (sparowany przyrost mediany 4.040 ms, 119.1% mediany T=0); T=100 10.133 ms (przyrost 7.256 ms, 213.9%). T=0: 0 rekordów/0 B; T=1: 8/2304 B; T=100: 14/3865 B. To nie jest izolowany koszt loggera ani prognoza produkcyjna; brak progu i p99.
- I5 runtime nowego resolvera: T=0/100/0; faza środkowa utworzyła jeden JSONL w semantic_logs/raw, nie w starej lokalizacji per-user; .partial nie powstał; T przywrócono do 0. Badany MCP zwrócił status ok i kompletny bundle. Zaobserwowana backend identity była taka sama przed i po. To dowód badanej ścieżki, nie atestacja całego procesu.
- Opublikowana kopia fazy C: semantic_logs/published/get_project_architecture_20261211T210252672106Z_e8612cf748a44aefbec5dee779b914cd.jsonl. SHA256 źródła 505359df52b7bb779250bc7f5b664c087b4dddc28e0add8c7d9745000296f651; kopii e8bd3136b56cb046d3f5016c6d2a210a8776d7522e70d2dd2716749bf34f37e4. W kopii zredagowano wyłącznie selection.facts.repository.
- Odczyt tej kopii przez audytora: 14 rekordów, 7 report_read, revision 138, workspace_sync unverified, cycle_semantics stale, historyczne binding false. Log parity nie rozstrzyga semantycznej trafności raportu.
- W I5 get_project_architecture(fields=[]) odczytał wszystkie siedem raportów; odpowiedź miała 1,370,218 bajtów. Wybiórcze pobieranie pozostaje otwarte (01.02).
- Po readiness probe wystąpiło ostrzeżenie o zamknięciu sesji HTTP; root cause pozostaje UNKNOWN. Nie przypisano go do unavailable ani konkretnej awarii.

## ETAP OPS-D1 — granice lifecycle, repozytorium i FULL

### Discovery i dowody

Contextor MCP discovery wykonano przed literalnym sprawdzaniem. Odczyty źródła LIVE wskazywały canonical revision 139 i workspace_sync verified dla źródeł GUI/backend użytych w tym etapie. Odczyt get_symbol_lineage dla ContextorGUI.on_closing miał workspace_sync unverified; nie używam go jako dowodu treści źródła. Rozważono też contextor_fact_lineage; bieżące pytanie dotyczyło ownerów i granicy procesu Desktop, a nie pochodzenia faktów kanonicznego modelu. Symbol lineage nie zastępuje źródłowego zakresu.

| Obszar | CODE_PATH_PROVED / dokładne źródło | Granica wnioskowania |
|---|---|---|
| Start i pojedynczy Desktop | run_contextor.bat:153-184 sprawdza backend, uruchamia go jeśli brak, a następnie uruchamia main.py --gui. contextor/__main__.py:44-70 używa DesktopSingleInstance; druga instancja sygnalizuje istniejącą i kończy. contextor/ui/single_instance.py:31-83 implementuje mutex/event. | To nie jest publiczna operacja restart_desktop. Wyszukanie restart_desktop i switch_repository w Python package contextor oraz tests nie zwróciło trafień; nie wyklucza zewnętrznych skryptów poza zakresem. |
| Zamknięcie Desktopu | contextor/ui/gui.py:2418-2542 ustawia closing, anuluje callbacki, sygnalizuje anulowanie FULL, czeka w ograniczonych oknach, kończy pule procesów, zatrzymuje watchery/feeds, zwalnia claim Desktopu, a przy własności backendu próbuje shutdown i w razie potrzeby kończy PID tree. | To ścieżka zamknięcia GUI, nie osobny restart. Nie wykonywano jej w I6. |
| MCP backend | contextor/ui/gui.py:265-345 uruchamia/claimuje backend; :582-654 tworzy osobny subprocess. contextor/mcp_server.py:1385-1405 monitoruje owner claim co 0.75 s i ustawia should_exit po stwierdzeniu revocation; :1432-1451 uruchamia server i watchdog. Shutdown hook :776-794 zatrzymuje analysis jobs i pule procesów; wywołanie jest przy :1565. | MCP backend jest osobnym procesem, ale jego owner claim wiąże go z Desktopem. Nie wynika z tego, że backend przetrwa zamknięcie Desktopu; launcher przy następnym starcie sprawdza i może go uruchomić. Stan backend ready nie jest dowodem gotowości GUI ani kanonicznego LIVE. |
| LIVE runtime | contextor/core/live_state/runtime.py:829-875 opisuje/uruchamia osobny owner-scoped subprocess; :983-1055 weryfikuje tożsamość repo i przyjęcie klienta Desktop z owner_pid, owner_token i desktop_instance_id. contextor/ui/gui.py:1878-1990 uruchamia/ponownie wykorzystuje watcher per repo_id. | LIVE, MCP backend i GUI to odrębne ownership/lifecycle warstwy. Zamknięcie GUI próbuje zwolnić klienta i warunkowo wyłączyć usługę, gdy claim/token pasują. Nie wykonywano restartu ani testu awarii procesu. |
| Wybór repozytorium | contextor/ui/gui.py:1018-1028 browse_repository aktualizuje repo_path_var, wybrany LIVE root, zapisuje wybór i uruchamia watcher nowego root. :942-959 synchronizuje wybrany root. :1089-1101 blokuje przy analizie przyciski Analyze/Test/Restart Backend, ale nie kontrolki ścieżki repo. | Zmiana wyboru nie jest osobnym MCP API ani transakcyjnym przełączeniem. Istniejące watchery są utrzymywane per repo i mogą być ponownie wybrane. Nie udowodniono zachowania podczas rzeczywistego wyścigu. |
| FULL podczas zmiany wyboru | contextor/ui/gui.py:1416-1460 odczytuje i rozwiązuje root dla bieżącej analizy; worker :1586-1632 uruchamia FULL dla przechwyconego path. | INFERENCE: zmiana wyboru repo podczas aktywnej analizy może pozostawić tę analizę pracującą na wcześniej przechwyconym root, podczas gdy UI wskazuje nowy root. Nie jest to dowód błędu ani niepoprawnego wyniku. |
| Wspólny właściciel FULL | Desktop: contextor/core/analysis/full_analysis_history.py:30-158 zapisuje receipt po wyniku i opakowuje runner. Wspólny runner: contextor/core/analysis/full_analysis_coordinator.py:41-128 uzyskuje per-repository lease i wywołuje canonical facade. MCP: contextor/mcp/tools/analyze_project.py:7-18 rozpoczyna job; contextor/mcp/analysis_jobs.py:359-428 wykonuje project przez ten sam run_full_analysis_exclusive, a :592-705 zapisuje job id/status na dysku i uruchamia worker. | Główny FULL ma wspólny coordinator, lecz inne ownership i asynchroniczne powierzchnie wejściowe. Desktop receipt powstaje po zakończeniu; MCP ma trwały queued/running job i jawne job_id. Nie testowano przerwania w tym etapie. |
| Shutdown jobów MCP | contextor/mcp/analysis_jobs.py:66-91 ustawia shutdown event, powiadamia condition, dołącza worker do łącznego deadline i zwraca liczbę wciąż aktywnych zadań. :206-269 rekoncyliuje osierocony persisted queued/running job jako interrupted; status może być później odczytany przez repo_path i job_id. | To nie zapewnia wznowienia przerwanego obliczenia. Zapis statusu nie jest dowodem opublikowania poprawnego LIVE modelu. |
| Stan repo/UI/cache i raporty | contextor/ui/path_memory.py:23-55 przechowuje jeden user-level ui_state.json; contextor/core/paths.py:492-510 wskazuje state_dir. Output: paths.py:121-180 wiąże repository output z registry identity; :228-266 rozdziela current od snapshot przez run_id. Cache: :415-435 używa repo_id, a przed rejestracją zachowuje legacy root-derived key. | Wybrany repo path jest stanem UI użytkownika, a output/cache mają namespace repozytorium. To dowód rozdziału ścieżek, nie gwarancja izolacji wszystkich danych pomocniczych lub zewnętrznych pluginów. |
| FULL parity tests | tests/test_desktop_mcp_canonical_parity.py:792+ porównuje projekcję wszystkich pól RepositoryAnalysisState, writer/provenance, state file, source bytes i przyrost revision. tests/test_desktop_mcp_live_incremental_parity.py:252+ porównuje watcher Desktop/MCP incremental z fresh FULL w fixture. | Testy są źródłowym dowodem ich asercji, nie nowym wynikiem wykonania w I6. Canonical parity test stubbing/synchronizuje GUI worker i MCP status; LIVE endpoint jest nieobecny, publish status not_attempted. Testy nie potwierdzają równości zewnętrznych plików raportów/indexów ani restartu Desktopu. |

### Wniosek OPS-D1

- CODE_PATH_PROVED: Desktop, persistent MCP backend, per-repo LIVE runtime i asynchroniczne MCP jobs mają różne identyfikatory właściciela, cykle życia i mechanizmy statusu. Jedno polecenie restartu nie powinno być projektowane bez oddzielnego kontraktu dla każdej warstwy.
- CODE_PATH_PROVED: Desktop i MCP FULL prowadzą do wspólnego per-repository coordinator/facade. Istniejące testy obejmują canonical-state parity i oddzielnie incremental parity w fixture.
- UNKNOWN: rzeczywisty restart Desktopu, adopcja świeżego backendu, recovery end-to-end po ubiciu procesu, parzystość plików raportów i zachowanie współbieżnego repo switch nie były badane.
- Nie wykonano implementacji operacyjnej, restartu, repo switch, produkcyjnego FULL ani testów OPS-D1.
- Normatywna polityka autonomii została dopisana do refaktoryzacja MCP.md. Nie dopisano raportu wyników do audyt MCP.txt, ponieważ nadrzędna instrukcja tej sesji ogranicza raporty, findings i evidence wyłącznie do walkthrough.md; I6 i OPS-D1 pozostają zapisane tutaj.

## FILES_CHANGED

1. tests/mcp/tools/test_project_architecture_source_oracle.py — w I6 zmieniono tylko jedną asercję. Plik był już nieśledzony przed I6; nie został staged ani commitowany.
2. refaktoryzacja MCP.md — dodano normatywną sekcję polityki autonomii i granic operacyjnych oraz metadane bloku FLOW/I06: zakres, proponowaną nazwę, zależności i weryfikację.

walkthrough.md jest raportem tego etapu, nie jest wymieniany jako zmieniony plik produkcyjny/testowy.

## ACTUAL_DIFF / FULL_DIFF

Pełna różnica testu względem treści I5:

    @@
         assert missing["status"] == "partial"
         assert missing["report_catalog"]["summary"]["available"] is False
    -    assert missing["reports"]["summary"] is None
    +    assert missing["reports"]["summary"] == {
    +        "available": False,
    +        "state": "unavailable",
    +        "reason": "Completed project report not found: summary.json",
    +    }
         assert missing["reports"]["name_collisions"]["total_collisions"] == 0

Pełna nowa sekcja dopisana do refaktoryzacja MCP.md:

    +## R01.5-A — polityka autonomii i granic operacyjnych
    +
    +- Prompty architektoniczne i oczekiwane wyniki traktuj jako hipotezy. Przed zmianą sprawdzaj źródło, kontrakt, niezależne oczekiwania oraz wpływ na istniejące mechanizmy.
    +- Kontynuuj samodzielnie w zatwierdzonym, odwracalnym zakresie. `HUMAN_REQUIRED` stosuj przy rzeczywistym konflikcie instrukcji, wyjściu poza zakres, decyzji o uprawnieniach lub autorytecie, nieodwracalnym skutku albo nierozstrzygniętej blokadzie środowiska/komunikacji.
    +- Uzasadniaj zmiany mierzalną bazą, niezależnym oracle i regresjami. Wybieraj najmniejszą odwracalną zmianę; zachowuj wynik nieudanych prób i nie zmieniaj testów wyłącznie po to, by uzyskać zielony wynik.
    +- Zachowuj `UNKNOWN`, dopóki brakujące dowody nie rozstrzygną pytania. Nie utożsamiaj parzystości logów, zgodności z własnymi testami i raportu diagnostycznego z trafnością semantyczną.
    +- Nie ustanawiaj arbitralnych limitów wywołań MCP ani budżetów tokenów, które blokują konieczne discovery. Ograniczaj wyłącznie zbędne powtórzenia i objętość odpowiedzi.
    +- Ogranicz publikację dowodów do jawnie zatwierdzonego zakresu. W iteracjach uruchamiaj testy celowane; pełny pytest, restart Desktop/backendu i produkcyjny FULL wykonuj dopiero w odpowiednim, zatwierdzonym etapie.

Pełna druga sekcja dopisana do refaktoryzacja MCP.md:

    +## BLOK FLOW / I06 — transport raportu
    +
    +- Zakres: wyłącznie transport walkthrough.md dla I6/OPS-D1; bez commitowania zmian implementacyjnych, testu i tej dokumentacji.
    +- Proponowana nazwa: FLOW / I06 / FLOW — transport walkthrough I6.
    +- Zależności: focused suite I6 91 passed, 2 warnings; OPS-D1 read-only discovery. Wynik nie zamyka semantycznego oracle ani pełnego R01.5.
    +- Weryfikacja transportu: commit b4586ba1e8b67dde68325173f01683e5fbf02110 zawiera wyłącznie walkthrough.md i został wypchnięty na origin/main.
    +- Rzeczywista wiadomość tego commita: docs: record I6 oracle and OPS discovery. Został utworzony przed dostarczeniem reguły 21; nie przepisano historii. Proponowaną nazwę stosować przy kolejnych autoryzowanych commitach FLOW.

ACTUAL_DIFFS=NONE dla produkcji.

## GIT / NEXT STEP

Commit b4586ba1e8b67dde68325173f01683e5fbf02110 zawierał wyłącznie walkthrough.md i jest już na origin/main. Po regule commitów I6 odnotowano w refaktoryzacja MCP.md; tę zmianę i test pozostawić unstaged. Dla tej aktualizacji walkthrough użyć wyłącznie autoryzowanego transportu FLOW z nazwą BLOK / ZADANIE / TYP. Nie przepisywać historii. Wątek GPT Web ma niewysłany szkic; nie wpisywać SHA do niepustego pola. Kontynuować dopiero gdy pole będzie puste i stan GPT Web będzie bez generowania. Nie deklarować FINAL PASS.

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
