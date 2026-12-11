# R01.5-A-FINAL-RUNTIME-V1 — rzeczywisty MCP

STATUS: RUNTIME_MECHANISM_VERIFIED dla badanego get_project_architecture przy T=0/1/100/0. Nie jest to FINAL PASS MCP-01, R01, 01.09/G14 ani atestacja całego backendu.

## FINDINGS

- DIRECT_EVIDENCE: cztery rzeczywiste wywołania Contextor MCP get_project_architecture(repo_path=bieżący root, fields=[]) zwróciły status ok, report_bundle_state complete, selected_fields=[], LIVE available=true. Nie użyto bezpośredniego lokalnego wywołania funkcji narzędzia.
- DIRECT_EVIDENCE: T=1 i T=100 wytworzyły po jednym nowym, odrębnym pliku JSONL z różnymi invocation_id; przy obu T=0 nie powstał nowy plik. Nie stwierdzono .partial.
- CODE_PATH_PROVED: ustawienie T jest czytane przez begin_semantic_log na początku każdego nowego wywołania. Obserwacja logów dowodzi adopcji badanego mechanizmu przez działającą ścieżkę MCP.
- UNKNOWN: wynik nie identyfikuje wszystkich załadowanych modułów/bytecode backendu ani nie certyfikuje pozostałych narzędzi.

## GUI_USER_EVIDENCE

- DIRECT_EVIDENCE: zrzut użytkownika pokazał suwak obok MCP Logs z T: 0 w oknie Desktop.
- USER_STATEMENT: użytkownik napisał „live działa proceduj”. Nie traktowano tego jako dowodu ręcznego restartu backendu.

## BACKEND_IDENTITY

- DIRECT_EVIDENCE: istniejący get_backend_status przed i po fazach zwrócił running, ready=true; instance_id, PID, creation_time i started_at były identyczne. Odczyt jest z utrwalonego rekordu z kontrolą tożsamości procesu i authenticated readiness probe. Nie ujawniam identyfikatora/PID w publicznym raporcie.
- LIMITATION: równa canonical_revision nie była użyta jako dowód tożsamości. Status backendu nie atestuje całego załadowanego kodu.

## SETTINGS_BEFORE_AFTER

- DIRECT_EVIDENCE: początkowo load_sample_limit()=0 i plik ustawienia nie istniał. Resolver lokalizacji działał; katalog logów również początkowo nie istniał. Nie znaleziono niepoprawnego pliku konfiguracji.
- ACTIONS: wartości 1, MAX_SAMPLE_LIMIT=100 i 0 zapisano wyłącznie przez save_sample_limit; przed każdą fazą odczytano żądaną wartość. W bloku finally ponownie odczytano T=0.
- DIRECT_EVIDENCE: końcowy plik ustawienia istnieje i zawiera dokładnie 0; wartość początkowa została przywrócona. Nie usunięto pliku, ponieważ usunięcie nie jest wymagane do przywrócenia T i mogłoby kolidować ze zmianą zewnętrzną. Różnica w istnieniu pliku jest jawna.
- UNKNOWN: nie ma dowodu zupełnego braku współbieżnej aktywności poza obserwowanymi odczytami i porównaniami stanu.

## PHASES A–D

| Faza | T | MCP | Nowe JSONL / partial | Point counts | Zgodność / ograniczenia |
| --- | ---: | --- | --- | --- | --- |
| A | 0 | ok; bundle complete; LIVE available | 0 / 0 | brak | Brak logu jest zgodny z wyłączeniem, sam nie dowodzi adopcji. |
| B | 1 | ok; bundle complete; LIVE available | 1 / 0 | selection 1, report_read 1, cycle_report_validation 1, live_lookup 1, live_overlay 1, materialization 1, output_guard 1, response 1 | report_read dotyczy summary, 2883 B = catalog; selection=[], response=ok, overlay zgodny z odpowiedzią. |
| C | 100 | ok; bundle complete; LIVE available | 1 / 0 | selection 1, report_read 7, cycle_report_validation 1, live_lookup 1, live_overlay 1, materialization 1, output_guard 1, response 1 | report_read obejmuje dokładnie siedem pól katalogu w jego kolejności, a każde serialized_bytes zgadza się z odpowiednim polem; selection=[], response=ok, overlay zgodny. |
| D | 0 | ok; bundle complete; LIVE available | 0 / 0 | brak | Odczyt T=0 po przywróceniu. |

Pola report_read fazy C w kolejności: summary, structure, name_collisions, artifacts_compact, graph_analytics, report_diff, cycle_semantics. Nie hardkodowano liczby raportów w walidacji; porównano ją z rzeczywistym katalogiem odpowiedzi. Każda faza zwróciła canonical_revision=132, canonical_state=fresh, provenance=live i workspace_sync=unverified. Rewizja nie zmieniła się podczas próby; nie wnioskuję z tego o tożsamości procesu ani pełnej synchronizacji workspace.

## VALIDATION

- DIRECT_EVIDENCE: oba nowe pliki kończą się LF, dekodują się ścisłym UTF-8 i każdy wiersz jest odrębnym obiektem JSON. Parser odrzucał duplicate keys oraz NaN/Infinity. W każdym pliku schema_version jest dokładnie int 1, invocation_id jest jeden i niepusty, tool=get_project_architecture, sequence=1..n, timestamp ma offset, point jest niepusty, facts jest dict. Faza B ma 8 rekordów, C ma 14; limity per point <= T. Identyfikatory wywołań B i C są różne.
- DIRECT_EVIDENCE: selection.selected_fields=[] w obu logach odpowiada odpowiedziom. response.status=ok odpowiada statusowi wyniku implementacji, nie kopercie transportowej. live_overlay canonical_revision/state/provenance/workspace_sync zgadza się z odpowiedzią. Brak cycle_projection przy fields=[]. cycle_report_validation ma outcome=valid_structure, ale report_live_binding_verified=false; nie utożsamiam historycznego raportu z LIVE.
- DIRECT_EVIDENCE: report_read B zapisuje tylko pierwszy raport summary przy T=1; C zapisuje wszystkie siedem przy T=100, w kolejności katalogu, z zgodnymi serialized_bytes. Nie skopiowano pełnych logów ani prywatnych ścieżek do GitHub.

## LIMITATIONS

Brak porównania bajtowego odpowiedzi przy zmieniającym się LIVE; deterministyczna równoważność była testowana w I2. Brak pomiaru overhead/profilera. Brak dowodu dla możliwych błędów, których w tej próbie nie było. Nie wykonano FULL, pełnego pytest, restartu ani analizy repo. Brak .partial dotyczy tylko tej próby.

## ACTIONS / TEST_RESULT

Przeprowadzono cztery wywołania MCP i walidację dwóch nowych logów. RUNTIME_MECHANISM_VERIFIED w opisanym zakresie. Nie zmieniono produkcji, testów ani rejestrów. Nie dotykano audyt.txt.

## FILES_CHANGED

NONE (source/test/docs). Zmieniono tylko walkthrough.md jako raport.

ACTUAL_DIFF=DIFFS=NONE

## NEXT_STEP

Przekazać SHA raportu do GPT Web i pobrać nową instrukcję. Ocena pilota i ewentualne wpisy do rejestrów należą do kolejnego etapu; nie deklarować FINAL PASS MCP-01, R01 ani 01.09/G14.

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
