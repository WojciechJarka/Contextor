# R01.5-A-I3 — suwak T w Desktopie

STATUS: LOCAL_IMPLEMENTATION_VERIFIED; runtime adoption UNKNOWN. Nie jest to FINAL PASS R01.5, MCP-01, 01.09/G14 ani R01.

## Findings / preimplementation evidence

- DIRECT_EVIDENCE: aktualne anchory _setup_header, apply_theme, load_sample_limit i save_sample_limit były zgodne z instrukcją I3. Wcześniejszy stan I1-R1/I2 pozostał lokalnie niezacommitowany.
- CONTRACT_PROVED: izolowany Tk w projekcie: DoubleVar.set(11) dał wartość 11 i zero wywołań command; ttk.Scale.set(22) dał wartość 22 i jedno wywołanie command. Przywrócenie zmiennej w callbacku nie powoduje ponownego zapisu.
- CODE_PATH_PROVED: save_sample_limit używa pliku tymczasowego i os.replace; callback zapisuje tylko przy zmianie liczby całkowitej, a przy wyjątku przywraca ostatnią pomyślnie zapisaną wartość okna i pokazuje błąd.
- DIRECT_EVIDENCE: izolowany root Tk, bez uruchamiania Desktopu i z izolowanym katalogiem stanu: requested width nagłówka 639 px i wiersza kontrolek 567 px w light i dark; root.minsize=(680,560). Nie dowodzi to wyglądu na innym DPI ani w działającej aplikacji.
- INFERENCE: bieżący layout powinien mieścić się przy testowanej konfiguracji Tk; faktyczne DPI i runtime Desktop pozostają UNKNOWN.

## Actions

Dodano suwak T obok MCP Logs, przeniesiono istniejące kontrolki pod tytuł, skonfigurowano ttk.Scale w motywie, dodano testy zapisu, rollbacku i rzeczywistego Tk oraz dopisano wpisy do dwóch rejestrów. Backend i profiler nie były zmieniane w I3. Nie uruchomiono Desktopu ani restartu.

## Tests / result

- .venv\\Scripts\\python.exe -m pytest tests/test_gui_semantic_logging.py tests/test_theme.py tests/test_gui_backend_restart.py -q --tb=short: 27 passed, 2 ostrzeżenia zależności, 5.14 s; realne testy Tk nie były pominięte.
- git diff --check dla zmienionych tracked source/docs: exit 0; Git podał jedynie ostrzeżenia LF/CRLF. Nowy test nie ma whitespace errors.
- Brak pełnego pytest, FULL, LIVE, profilera, restartu i certyfikacji runtime.

## FILES_CHANGED

- contextor/ui/gui.py
- contextor/ui/theme.py
- tests/test_gui_semantic_logging.py (new)
- audyt MCP.txt
- refaktoryzacja MCP.md

Pliki I1-R1/I2 mają wcześniejsze lokalne zmiany i nie były edytowane w I3. Plik audyt.txt jest wcześniejszą zmianą użytkownika, nieedytowaną tutaj. Pełny diff tracked plików poniżej jest względem HEAD, więc sekcje rejestrów zawierają także wcześniejsze lokalne wpisy I1-R1/I2; zmiany I3 są oznaczone własnymi nagłówkami. Nowy test przedstawiono jako pełny diff od /dev/null. walkthrough.md jest raportem i nie jest liczony jako production/test/docs changed file.

## ACTUAL_DIFF / FULL_DIFF

```diff
warning: in the working copy of 'contextor/ui/gui.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'contextor/ui/theme.py', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'refaktoryzacja MCP.md', LF will be replaced by CRLF the next time Git touches it
diff --git a/audyt MCP.txt b/audyt MCP.txt
index 57c833d..713409c 100644
--- a/audyt MCP.txt	
+++ b/audyt MCP.txt	
@@ -3308,3 +3308,39 @@ AUDITOR DECISION:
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
diff --git a/contextor/ui/gui.py b/contextor/ui/gui.py
index 50ae85a..f2aed20 100644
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
@@ -640,6 +665,10 @@ class ContextorGUI:
             self.mcp_logs_btn,
             "Open the folder containing LIVE and MCP operation logs.",
         )
+        self.tooltip.bind_tooltip(
+            self.semantic_sample_limit_scale,
+            "Semantic logging: 0 disables logging; T limits samples per semantic point per invocation. Changes apply to the next call. Profiling always excludes semantic logs.",
+        )
         self.tooltip.bind_tooltip(
             self.restart_backend_btn,
             "Stop the current persistent MCP backend and start a fresh instance using the current code on disk.",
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
diff --git a/contextor/ui/theme.py b/contextor/ui/theme.py
index fa6b2cb..4524d1e 100644
--- a/contextor/ui/theme.py
+++ b/contextor/ui/theme.py
@@ -416,6 +416,15 @@ def apply_theme(root: tk.Misc, mode: str | None = None) -> ttk.Style:
         foreground=[("active", colors.danger_hover)],
     )
 
+    style.configure(
+        "Horizontal.TScale",
+        background=colors.surface,
+        troughcolor=colors.bg,
+        bordercolor=colors.border,
+        lightcolor=colors.surface,
+        darkcolor=colors.surface,
+    )
+
     style.configure("TSeparator", background=colors.border)
 
     style.configure(
diff --git a/refaktoryzacja MCP.md b/refaktoryzacja MCP.md
index b7f6694..94865ab 100644
--- a/refaktoryzacja MCP.md	
+++ b/refaktoryzacja MCP.md	
@@ -696,3 +696,27 @@ R01-I1 ma PASS implementacyjny. `contextor/core/report_identity.py` wiąże rapo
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
diff --git a/tests/test_gui_semantic_logging.py b/tests/test_gui_semantic_logging.py
new file mode 100644
--- /dev/null
+++ b/tests/test_gui_semantic_logging.py
@@ -0,0 +1,135 @@
+from types import SimpleNamespace
+from unittest.mock import Mock
+
+import pytest
+
+from contextor.core import semantic_logging as sl
+from contextor.core.paths import semantic_logging_settings_path
+from contextor.ui import gui, theme
+
+
+def _controller(limit):
+    return SimpleNamespace(
+        root=object(),
+        _semantic_sample_limit=limit,
+        semantic_sample_limit_var=Mock(),
+        semantic_sample_limit_label=Mock(),
+    )
+
+
+@pytest.mark.parametrize("value,expected", [("0", 0), ("0.4", 0), ("0.6", 1), ("31.7", 32), ("100", 100)])
+def test_slider_persists_only_changed_integer(isolated_dirs, monkeypatch, value, expected):
+    sl.save_sample_limit(0)
+    controller = _controller(0)
+    save = Mock(wraps=sl.save_sample_limit)
+    monkeypatch.setattr(gui, "save_sample_limit", save)
+    gui.ContextorGUI._set_semantic_sample_limit(controller, value)
+    assert controller._semantic_sample_limit == expected
+    assert sl.load_sample_limit() == expected
+    controller.semantic_sample_limit_var.set.assert_called_once_with(expected)
+    controller.semantic_sample_limit_label.configure.assert_called_once_with(text=f"T: {expected}")
+    if expected:
+        save.assert_called_once_with(expected)
+    else:
+        save.assert_not_called()
+    save.reset_mock()
+    gui.ContextorGUI._set_semantic_sample_limit(controller, str(expected))
+    save.assert_not_called()
+
+
+def test_slider_save_failure_restores_committed_value(isolated_dirs, monkeypatch):
+    sl.save_sample_limit(11)
+    controller = _controller(11)
+    show = Mock()
+    monkeypatch.setattr(gui.messagebox, "showerror", show)
+    monkeypatch.setattr(sl.os, "replace", Mock(side_effect=OSError("injected replace failure")))
+    gui.ContextorGUI._set_semantic_sample_limit(controller, "22")
+    assert sl.load_sample_limit() == 11
+    assert controller._semantic_sample_limit == 11
+    controller.semantic_sample_limit_var.set.assert_called_once_with(11)
+    controller.semantic_sample_limit_label.configure.assert_not_called()
+    show.assert_called_once_with(
+        "Semantic logging", "Could not save the semantic logging sample limit.", parent=controller.root,
+    )
+
+
+@pytest.fixture
+def tk_root():
+    tk = pytest.importorskip("tkinter")
+    try:
+        root = tk.Tk()
+    except tk.TclError:
+        pytest.skip("no display available")
+    root.withdraw()
+    previous_theme = theme.active_mode()
+    try:
+        theme.apply_theme(root, "light")
+        yield root
+    finally:
+        try:
+            theme.apply_theme(root, previous_theme)
+        finally:
+            root.destroy()
+
+
+def _header(root):
+    controller = gui.ContextorGUI.__new__(gui.ContextorGUI)
+    controller.root = root
+    controller.theme_mode = "light"
+    controller.container = gui.ttk.Frame(root)
+    controller.container.pack()
+    controller._setup_header()
+    root.update_idletasks()
+    return controller
+
+
+def test_real_header_slider_and_persistence(isolated_dirs, monkeypatch, tk_root):
+    save = Mock(wraps=sl.save_sample_limit)
+    monkeypatch.setattr(gui, "save_sample_limit", save)
+    controller = _header(tk_root)
+    assert controller._semantic_sample_limit == 0
+    assert controller.semantic_sample_limit_var.get() == 0
+    assert controller.semantic_sample_limit_label.cget("text") == "T: 0"
+    assert not semantic_logging_settings_path().exists()
+    save.assert_not_called()
+    scale = controller.semantic_sample_limit_scale
+    assert float(scale.cget("from")) == 0
+    assert float(scale.cget("to")) == sl.MAX_SAMPLE_LIMIT
+    siblings = scale.master.pack_slaves()
+    index = siblings.index(controller.mcp_logs_btn)
+    assert siblings[index + 1:index + 3] == [controller.semantic_sample_limit_label, scale]
+    scale.set(12.6)
+    tk_root.update_idletasks()
+    assert controller.semantic_sample_limit_var.get() == 13
+    assert sl.load_sample_limit() == 13
+    assert controller.semantic_sample_limit_label.cget("text") == "T: 13"
+    save.assert_called_once_with(13)
+    controller.container.destroy()
+    save.reset_mock()
+    reloaded = _header(tk_root)
+    assert reloaded.semantic_sample_limit_var.get() == 13
+    assert reloaded.semantic_sample_limit_label.cget("text") == "T: 13"
+    save.assert_not_called()
+    theme.set_theme(tk_root, "dark")
+    assert gui.ttk.Style(tk_root).lookup("Horizontal.TScale", "troughcolor") == theme.DARK.bg
+    reloaded.semantic_sample_limit_scale.set(0)
+    tk_root.update_idletasks()
+    assert sl.load_sample_limit() == 0
+    assert reloaded.semantic_sample_limit_label.cget("text") == "T: 0"
+    save.assert_called_once_with(0)
+
+
+def test_real_slider_failed_save_does_not_reenter(isolated_dirs, monkeypatch, tk_root):
+    sl.save_sample_limit(11)
+    controller = _header(tk_root)
+    save = Mock(side_effect=OSError("injected failure"))
+    show = Mock()
+    monkeypatch.setattr(gui, "save_sample_limit", save)
+    monkeypatch.setattr(gui.messagebox, "showerror", show)
+    controller.semantic_sample_limit_scale.set(22)
+    tk_root.update_idletasks()
+    save.assert_called_once_with(22)
+    show.assert_called_once()
+    assert controller.semantic_sample_limit_var.get() == 11
+    assert controller.semantic_sample_limit_label.cget("text") == "T: 11"
+    assert sl.load_sample_limit() == 11
```

## Next step

Po publikacji wyłącznie walkthrough.md przekazać SHA do GPT Web i pobrać odpowiedź dla I3. Adopcja runtime, LIVE i refaktor MCP-01 pozostają otwarte. Bez decyzji użytkownika nie uruchamiać restartu.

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
