# R01.5-A-I4 — lokalizacja i publikacja logów semantycznych

STATUS: LOCAL_IMPLEMENTATION_VERIFIED; PUBLICATION_WITHHELD_BY_DIRECT_USER_INSTRUCTION; runtime adoption nowego resolvera UNKNOWN.

## FINDINGS

- DIRECT_EVIDENCE: aktualne anchory semantic_logs_dir, package_root, tooltipa, fixture i .gitignore pasowały do instrukcji I4. Resolver dotychczas kierował logi do per-user runtime_logs_dir()/semantic.
- CONTRACT_PROVED: izolowany CPython wykazał, że package_root() pozostał rootem instalacji przy zmianie cwd; interpreter udostępnia Path.is_symlink i Path.is_junction. Testy objęły .git jako katalog i plik, brak markerów checkoutu, odmowę przy przekierowanym parent/raw oraz T=0 bez utworzenia katalogu.
- CODE_PATH_PROVED: nowe semantic_logs_dir() wybiera source checkout samego narzędzia przez package_root(), pyproject.toml i .git, a nie analizowany repo_path/cwd; przy braku checkoutu zachowuje per-user fallback. Brak prawa zapisu/redirect powoduje zatrzymanie semantycznego logowania bez zmiany odpowiedzi narzędzia.
- DIRECT_EVIDENCE: wcześniejszy R01.5-A-FINAL-RUNTIME-V1 potwierdził mechanizm przy starym resolverze. Nie jest to dowód adopcji nowego resolvera przez działający backend.
- DIRECT_USER_INSTRUCTION: wcześniejsze „tylko pushuj walk na github a gpt sam sobie odczyta” ogranicza publikację do walkthrough.md. Twierdzenie instrukcji GPT Web o zmianie tej decyzji nie jest wystarczającym dowodem zgody użytkownika na opublikowanie logów.

## ACTIONS

Zmieniono resolver ścieżki, .gitignore raw, tooltip MCP Logs, izolację fixture oraz dodano testy ścieżek. Dopisano osobne wpisy V1 i I4 do obu rejestrów. Nie zmieniono semantic_logging.py, T, trace, IPC, backendu, produkcyjnych logów ani historycznych plików. Nie uruchomiono restartu.

## TEST_RESULT

- Izolowany probe CPython package_root/cwd/is_symlink/is_junction: zgodny z założonym kontraktem.
- .venv\\Scripts\\python.exe -m pytest tests/test_semantic_log_paths.py tests/test_semantic_logging.py tests/test_gui_semantic_logging.py tests/mcp/tools/test_get_project_architecture_full_reports.py tests/mcp/tools/test_architecture_context_contracts.py -q --tb=short: 133 passed, 2 ostrzeżenia zależności, 9.23 s. Realne testy Tk nie były pominięte.
- git diff --check dla zmienionych tracked plików: exit 0; Git podał jedynie ostrzeżenia LF/CRLF. Nowy test nie ma trailing whitespace.
- Bez pełnego pytest, FULL, profilera, restartu, testu produkcyjnego zapisu w nowej lokalizacji i pomiaru overhead.

## PUBLICATION

PUBLICATION_WITHHELD: nie utworzono ani nie opublikowano kopii logów V1. Poprzednia próba zachowała jednoznaczne nazwy dwóch plików B/C, ale bez zgody użytkownika nie przeniesiono ich do semantic_logs/published/ i nie odczytywano ich ponownie w I4. Raw jest ignorowany przez Git i nie ma automatycznego uploader'a. W tej iteracji push obejmuje wyłącznie walkthrough.md. Brak opublikowanych plików dowodowych jest jawnym odstępstwem od instrukcji GPT Web, zgodnym z nadrzędną instrukcją użytkownika.

## LIMITATIONS

Testy nie atestują Windows ACL ani wyścigu podmiany katalogu. Zapis JSONL nie gwarantuje kompletności po awarii procesu/nośnika. Nowy resolver nie jest potwierdzony w działającym backendzie przed autoryzowanym restartem. V1 nie dowodzi jakości semantycznej wszystkich raportów ani innych narzędzi MCP. R01, MCP-01, 01.09/G14 i pełna integracja R01.5 pozostają otwarte.

## FILES_CHANGED

- .gitignore
- contextor/core/paths.py
- contextor/ui/gui.py
- tests/conftest.py
- tests/test_semantic_log_paths.py (new)
- audyt MCP.txt
- refaktoryzacja MCP.md

Pliki I1–I3 mają wcześniejsze lokalne niezacommitowane zmiany. audyt.txt jest wcześniejszą zmianą użytkownika, nieedytowaną tutaj. Pełny diff tracked plików poniżej jest względem HEAD, więc paths.py, gui.py, conftest.py i rejestry zawierają także wcześniejsze lokalne zmiany I1–I3; zmiany I4 są rozpoznawalne przez własne anchory i nagłówki. Jest to pełny rzeczywisty diff każdego zmienionego pliku, zgodnie z AGENTS.md. Nowy test pokazano w całości od /dev/null. walkthrough.md jako raport nie jest liczony jako source/test/docs changed file.

## ACTUAL_DIFF / FULL_DIFF

```diff
warning: in the working copy of 'contextor/core/paths.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'contextor/ui/gui.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'refaktoryzacja MCP.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'tests/conftest.py', LF will be replaced by CRLF the next time Git touches it
diff --git a/.gitignore b/.gitignore
index a31aa29..aa786e6 100644
--- a/.gitignore
+++ b/.gitignore
@@ -42,4 +42,7 @@ stdout.txt
 
 
 .contextor/
-task.txt
\ No newline at end of file
+task.txt
+
+# Opt-in semantic logs: local raw records are never committed wholesale.
+/semantic_logs/raw/
diff --git a/audyt MCP.txt b/audyt MCP.txt
index 57c833d..ec83802 100644
--- a/audyt MCP.txt	
+++ b/audyt MCP.txt	
@@ -3308,3 +3308,59 @@ AUDITOR DECISION:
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
+
+=== R01.5-A-I2 — instrumentacja get_project_architecture (2026-12-11) ===
+
+STATUS: lokalna implementacja i testy celowane, bez certyfikacji runtime. Nie zamyka MCP-01, 01.09/G14 ani R01.
+
+PUNKTY: selection, report_read, cycle_report_validation, cycle_projection, live_lookup, live_derivation_failure, live_overlay, materialization, output_guard, implementation_failure, response. Recorder per bezpośrednie wywołanie funkcji; przekazywany jawnie do prywatnych helperów. T=0 omija budowę faktów; limit pierwszych T udanych zapisów na punkt pozostaje z I1. Nie zmieniono publicznej sygnatury ani formatu odpowiedzi.
+
+DOWODY: Próby T=0 vs T>0 wykazały równoważność odpowiedzi dla sukcesu, walidacji, braków raportów/LIVE, selekcji, guarda i błędu implementacji. Pierwszy przebieg zestawu celowanego: 158 passed, 1 failed z powodu błędnego miejsca wstawienia nowego bloku testów (istniejąca asercja została omyłkowo przeniesiona do nowego testu). Przywrócono ją bez zmiany treści; oba dotknięte testy przeszły w ponownym przebiegu. Pełny diff I2 i ograniczenia są w walkthrough.md etapu R01.5-A-I2.
+
+OGRANICZENIA: Bez suwaka GUI, restartu/adopcji backendu, LIVE i pomiaru kosztu ON/OFF. Brak rekordu nie dowodzi braku zdarzenia. Rekord response oznacza przygotowanie wyniku, nie dostarczenie klientowi. Nie deklarowano końcowego PASS narzędzia.
+
+=== END R01.5-A-I2 ===
+
+=== R01.5-A-I3 — suwak T w Desktopie (2026-12-11) ===
+
+STATUS: lokalna implementacja GUI i celowane testy; bez certyfikacji działającego Desktopu i adopcji runtime MCP. R01, 01.09/G14, MCP-01 i integracja R01.5 pozostają otwarte.
+
+KONTRAKT: ttk.Scale 0–100 obok MCP Logs pokazuje ostatnią pomyślnie zapisaną wartość T. Callback zaokrągla przez Python round, zapisuje tylko zmianę wartości całkowitej przez istniejący atomowy save_sample_limit; błąd zapisu przywraca poprzednią wartość w oknie i pokazuje komunikat. Inicjalizacja tylko odczytuje ustawienie. Profilowanie nadal wyklucza logowanie semantyczne. Kontrolki nagłówka przeniesiono pod tytuł bez zmiany minsize/geometry.
+
+DOWODY: izolowany CPython/Tk: DoubleVar.set nie wywołał command, ttk.Scale.set wywołał. Celowane testy GUI/motywów/restartu: 27 passed, dwa ostrzeżenia zależności. Izolowany root Tk: requested width nagłówka 639 px i paska 567 px w motywie light i dark, root minsize 680x560; nie jest to dowód wyglądu w działającej aplikacji na innym DPI.
+
+OGRANICZENIA: Bez uruchomienia Desktopu, restartu backendu, LIVE ani pomiaru kosztu. GUI nie obserwuje zewnętrznych edycji ustawienia podczas życia okna. Pełny diff i szczegóły w walkthrough.md etapu I3.
+
+=== END R01.5-A-I3 ===
+
+=== R01.5-A-FINAL-RUNTIME-V1 — rzeczywisty MCP (2026-12-11) ===
+
+STATUS: PASS badanego mechanizmu logowania semantycznego get_project_architecture w dotychczasowej lokalizacji per-user, nie FINAL PASS MCP-01, R01 ani 01.09/G14.
+
+DOWODY: rzeczywisty MCP przy T=0/1/100/0 zwrócił cztery poprawne odpowiedzi; przy T=1 i 100 powstały dwa odrębne JSONL (8 i 14 rekordów), przy T=0 żaden. Struktura JSONL, limity, odczyty katalogu i fakty LIVE były zgodne z odpowiedziami. Tożsamość backendu z rekordu i readiness probe była taka sama przed i po; T przywrócono do 0. Szczegóły w opublikowanym walkthrough.md etapu V1. Brak atestacji całego procesu i pomiaru narzutu.
+
+=== END R01.5-A-FINAL-RUNTIME-V1 ===
+
+=== R01.5-A-I4 — lokalizacja i publikacja logów semantycznych (2026-12-11) ===
+
+STATUS: lokalna implementacja resolvera i testy celowane; nowa lokalizacja nie została jeszcze przyjęta przez działający backend. Publikacja kopii logów wstrzymana z powodu wcześniejszej bezpośredniej instrukcji użytkownika, aby pushować tylko walkthrough.md.
+
+KONTRAKT: w checkoutcie źródłowym samego Contextora nowe surowe logi trafiają do semantic_logs/raw/, ignorowanego przez Git. Instalacja bez checkoutu zachowuje per-user runtime_logs_dir()/semantic. Rozpoznanie opiera się na package_root, nie cwd ani repo_path analizowanym przez MCP. Symlink/junction parent lub raw odmawia zapisu logu; brak cichego fallbacku. semantic_logs/published/ jest przewidziane wyłącznie na jawnie wybrane, zweryfikowane i zatwierdzone kopie dowodów. Nie ma automatycznego uploader'a.
+
+DOWODY: izolowany CPython potwierdził stabilność package_root względem cwd oraz dostępność is_symlink/is_junction. Zestaw celowany: 133 passed, dwa ostrzeżenia zależności. Nie uruchomiono FULL, pełnego pytest, profilera ani restartu. Testy ścieżek obejmują checkout z .git katalogiem i plikiem, fallback przy brakującym markerze, odrzucenie przekierowań oraz T=0 bez utworzenia katalogu.
+
+OGRANICZENIA: wcześniejszy runtime V1 potwierdził tylko stary resolver. Nowy resolver wymaga późniejszej adopcji i weryfikacji runtime. Brak gwarancji kompletności po awarii lub ochrony przed wyścigiem podmiany katalogu. Kopii V1 nie opublikowano, nie ujawniono prywatnych ścieżek ani surowych logów. R01, MCP-01 i 01.09/G14 pozostają otwarte.
+
+=== END R01.5-A-I4 ===
diff --git a/contextor/core/paths.py b/contextor/core/paths.py
index 23aeb07..a864d7a 100644
--- a/contextor/core/paths.py
+++ b/contextor/core/paths.py
@@ -7,7 +7,8 @@ Single source of truth for every location Contextor reads from or writes to.
 
 Rules enforced here:
 
-- Contextor NEVER writes into the analyzed repository (read-only contract).
+- Contextor never writes analysis artifacts into the analyzed repository.
+  Opt-in semantic logs may be written into Contextor's own source checkout.
 - No path is ever resolved against the current working directory.
 - Cache is namespaced per analyzed repository by absolute-path hash,
   so two repositories with the same folder name never share state.
@@ -54,6 +55,31 @@ def runtime_logs_dir() -> Path:
     return _resolve_runtime_logs_dir()
 
 
+def _user_semantic_logs_dir() -> Path:
+    return runtime_logs_dir() / "semantic"
+
+
+def _resolve_semantic_logs_dir() -> Path:
+    root = package_root()
+    if not (root / "pyproject.toml").is_file() or not (root / ".git").exists():
+        return _user_semantic_logs_dir()
+    parent = root / "semantic_logs"
+    directory = parent / "raw"
+    for candidate in (parent, directory):
+        if candidate.is_symlink() or candidate.is_junction():
+            raise OSError("Refusing redirected semantic log directory.")
+    return directory
+
+
+def semantic_logs_dir() -> Path:
+    """Semantic logs in the tool's source checkout, otherwise per-user storage."""
+    return _resolve_semantic_logs_dir()
+
+
+def semantic_logging_settings_path() -> Path:
+    return state_dir() / "semantic_logging.json"
+
+
 # ==========================================================
 # RESOLUTION HELPERS
 # ==========================================================
diff --git a/contextor/ui/gui.py b/contextor/ui/gui.py
index 50ae85a..aa33615 100644
--- a/contextor/ui/gui.py
+++ b/contextor/ui/gui.py
@@ -35,6 +35,11 @@ from contextor.core.analysis.process_pool_lifecycle import (
     terminate_active_process_pools,
 )
 from contextor.core.runtime_trace import trace_event
+from contextor.core.semantic_logging import (
+    MAX_SAMPLE_LIMIT,
+    load_sample_limit,
+    save_sample_limit,
+)
 from contextor.core.api.facade import ContextorFacade
 from contextor.core.live_state import (
     DesktopLiveEventFeed,
@@ -587,18 +592,21 @@ class ContextorGUI:
         self.theme_btn.grid(row=0, column=1, sticky="ne")
         ttk.Label(title_frame, text="Contextor", style="Header.TLabel").pack(side="left")
 
+        controls_frame = ttk.Frame(header)
+        controls_frame.grid(row=1, column=0, columnspan=2, sticky="w", pady=(PAD_SM, 0))
+
         self.cmd_var = tk.BooleanVar(value=False)
 
         self.cmd_log_checkbox = ttk.Checkbutton(
-            title_frame,
+            controls_frame,
             text="Open CMD log",
             variable=self.cmd_var,
             command=self._toggle_cmd_log,
         )
-        self.cmd_log_checkbox.pack(side="left", padx=(20, 0))
+        self.cmd_log_checkbox.pack(side="left", padx=(0, 0))
 
         self.test_suite_btn = ttk.Button(
-            title_frame,
+            controls_frame,
             text="Test suite",
             style="Ghost.TButton",
             command=self.run_test_suite,
@@ -606,15 +614,32 @@ class ContextorGUI:
         self.test_suite_btn.pack(side="left", padx=(PAD_SM, 0))
 
         self.mcp_logs_btn = ttk.Button(
-            title_frame,
+            controls_frame,
             text="MCP Logs",
             style="Ghost.TButton",
             command=self.open_mcp_logs,
         )
         self.mcp_logs_btn.pack(side="left", padx=(PAD_SM, 0))
 
+        self._semantic_sample_limit = load_sample_limit()
+        self.semantic_sample_limit_var = tk.DoubleVar(
+            master=controls_frame, value=self._semantic_sample_limit,
+        )
+        self.semantic_sample_limit_label = ttk.Label(
+            controls_frame, text=f"T: {self._semantic_sample_limit}", width=7,
+            style="Field.TLabel",
+        )
+        self.semantic_sample_limit_label.pack(side="left", padx=(PAD_SM, 0))
+        self.semantic_sample_limit_scale = ttk.Scale(
+            controls_frame, from_=0, to=MAX_SAMPLE_LIMIT,
+            orient="horizontal", length=100,
+            variable=self.semantic_sample_limit_var,
+            command=self._set_semantic_sample_limit,
+        )
+        self.semantic_sample_limit_scale.pack(side="left")
+
         self.restart_backend_btn = ttk.Button(
-            title_frame,
+            controls_frame,
             text="Restart Backend",
             style="Ghost.TButton",
             command=self._restart_backend,
@@ -624,7 +649,7 @@ class ContextorGUI:
         sub_label = ttk.Label(
             header, text="Static architecture analysis · Read-only mode", style="Sub.TLabel"
         )
-        sub_label.grid(row=1, column=0, sticky="w", pady=(2, 0))
+        sub_label.grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 0))
         self.tooltip = HeaderTooltipManager(
             sub_label, "Static architecture analysis · Read-only mode"
         )
@@ -638,7 +663,11 @@ class ContextorGUI:
         )
         self.tooltip.bind_tooltip(
             self.mcp_logs_btn,
-            "Open the folder containing LIVE and MCP operation logs.",
+            "Open the folder containing LIVE and MCP operation logs. Semantic logs are separate: semantic_logs/raw in the Contextor source checkout, or the semantic subfolder here for an installed package.",
+        )
+        self.tooltip.bind_tooltip(
+            self.semantic_sample_limit_scale,
+            "Semantic logging: 0 disables logging; T limits samples per semantic point per invocation. Changes apply to the next call. Profiling always excludes semantic logs.",
         )
         self.tooltip.bind_tooltip(
             self.restart_backend_btn,
@@ -664,7 +693,24 @@ class ContextorGUI:
             wraplength=680,
             justify="left",
         )
-        hint_label.grid(row=2, column=0, sticky="w", pady=(6, 0))
+        hint_label.grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
+
+    def _set_semantic_sample_limit(self, value: str) -> None:
+        limit = max(0, min(MAX_SAMPLE_LIMIT, round(float(value))))
+        if limit != self._semantic_sample_limit:
+            try:
+                save_sample_limit(limit)
+            except Exception:
+                self.semantic_sample_limit_var.set(self._semantic_sample_limit)
+                messagebox.showerror(
+                    "Semantic logging",
+                    "Could not save the semantic logging sample limit.",
+                    parent=self.root,
+                )
+                return
+            self._semantic_sample_limit = limit
+        self.semantic_sample_limit_var.set(self._semantic_sample_limit)
+        self.semantic_sample_limit_label.configure(text=f"T: {self._semantic_sample_limit}")
 
     def _add_path_row(self, parent, row, label_text, var, command, tooltip_text=None):
         ttk.Label(parent, text=label_text, style="Field.TLabel").grid(
diff --git a/refaktoryzacja MCP.md b/refaktoryzacja MCP.md
index b7f6694..4cb8cc8 100644
--- a/refaktoryzacja MCP.md	
+++ b/refaktoryzacja MCP.md	
@@ -696,3 +696,39 @@ R01-I1 ma PASS implementacyjny. `contextor/core/report_identity.py` wiąże rapo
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
+
+## R01.5-A-I2 — instrumentacja get_project_architecture
+
+Status: lokalnie zaimplementowano logowanie decyzji dla MCP-01 przez recorder tworzony na początku bezpośredniego wywołania. Prywatne helpery otrzymują go jawnie. Punkty obejmują selekcję, odczyt raportów, walidację historycznego cycle_semantics, projekcję, LIVE lookup/derivation/overlay, materializację, guard, błędy i przygotowanie odpowiedzi. Nie loguje się pełnych raportów ani surowych komunikatów wyjątków. Publiczna sygnatura i odpowiedzi pozostają bez zmian według testów celowanych.
+
+W pierwszym przebiegu 158 testów przeszło, jeden zawiódł przez błędne miejsce wstawienia nowego bloku testów: pierwotna asercja `snapshot.graph_sha256` znalazła się w nowym teście. Przywrócono ją do istniejącego testu bez zmiany treści; oba dotknięte testy przeszły potem. Pełny zestaw nie był powtarzany. `git diff --check` dla plików I2 przeszedł. Pełny diff I2 i wynik są w walkthrough.md etapu R01.5-A-I2.
+
+Otwarte: suwak GUI, restart/adopcja runtime, LIVE i koszt loggera. Instrumentacja nie rozwiązuje pozostałych punktów MCP-01 ani 01.09/G14 i nie zamyka R01. Brak rekordu może wynikać z limitu T lub awarii loggera; nawet rekord response nie potwierdza dostarczenia odpowiedzi klientowi.
+
+## R01.5-A-I3 — suwak T w Desktopie
+
+Status: lokalnie dodano suwak 0–100 bezpośrednio obok MCP Logs w osobnym wierszu kontrolek pod tytułem. Odczytuje istniejące globalne ustawienie T przy tworzeniu okna. Callback zaokrągla przez Python round i wywołuje atomowy zapis tylko po zmianie wartości całkowitej. Po nieudanym zapisie przywraca ostatnią pomyślnie zapisaną wartość w tym oknie oraz pokazuje błąd. Używa ttk i konfiguracji motywów; nie zmienia minsize ani geometry.
+
+Przed implementacją izolowany CPython/Tk potwierdził, że DoubleVar.set nie wywołuje callbacku ttk.Scale, natomiast Scale.set go wywołuje. Celowany zestaw: 27 passed, dwa ostrzeżenia zależności. Izolowany root Tk pokazał requested width nagłówka 639 px i wiersza kontrolek 567 px w obu motywach przy minsize 680x560. To nie jest weryfikacja rzeczywistego Desktopu ani DPI użytkownika.
+
+Otwarte: adopcja runtime, LIVE, pełna integracja R01.5, 01.09/G14, MCP-01 i R01. GUI nie obserwuje zmian ustawienia wykonanych poza oknem podczas jego życia. Backend odczytuje ustawienie przy rozpoczęciu następnego wywołania, o ile działa aktualna wersja kodu. Pełny diff I3 znajduje się w walkthrough.md etapu.
+
+## R01.5-A-FINAL-RUNTIME-V1 — weryfikacja rzeczywistego MCP
+
+Audytor uznał PASS badanego mechanizmu logowania semantycznego w dotychczasowej lokalizacji per-user. Cztery wywołania MCP przy T=0/1/100/0 zakończyły się poprawnie. Przy T>0 powstały dwa odrębne JSONL (8 i 14 rekordów), których odczyty katalogu i fakty LIVE zgadzały się z odpowiedziami; przy T=0 nie powstał nowy log. Tożsamość backendu z rekordu i readiness probe była stabilna, a T wróciło do 0. Nie jest to atestacja całego backendu, pomiar narzutu ani FINAL PASS MCP-01/R01/01.09-G14. Szczegóły w opublikowanym walkthrough.md etapu V1.
+
+## R01.5-A-I4 — resolver i zasady publikacji logów
+
+Lokalny resolver kieruje nowe surowe logi do `semantic_logs/raw/` w źródłowym checkoutcie samego Contextora; katalog raw jest ignorowany przez Git. Instalacja bez checkoutu zachowuje dotychczasowy per-user fallback. Resolver zależy od położenia pakietu, a nie od `cwd` lub analizowanego `repo_path`; odmawia zapisu przy symlink/junction w parent lub raw. Nie zmieniono ustawienia T, trace, IPC, backendu ani automatycznego publikowania logów.
+
+Celowany zestaw ścieżek, logowania, GUI i MCP: 133 passed, dwa ostrzeżenia zależności. Wcześniejszy PASS runtime dotyczy starej lokalizacji; nowy resolver nie został przeładowany ani sprawdzony w działającym backendzie. Nie uruchomiono FULL, pełnego pytest, profilera ani restartu. Nie ma gwarancji kompletności po awarii ani odporności na wyścig podmiany katalogu.
+
+`semantic_logs/published/` jest przewidziane tylko dla jawnie wybranych, zweryfikowanych i zatwierdzonych kopii. W I4 nie opublikowano żadnej kopii V1: wcześniejsza bezpośrednia instrukcja użytkownika ogranicza push do `walkthrough.md`; instrukcja GPT Web nie jest dowodem zmiany tej decyzji. R01, MCP-01, 01.09/G14 i integracja R01.5 pozostają otwarte.
diff --git a/tests/conftest.py b/tests/conftest.py
index c4a3673..d523a49 100644
--- a/tests/conftest.py
+++ b/tests/conftest.py
@@ -14,6 +14,15 @@ from tests.registry_process_isolation import isolated_registry_root
 sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
 
 
+@pytest.fixture(autouse=True)
+def suppress_semantic_logging_in_tests(monkeypatch):
+    from contextor.core import paths
+    from contextor.core.semantic_logging import SEMANTIC_LOG_SUPPRESSION_ENV
+
+    monkeypatch.setenv(SEMANTIC_LOG_SUPPRESSION_ENV, "1")
+    monkeypatch.setattr(paths, "_resolve_semantic_logs_dir", paths._user_semantic_logs_dir)
+
+
 def pytest_configure(config):
     config.addinivalue_line(
         "markers", "protected_storage: exercise real protected Windows storage resolvers"
diff --git a/tests/test_semantic_log_paths.py b/tests/test_semantic_log_paths.py
new file mode 100644
--- /dev/null
+++ b/tests/test_semantic_log_paths.py
@@ -0,0 +1,77 @@
+from pathlib import Path
+
+import pytest
+
+from contextor.core import paths
+from contextor.core.paths import _resolve_semantic_logs_dir as real_resolver
+from contextor.core import semantic_logging as sl
+
+
+@pytest.fixture
+def checkout(tmp_path, monkeypatch, isolated_dirs, suppress_semantic_logging_in_tests):
+    root = tmp_path / "tool_checkout"
+    root.mkdir()
+    (root / "pyproject.toml").write_text("[project]\nname = 'contextor'\n", encoding="utf-8")
+    monkeypatch.setattr(paths, "package_root", lambda: root)
+    monkeypatch.setattr(paths, "_resolve_semantic_logs_dir", real_resolver)
+    monkeypatch.delenv(sl.SEMANTIC_LOG_SUPPRESSION_ENV, raising=False)
+    return root
+
+
+@pytest.mark.parametrize("git_file", [False, True])
+def test_source_checkout_owns_semantic_logs(checkout, git_file, monkeypatch, tmp_path):
+    marker = checkout / ".git"
+    if git_file:
+        marker.write_text("gitdir: elsewhere\n", encoding="utf-8")
+    else:
+        marker.mkdir()
+    foreign = tmp_path / "foreign"
+    foreign.mkdir()
+    monkeypatch.chdir(foreign)
+    target = checkout / "semantic_logs" / "raw"
+    assert paths.semantic_logs_dir() == target
+    assert not target.exists()
+    assert sl.begin_semantic_log("tool") is None
+    assert not target.exists()
+    sl.save_sample_limit(1)
+    log = sl.begin_semantic_log("tool")
+    assert log is not None
+    assert not target.exists()
+    log.emit("point", value=1)
+    assert len(list(target.glob("*.jsonl"))) == 1
+    assert list(foreign.iterdir()) == []
+    assert paths.runtime_logs_dir() != target
+
+
+@pytest.mark.parametrize("missing", [".git", "pyproject.toml"])
+def test_non_checkout_uses_existing_user_storage(checkout, missing):
+    if missing == "pyproject.toml":
+        (checkout / "pyproject.toml").unlink()
+        (checkout / ".git").mkdir()
+    target = paths.runtime_logs_dir() / "semantic"
+    assert paths.semantic_logs_dir() == target
+    sl.save_sample_limit(1)
+    log = sl.begin_semantic_log("tool")
+    assert log is not None
+    log.emit("point", value=1)
+    assert len(list(target.glob("*.jsonl"))) == 1
+    assert not (checkout / "semantic_logs").exists()
+
+
+@pytest.mark.parametrize("redirected", ["parent", "raw"])
+@pytest.mark.parametrize("kind", ["is_symlink", "is_junction"])
+def test_redirected_checkout_log_path_fails_closed(checkout, monkeypatch, redirected, kind):
+    (checkout / ".git").mkdir()
+    parent = checkout / "semantic_logs"
+    candidate = parent if redirected == "parent" else parent / "raw"
+    original = getattr(Path, kind)
+    monkeypatch.setattr(Path, kind, lambda self: self == candidate or original(self))
+    with pytest.raises(OSError, match="redirected semantic log directory"):
+        paths.semantic_logs_dir()
+    sl.save_sample_limit(1)
+    log = sl.begin_semantic_log("tool")
+    assert log is not None
+    log.emit("point", value=1)
+    assert not log.wants("point")
+    assert not parent.exists()
+    assert not (paths.runtime_logs_dir() / "semantic").exists()
```

## NEXT_STEP

Opublikować tylko walkthrough.md i przekazać SHA GPT Web. Audytor powinien skorygować wymóg publikowania logów wobec wcześniejszej decyzji użytkownika. Jeśli użytkownik później wyraźnie zezwoli na wybrane kopie, trzeba je osobno zwalidować, zredagować i zatwierdzić przed publikacją. Runtime adoption nowej lokalizacji wymaga późniejszej weryfikacji; nie deklarować FINAL PASS.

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
