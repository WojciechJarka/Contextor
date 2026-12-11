# R01.5-A-D2-EVIDENCE-AND-ORACLE

## STATUS

D2_DISCOVERY_COMPLETE; V1_EVIDENCE_COPIES_VALIDATED; INDEPENDENT_SEMANTIC_ORACLE_PARTIAL; I4_RUNTIME_ADOPTION_UNKNOWN. Brak FINAL PASS R01.5/MCP-01/R01/01.09-G14.

## FINDINGS

- DIRECT_EVIDENCE: zachowany wynik V1 jednoznacznie wskazał pliki faz B/C. Oryginały w historycznej per-user lokalizacji przeszły ponowną ścisłą walidację, a kopie zachowują 8/14 rekordów oraz kolejność. Są to dowody mechanizmu V1, nie nowej lokalizacji I4.
- USER_STATEMENT: użytkownik po wysłaniu raportu H1 potwierdził „Tak, oba zrestartowane i T=0”. Oświadczenie dotyczy Desktopu, Restart Backend i ustawienia T, ale nie jest niezależnym dowodem adopcji nowego resolvera. Nie uruchomiono w D2 prób runtime.
- CODE_PATH_PROVED: `tests/mcp/tools/test_get_project_architecture_full_reports.py:36` _install_runtime zapisuje ręcznie przygotowane raporty i monkeypatchuje lookup oraz LIVE; `:162` _read_architecture wywołuje zarejestrowane MCP .fn; `:165` semantic_capture używa isolated_dirs i wyłącza marker suppression. Te fixture są odpowiednie dla kontraktu odpowiedzi i izolowanego A/B, lecz nie dowodzą trafności raportów względem kodu.
- DIRECT_EVIDENCE: `tests/test_canonical_collision_code_parity.py:26` _write_sources i `:40` _run_full_and_load budują realne FULL na małym tmp repo i ładują stan; `:70` ma jawne, źródłowo ustalone oczekiwania dla braku kolizji. Ten test nie wywołuje publicznego get_project_architecture. `tests/test_completeness_freshness_parity_proof.py:43` _build_full_static_state uruchamia realną analizę, lecz jego oracle jest także wyprodukowany przez Contextora, więc nie jest niezależnym oracle semantycznym.

## COVERAGE MATRIX

| Kategoria | Istniejące symbole / zakres | Metoda oczekiwania | Ocena |
| --- | --- | --- | --- |
| Realny producent w małym repo | test_canonical_collision_code_parity.py:70-95; _write_sources:26-32, _run_full_and_load:40-63 | Ręcznie zapisany kod alpha/beta i oczekiwanie braku kolizji; realny FULL/stored state | PARTIAL: brak publicznego MCP-01 w tym samym teście |
| Ręczne raporty i kontrakt odpowiedzi | test_get_project_architecture_full_reports.py:36-158, 188-218 | _small_bundle zapisany ręcznie; porównanie odpowiedzi do tych samych payloadów | PARTIAL: kontrakt odczytu, nie oracle trafności analizy kodu |
| Niezależny end-to-end source→FULL→MCP | wymienione pliki nie zawierają połączenia | Brak niezależnego oczekiwania dla odpowiedzi MCP na realnych raportach | ABSENT w zbadanym zakresie |
| Brak/uszkodzenie raportu | test_get_project_architecture_full_reports.py:361-390, 731-748, 1028-1058 | Wymuszone brakujące/uszkodzone pliki i lookup failure; oczekiwane statusy ręczne | COVERED dla sprawdzonych wariantów |
| Historyczne vs LIVE | test_get_project_architecture_full_reports.py:763-802, 1165-1178 | Zmieniony raport historyczny i kontrolowany nowszy LIVE; ręczne granice authority | COVERED dla sprawdzonych wariantów |
| Nieprawidłowa selekcja | test_get_project_architecture_full_reports.py:680-690, 1014-1026 | Jawne błędne opcje i oczekiwane error codes | COVERED dla sprawdzonych wariantów |
| Output guard | test_get_project_architecture_full_reports.py:274-303, 803-819, 1077-1091 | Kontrolowany duży payload i 50 KiB, ręczne expectation statusu | COVERED dla sprawdzonych wariantów |
| Awaria logowania | test_get_project_architecture_full_reports.py:1093-1108 | Wymuszony błąd storage; równoważność odpowiedzi | COVERED dla sprawdzonej awarii |
| Dwa repo z tym samym basename | test_report_paths.py:41-53; test_mcp_report_paths.py:26-43 | Dwa realne rooty, odrębne katalogi/markery, ręczna oczekiwana izolacja | COVERED resolver; PARTIAL dla publicznego MCP-01 |
| Kontrakty docs/sygnatury | test_architecture_context_contracts.py:14-18,44-64 | inspect.signature i zawartość docs | COVERED kontrakt deklaratywny, bez trafności semantycznej |

## A/B DISCOVERY

- CONTRACT_PROVED: isolated_dirs (`tests/conftest.py:48`) kieruje STATE/OUTPUT/REGISTRY do tmp; autouse resolver logów w testach idzie do izolowanego per-user storage, a semantic_capture (`test_get_project_architecture_full_reports.py:165-169`) wyłącza suppression. _install_runtime utrzymuje te same ręczne raporty i kontrolowany LIVE dla porównywalnego wejścia. Nie trzeba dotykać produkcyjnego backendu.
- Możliwe miejsce pomiaru: perf_counter_ns bezpośrednio przed i po `architecture_tool.get_project_architecture(str(tmp_path), fields=[])`; T zmieniać przed pomiarem przez save_sample_limit w izolowanym STATE. Po każdym wywołaniu odczytać wyłącznie nowy JSONL, liczbę rekordów i bajtów. Sam czas całego narzędzia nie rozdziela kosztu loggera; jego przyrost OFF/ON wymaga powtórzeń i kontrolowanej zmienności. Nie ustalono progu ani nie wykonano benchmarku/profilera. Timingi pytest nie są miarą overhead.
- UNKNOWN: rzeczywisty narzut OFF/ON i niezależna poprawność semantyczna odpowiedzi. GPT Web powinien zaprojektować dosłowny eksperyment i niezależne oracle z pozytywnymi/negatywnymi przypadkami.

## ACTIONS / PUBLICATION

- USER_CONSENT: ograniczona zgoda na wskazane, zweryfikowane i zredagowane kopie w semantic_logs/published/.
- DIRECT_EVIDENCE: oba dokładne basename pochodziły z wyniku faz B/C V1, nie z mtime. Oryginały miały SHA256 odpowiednio `561124e4aef698b0f1fb3857a75876820f6625888759422c9ee5eb702cd25e06` i `54bfdbb247f66676762e4488c0fb6aa773bcaf0fc613cc447eb946787d410e04`. Ponownie sprawdzono końcowy LF, ścisły UTF-8/JSON bez duplicate keys/NaN/Infinity, schemat int 1, jednolite tool/ID, sekwencje, timestamp z offsetem, facts i limity. Sprawdzono inne stringi pod kątem ścieżek/sekretów, wynik pusty; nie było nieznanych pól top-level. Nie publikowano .partial.
- Redakcja: wyłącznie wartość `selection.facts.repository` w kopiach zastąpiona `<REDACTED_REPOSITORY>`. Pozostałe pola, liczba i kolejność rekordów zachowane. Oryginały niezmienione. Katalog docelowy sprawdzono pod kątem symlink/junction; kopie utworzono przez exclusive create, bez nadpisania.
- B, T=1, 8 rekordów: `semantic_logs/published/get_project_architecture_20261211T202027286904Z_baa6984f968a4d049faf399482f821cd.jsonl`, SHA256 kopii `e44a09e1c54193238d762b4e635dd4dadb5fb48fc9f4a796954c1c131e87a0f6`.
- C, T=100, 14 rekordów: `semantic_logs/published/get_project_architecture_20261211T202035383918Z_12e22d078e3c415c9c0668b72620bc10.jsonl`, SHA256 kopii `8fc8e576147c675cbe4757eab68b8ffdd3341fa991cb6980ccb2343512719287`.
- Kopie i walkthrough.md są jedynymi plikami dopuszczonymi do commita D2; raw, flow.txt, source/test/docs/rejestry nie są commitowane.

## TEST_RESULT

Nie uruchomiono nowego pytest ani FULL. Ponowna walidacja dwóch historycznych JSONL i ich redakcja przeszły. `git diff --check` dla zmienionych tracked docs: exit 0, tylko ostrzeżenie LF/CRLF. Discovery było read-only. Nie uruchomiono benchmarku ani nowego runtime MCP.

## LIMITATIONS

D2 nie dowodzi jakości semantycznej raportów; zgodność logu z odpowiedzią to tylko spójność wykonania. Nie testowano jeszcze nowej lokalizacji w backendzie po zgłoszonym restarcie. Testy negatywne są punktowe, nie wyczerpują wszystkich błędów. Redakcja została ograniczona do zaobserwowanych dwóch konkretnych plików. Brak pomiaru kosztu i progu. Brak FINAL PASS R01.5, MCP-01, R01, 01.09/G14.

## FILES_CHANGED

- audyt MCP.txt
- refaktoryzacja MCP.md
- semantic_logs/published/get_project_architecture_20261211T202027286904Z_baa6984f968a4d049faf399482f821cd.jsonl
- semantic_logs/published/get_project_architecture_20261211T202035383918Z_12e22d078e3c415c9c0668b72620bc10.jsonl

walkthrough.md jest raportem. Wcześniejsze lokalne zmiany I1–I4 i plik audyt.txt pozostają niecommitowane; flow.txt jest plikiem użytkownika, nieedytowanym tutaj. Poniżej znajduje się pełny diff D2 obu rejestrów względem ich lokalnego stanu sprzed tej iteracji. Dwie zredagowane kopie logów są osobnymi opublikowanymi plikami z hashami w sekcji PUBLICATION; zgodnie z aktualnym flow ich treści nie są powielane w raporcie.

## ACTUAL_DIFF / FULL_DIFF

```diff
diff --git a/audyt MCP.txt b/audyt MCP.txt
--- a/audyt MCP.txt
+++ b/audyt MCP.txt
@@ -482,0 +483,11 @@
+=== R01.5-A-D2-EVIDENCE-AND-ORACLE (2026-12-11) ===
+
+STATUS: historyczne dowody V1 przygotowane jako dwie zredagowane kopie do publikacji; discovery niezależnych oracles i kosztu, bez nowej próby runtime i bez certyfikacji semantycznej MCP-01. Użytkownik potwierdził restart Desktopu i backendu oraz T=0 po wysłaniu poprzedniego raportu; to USER_STATEMENT, nie niezależny dowód adopcji I4.
+
+PUBLIKACJA: tylko dwa jednoznacznie przypisane JSONL V1, fazy B (T=1, 8 rekordów) i C (T=100, 14 rekordów), skopiowane do semantic_logs/published/ po ścisłej walidacji. W kopiach zastąpiono wyłącznie selection.facts.repository znacznikiem <REDACTED_REPOSITORY>; pozostałe pola nie wykazały prywatnych ścieżek/sekretów w kontrolowanym skanie. Oryginały w historycznej lokalizacji per-user pozostają bez zmian. Kopie nie dowodzą adopcji nowego resolvera I4.
+
+MACIERZ: rzeczywisty producent w małym tmp repo istnieje w testach FULL, lecz połączenie z publicznym get_project_architecture i niezależnym oracle jest ABSENT; hand-authored _small_bundle i _install_runtime dają PARTIAL dla kontraktu odczytu, nie dla trafności analizy. Braki/uszkodzenia, selekcja, historyczne-vs-LIVE, guard i awaria loggera są COVERED jako kontrolowane przypadki kontraktowe; nie dowodzą wszystkich kombinacji błędów. Izolacja dwóch repo o tym samym basename jest COVERED dla resolvera raportów, PARTIAL dla publicznego MCP-01. Izolowany pomiar A/B jest wykonalny na istniejących fixture, lecz nie został uruchomiony; brak progu wydajności i wyniku overhead.
+
+OGRANICZENIA: bez zmian produkcyjnych/testowych, bez FULL/pełnego pytest/profilera/T/restartu. Bez niezależnej oceny semantycznej odpowiedzi i bez pomiaru kosztu. Nowy resolver I4 pozostaje niezweryfikowany w runtime. R01.5, MCP-01, R01, 01.09/G14 pozostają otwarte. Szczegóły i hash kopii w walkthrough.md etapu D2.
+
+=== END R01.5-A-D2-EVIDENCE-AND-ORACLE ===
diff --git a/refaktoryzacja MCP.md b/refaktoryzacja MCP.md
--- a/refaktoryzacja MCP.md
+++ b/refaktoryzacja MCP.md
@@ -522,0 +523,7 @@
+## R01.5-A-D2-EVIDENCE-AND-ORACLE — dowody i niezależne orakle
+
+Po ograniczonej zgodzie użytkownika przygotowano do publikacji dwie konkretne kopie historycznych logów V1: `semantic_logs/published/get_project_architecture_20261211T202027286904Z_baa6984f968a4d049faf399482f821cd.jsonl` (B, T=1, 8 rekordów) oraz `semantic_logs/published/get_project_architecture_20261211T202035383918Z_12e22d078e3c415c9c0668b72620bc10.jsonl` (C, T=100, 14 rekordów). Walidacja ponownie sprawdziła UTF-8, LF, ścisły JSON, schemat, ID, sekwencje i limity; w kopiach tylko `selection.facts.repository` zastąpiono znacznikiem `<REDACTED_REPOSITORY>`. Oryginały pozostały w dawnej lokalizacji per-user. Hash i dokładny zakres publikacji są w walkthrough.md D2. Kopie nie dowodzą adopcji resolvera I4.
+
+Macierz pokrycia: realny FULL na małym tmp repo istnieje w testach producenta, lecz end-to-end z publicznym `get_project_architecture` i niezależnymi oczekiwaniami jest ABSENT. `_small_bundle`/`_install_runtime` dają PARTIAL dla kontraktu odczytu, nie trafności analizy. Braki/uszkodzenia raportu, selekcja, historyczne-vs-LIVE, guard i awaria loggera mają kontrolowane testy kontraktowe (COVERED w sprawdzonych scenariuszach). Dwa repozytoria z tym samym basename są COVERED na poziomie resolvera raportów, PARTIAL dla publicznego MCP-01. Istniejące fixture pozwalają przygotować izolowany pomiar A/B całego wywołania z T=0/1/MAX; nie wykonano go, nie ustalono wyniku narzutu ani progu.
+
+Użytkownik po poprzednim raporcie potwierdził restart Desktopu i backendu oraz T=0. To oświadczenie użytkownika, nie niezależny dowód załadowania nowego resolvera. W D2 nie uruchomiono FULL, pełnego pytest, profilera, restartu ani próby runtime I4. R01.5, MCP-01, R01 i 01.09/G14 pozostają otwarte.
```

## NEXT_STEP

Opublikować wyłącznie walkthrough.md i dwie wymienione zredagowane kopie. Przekazać pełne SHA GPT Web. W następnym etapie niezależnie zweryfikować nową lokalizację runtime, semantyczną trafność odpowiedzi i koszt według dosłownej instrukcji; do tego czasu nie deklarować FINAL PASS.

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
