# R01.5-A-I5-ORACLE-OVERHEAD-RUNTIME

## STATUS

RUNTIME_NEW_RESOLVER_MECHANISM_VERIFIED; A_SEMANTIC_ORACLE_PARTIAL; NEGATIVE_SHAPE_ASSERTION_BLOCKED_SEMANTIC_INTEGRITY; B_OBSERVATIONAL_AB_COMPLETE. Nie jest to FINAL PASS R01.5, MCP-01, R01 ani 01.09/G14.

## FINDINGS

### A — ręczny oracle source → FULL → MCP

- CONTRACT_PROVED: compute_graph_metrics w contextor/core/graph/metrics.py:9-25 liczy nodes jako sumę unikalnych source/target node names, a hard_edges jako sumę krawędzi wyjściowych. Dla źródeł testowych dwumodułowy łańcuch ma 2 nodes/1 krawędź, trzymodułowy 3/2; nazwy publicznych funkcji są unikalne, więc niezależne oczekiwanie collisions=0 wynika z literalnego source. Test nie importuje helpera do wyliczenia oczekiwań.
- DIRECT_EVIDENCE: oba rzeczywiste ContextorFacade.analyze_project i publiczne mcp_server.get_project_architecture.fn przeszły dodatnie asercje: left nodes=2, edges_hard=1, total_collisions=0; right nodes=3, edges_hard=2, total_collisions=0; LIVE unavailable zgodnie z kontrolowanym monkeypatch. Nie wykonano analizowanych modułów.
- BLOCKED_SEMANTIC_INTEGRITY: dostarczony negatywny test oczekuje missing["reports"]["summary"] is None. Rzeczywista odpowiedź w tracebacku to {"available": false, "state": "unavailable", "reason": "Completed project report not found: summary.json"}. Oczekiwanie pozostawiłem bez zmian; nie zmieniałem produkcji. Brak summary był raportowany jako niedostępny, a ścieżki raportów dla identycznego basename są różne. Asercja po tej rozbieżności (w tym końcowy ponowny odczyt prawego repo) nie została osiągnięta w teście. Niezależny negatywny oracle pozostaje niekompletny do rozstrzygnięcia przez audytora.
- DIRECT_EVIDENCE: test_report_paths.py:41-53 niezależnie weryfikuje dwa katalogi current/snapshot dla repozytoriów o tym samym basename; test_mcp_report_paths.py:25-43 weryfikuje lookup obu summary markerów. Są to kontrakty izolacji ścieżek, nie semantyczny oracle całej publicznej odpowiedzi.

### B — obserwacyjny pomiar A/B poza profilerem

- DIRECT_EVIDENCE: osobny test przeszedł dla 12 sparowanych bloków, rotowanej kolejności, jednej rozgrzewki na wariant i identycznej odpowiedzi kontrolowanego ręcznego bundle. Perf_counter obejmuje całą funkcję MCP in-process; zmianę T, inspekcję i odczyt/usunięcie pliku wykonano poza mierzonym odcinkiem.
- Wyniki całego wywołania: T=0 mediana 3.393 ms (min 2.624, max 4.168); T=1 mediana 7.363 ms (min 6.573, max 10.577), sparowany przyrost mediany 4.040 ms = 119.1% mediany T=0; T=100 mediana 10.133 ms (min 8.703, max 13.176), sparowany przyrost 7.256 ms = 213.9% mediany T=0. Żaden próg nie został przyjęty; nie raportuję p99.
- Per próbka: T=0 zapisało 0 rekordów/0 B; T=1 8 rekordów/2304 B; T=100 14/3865 B. To przyrost kosztu całej funkcji na małym bundle, a nie izolowany czas loggera, i nie należy go ekstrapolować do repo produkcyjnego.

Trójki każdego wariantu to [elapsed_ns, records, bytes]:

```json
{
  "0": [
    [
      3441289,
      0,
      0
    ],
    [
      2648312,
      0,
      0
    ],
    [
      4168267,
      0,
      0
    ],
    [
      3950223,
      0,
      0
    ],
    [
      2624356,
      0,
      0
    ],
    [
      3851467,
      0,
      0
    ],
    [
      2810623,
      0,
      0
    ],
    [
      2636089,
      0,
      0
    ],
    [
      3453023,
      0,
      0
    ],
    [
      3970267,
      0,
      0
    ],
    [
      3344490,
      0,
      0
    ],
    [
      3322978,
      0,
      0
    ]
  ],
  "1": [
    [
      10576624,
      8,
      2304
    ],
    [
      6669912,
      8,
      2304
    ],
    [
      6573112,
      8,
      2304
    ],
    [
      7443823,
      8,
      2304
    ],
    [
      9789023,
      8,
      2304
    ],
    [
      7282001,
      8,
      2304
    ],
    [
      7713690,
      8,
      2304
    ],
    [
      6694845,
      8,
      2304
    ],
    [
      6874268,
      8,
      2304
    ],
    [
      6691424,
      8,
      2304
    ],
    [
      8582934,
      8,
      2304
    ],
    [
      9236090,
      8,
      2304
    ]
  ],
  "100": [
    [
      9497157,
      14,
      3865
    ],
    [
      9957202,
      14,
      3865
    ],
    [
      9157868,
      14,
      3865
    ],
    [
      9582712,
      14,
      3865
    ],
    [
      10208001,
      14,
      3865
    ],
    [
      11865335,
      14,
      3865
    ],
    [
      8702712,
      14,
      3865
    ],
    [
      10218757,
      14,
      3865
    ],
    [
      10656313,
      14,
      3865
    ],
    [
      10057424,
      14,
      3865
    ],
    [
      10906624,
      14,
      3865
    ],
    [
      13176046,
      14,
      3865
    ]
  ]
}
```

### C — runtime nowej lokalizacji

- USER_STATEMENT: użytkownik potwierdził restart Desktopu i backendu oraz T=0. Niezależnie, odczyt statusu backendu przed i po próbie zwrócił running/ready i tę samą tożsamość procesu.
- DIRECT_EVIDENCE: początkowe T=0; resolver wskazywał checkout Contextora semantic_logs/raw; stary katalog per-user zawierał te same dwa wcześniejsze nazwy plików przez cały test. Fazy A/C przy T=0 nie dodały logów; środkowa faza B przy T=100 dodała dokładnie jeden JSONL w raw i zero plików w per-user. Nie było .partial. Końcowo T=0.
- DIRECT_EVIDENCE: odpowiedź każdej fazy miała status ok, bundle complete i fields=[]. Faza B miała siedem report_read w kolejności katalogu, sumę serialized_bytes=1,370,218 B, zgodną wartość każdego raportu; response.status=ok. Fakty overlay odpowiadały odpowiedzi: canonical_state=fresh, provenance=live, workspace_sync=unverified, cycle_semantic_status=stale, revision=138. Historyczny cycle_report_validation.report_live_binding_verified=false. To dowodzi mechanizmu działającego MCP dla tej ścieżki, nie pełnego bytecode procesu ani trafności wszystkich siedmiu raportów.
- UNKNOWN: status get_backend_status wypisywał po authenticated probe komunikat zamknięcia HTTP session (peer closed connection...), mimo zwróconego ready=true. Przyczyny tego komunikatu nie ustalałem.

## ACTIONS

Dodano niezależny test źródłowy, obserwacyjny test A/B, dopisano wyniki I5 do obu rejestrów i opublikowano jedną zweryfikowaną kopię nowego runtime logu. Nie zmieniano production, testów wcześniejszych asercji ani T poza izolowanym eksperymentem i czasową sekwencją runtime przywróconą do 0.

## TEST_RESULT

- .venv\Scripts\python.exe -m pytest tests/mcp/tools/test_project_architecture_source_oracle.py tests/mcp/tools/test_get_project_architecture_full_reports.py tests/test_semantic_log_paths.py -q --tb=short: 90 passed, 1 failed, 2 warnings. Jedyna porażka to assertion shape opisana w A; nie jest to failure obliczenia metryk.
- .venv\Scripts\python.exe -m pytest tests/mcp/tools/test_get_project_architecture_full_reports.py::test_semantic_logging_ab_observation -s -q: 1 passed, 2 warnings; pełne 12 trójek powyżej.
- git diff --check dla zmienionych tracked test/docs: exit 0; wyłącznie Git LF/CRLF notices. Nowy test source nie ma trailing whitespace.
- Brak pełnego pytest, produkcyjnego FULL, profilera i benchmarku poza małym testowym bundle.

## PUBLICATION

Opublikowano wyłącznie semantic_logs/published/get_project_architecture_20261211T210252672106Z_e8612cf748a44aefbec5dee779b914cd.jsonl, kopię środkowej fazy B, T=100, 14 rekordów. SHA256 raw: 505359df52b7bb779250bc7f5b664c087b4dddc28e0add8c7d9745000296f651; SHA256 kopii: e8bd3136b56cb046d3f5016c6d2a210a8776d7522e70d2dd2716749bf34f37e4. Walidacja ścisłego UTF-8/JSON, LF, braku duplicate keys/NaN/Infinity, schematu, invocation_id, sequence, timestamp offset i limitów przeszła. Jedyna redakcja: selection.facts.repository → <REDACTED_REPOSITORY>; pozostałe wartości tekstowe przeszły skan ścieżek i sekretów. Plik został utworzony exclusive-create; raw pozostał lokalny. Pełnej zawartości logu nie powielam, zgodnie z flow.txt, bo kopia jest osobnym plikiem Git.

## LIMITATIONS

Test A potwierdza tylko nodes, hard_edges, collisions i ograniczoną izolację raportu; jego negatywna wartość oczekiwana jest sprzeczna z rzeczywistym kształtem odpowiedzi. Wynik B obejmuje cały tool i kontrolowany bundle, nie sam logger. Wynik C potwierdza wybraną ścieżkę runtime; nie jest pełną certyfikacją. Nie zmieniono production ani odpowiedzi API. Statusy MCP-01, R01, 01.09/G14 i końcowy R01.5 pozostają otwarte.

## FILES_CHANGED

- tests/mcp/tools/test_project_architecture_source_oracle.py (new)
- tests/mcp/tools/test_get_project_architecture_full_reports.py (I5 A/B test additions only)
- audyt MCP.txt (I5 section only)
- refaktoryzacja MCP.md (I5 section only)
- semantic_logs/published/get_project_architecture_20261211T210252672106Z_e8612cf748a44aefbec5dee779b914cd.jsonl

Do diffs poniżej włączono wyłącznie zmiany I5 względem stanu przed tym etapem; wcześniejsze lokalne diffy I1–I4/D2 nie są kopiowane. Pełna treść nowego testu i nowe hunki testu/rejestrów są pokazane. Log jest jedynym wyjątkiem od inline diff: jego pełna zredagowana treść dostępna jest w wymienionym pliku publikacji, a SHA/bajty/redakcja są podane wyżej. audyt.txt i flow.txt nie były edytowane.

## ACTUAL_DIFF / FULL_DIFF

```diff
diff --git a/tests/mcp/tools/test_project_architecture_source_oracle.py b/tests/mcp/tools/test_project_architecture_source_oracle.py
new file mode 100644
--- /dev/null
+++ b/tests/mcp/tools/test_project_architecture_source_oracle.py
@@ -0,0 +1,74 @@
+import asyncio
+import importlib
+import json
+
+from contextor import mcp_server
+from contextor.core.api.facade import ContextorFacade
+from contextor.core.paths import current_report_dir, report_io_path
+
+
+architecture_tool = importlib.import_module(
+    "contextor.mcp.tools.get_project_architecture"
+)
+
+
+def _write_sources(root, sources):
+    root.mkdir(parents=True)
+    for name, source in sources.items():
+        (root / name).write_text(source, encoding="utf-8")
+
+
+def _read(root):
+    return json.loads(asyncio.run(mcp_server.get_project_architecture.fn(
+        repo_path=str(root), fields=["summary", "name_collisions"],
+        allow_large_output=True,
+    )))
+
+
+def _assert_oracle(result, *, nodes, hard_edges):
+    assert result["status"] in {"ok", "partial"}
+    assert result["selected_fields"] == ["summary", "name_collisions"]
+    assert result["report_catalog"]["summary"]["available"] is True
+    assert result["report_catalog"]["name_collisions"]["available"] is True
+    metrics = result["reports"]["summary"]["metrics"]
+    assert metrics["nodes"] == nodes
+    assert metrics["edges_hard"] == hard_edges
+    collisions = result["reports"]["name_collisions"]
+    assert collisions["total_collisions"] == 0
+    assert collisions["collisions"] == []
+    assert result["live_state"]["available"] is False
+
+
+def test_source_oracle_and_same_basename_report_isolation(isolated_dirs, monkeypatch):
+    left = isolated_dirs / "left" / "project"
+    right = isolated_dirs / "right" / "project"
+    _write_sources(left, {
+        "alpha.py": "def alpha_api():\n    return 1\n",
+        "beta.py": "from alpha import alpha_api\n\ndef beta_api():\n    return alpha_api()\n",
+    })
+    _write_sources(right, {
+        "gamma.py": "def gamma_api():\n    return 2\n",
+        "delta.py": "from gamma import gamma_api\n\ndef delta_api():\n    return gamma_api()\n",
+        "epsilon.py": "from delta import delta_api\n\ndef epsilon_api():\n    return delta_api()\n",
+    })
+    monkeypatch.setattr(architecture_tool.mcp_runtime, "get_or_init_engine", lambda _root: None)
+    for root in (left, right):
+        errors, _ = ContextorFacade.analyze_project(str(root))
+        assert not errors, repr(errors)
+
+    _assert_oracle(_read(left), nodes=2, hard_edges=1)
+    _assert_oracle(_read(right), nodes=3, hard_edges=2)
+
+    # Remove only the left historical summary; the right report must never
+    # substitute for it, even with identical repository basenames.
+    left_summary = report_io_path(current_report_dir(left) / "summary.json")
+    right_summary = report_io_path(current_report_dir(right) / "summary.json")
+    assert left_summary != right_summary
+    left_summary.unlink()
+    missing = _read(left)
+    assert missing["status"] == "partial"
+    assert missing["report_catalog"]["summary"]["available"] is False
+    assert missing["reports"]["summary"] is None
+    assert missing["reports"]["name_collisions"]["total_collisions"] == 0
+    assert right_summary.is_file()
+    _assert_oracle(_read(right), nodes=3, hard_edges=2)
diff --git a/tests/mcp/tools/test_get_project_architecture_full_reports.py b/tests/mcp/tools/test_get_project_architecture_full_reports.py
--- a/tests/mcp/tools/test_get_project_architecture_full_reports.py
+++ b/tests/mcp/tools/test_get_project_architecture_full_reports.py
@@ -1123,0 +1124,59 @@
+def test_semantic_logging_ab_observation(tmp_path, monkeypatch, semantic_capture):
+    from statistics import median
+    from time import perf_counter_ns
+
+    from contextor.core import semantic_logging as sl
+    from contextor.core.paths import semantic_logs_dir
+
+    _install_runtime(tmp_path, monkeypatch, _small_bundle())
+    variants = (0, 1, sl.MAX_SAMPLE_LIMIT)
+    observations = {limit: [] for limit in variants}
+    paired = {limit: [] for limit in variants if limit}
+    baseline = None
+
+    def run(limit):
+        nonlocal baseline
+        sl.save_sample_limit(limit)
+        folder = semantic_logs_dir()
+        before = set(folder.iterdir()) if folder.exists() else set()
+        start = perf_counter_ns()
+        raw = architecture_tool.get_project_architecture(str(tmp_path), fields=[])
+        elapsed = perf_counter_ns() - start
+        after = set(folder.iterdir()) if folder.exists() else set()
+        new = after - before
+        if baseline is None:
+            baseline = json.loads(raw)
+        else:
+            assert json.loads(raw) == baseline
+        if not limit:
+            assert not new
+            return elapsed, 0, 0
+        assert len(new) == 1
+        path = new.pop()
+        assert path.suffix == ".jsonl"
+        data = path.read_bytes()
+        assert data.endswith(b"\n")
+        records = [json.loads(line) for line in data.splitlines()]
+        assert records[-1]["point"] == "response"
+        path.unlink()
+        return elapsed, len(records), len(data)
+
+    try:
+        for limit in variants:
+            run(limit)
+        for block in range(12):
+            ordered = variants[block % len(variants):] + variants[:block % len(variants)]
+            sample = {}
+            for limit in ordered:
+                sample[limit] = run(limit)
+                observations[limit].append(sample[limit])
+            for limit in paired:
+                paired[limit].append(sample[limit][0] - sample[0][0])
+    finally:
+        sl.save_sample_limit(0)
+
+    print("SEMANTIC_AB_NS", json.dumps({
+        "samples": observations,
+        "median_ns": {limit: median(row[0] for row in rows) for limit, rows in observations.items()},
+        "paired_delta_median_ns": {limit: median(rows) for limit, rows in paired.items()},
+    }, sort_keys=True))
diff --git a/audyt MCP.txt b/audyt MCP.txt
--- a/audyt MCP.txt
+++ b/audyt MCP.txt
@@ -3379,0 +3380,15 @@
+=== R01.5-A-I5-ORACLE-OVERHEAD-RUNTIME (2026-12-11) ===
+
+STATUS: lokalny runtime nowej lokalizacji potwierdził badany mechanizm; niezależny oracle semantyczny PARTIAL/BLOCKED przez niezgodną negatywną asercję testu; pomiar A/B obserwacyjny, bez progu. Brak FINAL PASS R01.5/MCP-01/R01/01.09-G14.
+
+A — SOURCE→FULL→MCP: ręczny oracle z kodu dwóch łańcuchów importów został spełniony dla dodatnich przypadków: left nodes=2/edges_hard=1/collisions=0; right nodes=3/edges_hard=2/collisions=0; LIVE unavailable zgodnie z kontrolowanym monkeypatch. Negatywny przypadek braku left summary zwrócił PARTIAL i catalog.available=false, lecz test oczekiwał reports.summary is None. Rzeczywista odpowiedź to obiekt {available:false,state:unavailable,reason:...}; oczekiwania nie zmieniono, produkcji nie zmieniono. Izolacja katalogów była różna. Test run: 90 passed, 1 failed, błąd wyłącznie powyższej asercji. Pełny zakres w walkthrough I5.
+
+B — A/B: osobny test obserwacyjny przeszedł, 12 sparowanych bloków, po jednej rozgrzewce na wariant. Mediana T=0 3.393 ms (min 2.624, max 4.168); T=1 7.363 ms (min 6.573, max 10.577), sparowany przyrost mediany 4.040 ms / 119.1% mediany T=0; T=100 10.133 ms (min 8.703, max 13.176), sparowany przyrost 7.256 ms / 213.9%. T=1 zapisało 8 rekordów/2304 B na próbkę, T=100 14/3865 B, T=0 zero. To koszt całego wywołania w małym sztucznym bundle, nie izolowany koszt loggera ani prognoza produkcyjna; bez p99/progu.
+
+C — NOWY RESOLVER RUNTIME: przed i po próbie backend running/ready, ta sama obserwowana tożsamość procesu. Przy T=0 fazy A/C nie dodały logu; T=100 faza B dodała dokładnie jeden JSONL w semantic_logs/raw i żaden per-user; .partial nie powstał; T przywrócono do 0. MCP status ok, bundle complete, selected_fields=[], LIVE available/fresh revision 138, provenance live, workspace_sync unverified, cycle_semantic_status stale. Fakty i katalog odpowiedzi były zgodne; cycle_report_validation.report_live_binding_verified=false. To dowód badanej ścieżki w działającym runtime, nie atestacja całego bytecode.
+
+PUBLIKACJA: opublikowano wyłącznie zweryfikowaną kopię fazy C w semantic_logs/published/get_project_architecture_20261211T210252672106Z_e8612cf748a44aefbec5dee779b914cd.jsonl (14 rekordów). SHA256 źródła 505359df52b7bb779250bc7f5b664c087b4dddc28e0add8c7d9745000296f651; SHA256 kopii e8bd3136b56cb046d3f5016c6d2a210a8776d7522e70d2dd2716749bf34f37e4. Redakcja wyłącznie selection.facts.repository → <REDACTED_REPOSITORY>; pozostałe stringi przeszły skan ścieżek/sekretów. Oryginał raw pozostaje lokalny.
+
+OGRANICZENIA: MCP-01 oracle niepełny; test negatywny sygnalizuje contract mismatch test/odpowiedź do audytu. A/B nie separuje czystego kosztu loggera. V1 old location i I4 new location są odrębnymi dowodami. Bez FULL produkcyjnego, pełnego suite, profilera, restartu przez agenta ani dalszych narzędzi MCP.
+
+=== END R01.5-A-I5-ORACLE-OVERHEAD-RUNTIME ===
diff --git a/refaktoryzacja MCP.md b/refaktoryzacja MCP.md
--- a/refaktoryzacja MCP.md
+++ b/refaktoryzacja MCP.md
@@ -743,0 +744,17 @@
+## R01.5-A-I5-ORACLE-OVERHEAD-RUNTIME
+
+### A — ręczny oracle source→FULL→MCP
+
+Test na dwóch małych repozytoriach o basename `project` spełnił dodatnie oczekiwania policzone z kodu źródłowego: left nodes=2, hard edges=1, collisions=0; right nodes=3, hard edges=2, collisions=0. Publiczne MCP .fn zwróciło właściwe wybrane raporty, z kontrolowanym LIVE unavailable. Negatywny brak lewego summary dał PARTIAL i `report_catalog.summary.available=false`; dostarczony test następnie zawiódł, bo oczekiwał `reports.summary is None`, podczas gdy kontrakt zwrócił obiekt unavailable z `available=false`, `state=unavailable` i reason. Asercji nie zmieniono, production nie zmieniono. Wspólny run oracle + istniejące pełne raporty + test ścieżek: 90 passed, 1 failed, błąd w tej jednej asercji. Niezależny oracle semantyczny pozostaje PARTIAL; metryki nie obejmują całego graph/artifacts/cycles.
+
+### B — obserwacja kosztu A/B
+
+Izolowany test obserwacyjny z 12 sparowanymi blokami i rotowaną kolejnością przeszedł. Mediany całego wywołania: T=0 3.393 ms (min 2.624, max 4.168); T=1 7.363 ms (min 6.573, max 10.577), sparowany przyrost mediany 4.040 ms czyli 119.1% mediany T=0; T=100 10.133 ms (min 8.703, max 13.176), sparowany przyrost 7.256 ms czyli 213.9%. T=0 tworzyło 0 rekordów/0 B, T=1 8 rekordów/2304 B, T=100 14/3865 B. To obserwacja całego wywołania na ręcznym małym bundle, obejmująca I/O JSONL i niezmienny koszt odczytu T=0; nie izoluje czystego kosztu loggera, nie jest benchmarkiem produkcyjnym i nie ustala progu/p99.
+
+### C — adopcja nowej lokalizacji
+
+Rzeczywisty MCP przy T=0/100/0 zwrócił poprawne odpowiedzi; wyłącznie środkowa faza dodała jeden JSONL do `semantic_logs/raw/`, bez zmiany starego per-user katalogu i bez .partial. Końcowe T=0. Backend przed/po był running i ready z tą samą obserwowaną tożsamością. Log zgadzał się z odpowiedzią i katalogiem: fields=[], wszystkie report_read w kolejności katalogu, response=ok, overlay zgodny; LIVE fresh, provenance live, workspace_sync unverified, cycle semantics stale, historyczne binding false. Dowód dotyczy badanej ścieżki MCP, nie całego bytecode.
+
+Jedna kopia fazy C została opublikowana w `semantic_logs/published/get_project_architecture_20261211T210252672106Z_e8612cf748a44aefbec5dee779b914cd.jsonl` po walidacji i redakcji wyłącznie `selection.facts.repository`. SHA256 źródła: `505359df52b7bb779250bc7f5b664c087b4dddc28e0add8c7d9745000296f651`; kopii: `e8bd3136b56cb046d3f5016c6d2a210a8776d7522e70d2dd2716749bf34f37e4`.
+
+I5 nie zamyka R01.5, MCP-01, R01 ani 01.09/G14. Semantyczna trafność pozostaje częściowo sprawdzona, a pomiar nie oddziela kosztu loggera od reszty funkcji.
```

## NEXT_STEP

Przekazać pełne SHA raportu i jednej kopii C do GPT Web. Negatywne oczekiwanie testu wymaga decyzji audytora; nie zmieniałem go ani produkcji. Nie ogłaszać FINAL PASS semantyczny ani całego R01.5/MCP-01/R01.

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
