# R01.5-A-I1 — BLOCKED_SEMANTIC_INTEGRITY

## FINDINGS

DIRECT_EVIDENCE: Pobrana instrukcja `instrukcje_contextor (2).txt` ma `STATUS: CONTINUE`, `WALKTHROUGH_COMMIT: ce21404984d033c140041c0cc3b22176b1196a7b` oraz `TASK: R01.5-A-I1`. SHA zgadza się z opublikowanym raportem D1. Instrukcja wymaga dosłownej implementacji loggera, profilerskiego wyciszenia i testów.

BLOCKED_SEMANTIC_INTEGRITY: Proponowany `SemanticLog.emit` łapie Exception przy zapisie i następnie poza blokiem ochronnym wykonuje `_logger.warning(...)`. Zatwierdzony kontrakt mówi, że błąd loggera nie może ingerować w działanie narzędzia. Ogólna semantyka `logging.Logger.warning` nie zapewnia tej gwarancji dla każdego skonfigurowanego handlera. Izolowana próba na repozytoryjnym `.venv\Scripts\python.exe` z handlerem, którego `emit` podnosi `OSError("handler failed")`, zwróciła `OSError handler failed` z `logger.warning`. To kontrprzykład dla proponowanej implementacji. Test `test_logger_io_failure_does_not_escape` używa tylko `caplog` i nie sprawdza awarii handlera. Nie wolno deklarować nieingerencji na podstawie takiego testu.

CODE_PATH_PROVED: `SemanticLog.emit` w instrukcji otwiera plik przez `path.open("xb")` lub `path.open("ab")` i zapisuje `line` zwykłym `handle.write(line)`. Przy błędzie po częściowym zapisie do istniejącego pliku ustawienie `_failed=True` zatrzymuje dalsze emitowanie, lecz nie naprawia częściowego wiersza. Instrukcja równocześnie nazywa wynik kanałem JSONL. Brak asercji dla częściowego zapisu oraz niezależnego kontraktu określającego, czy częściowo uszkodzony plik jest dopuszczalny. Nie twierdzę, że taka awaria wystąpiła w repozytorium; jest to istotna niewyjaśniona ścieżka błędu.

INFERENCE: Wybór osobnego pliku `semantic_logging.json`, semantyki ostatniego replace i próbkowania „pierwsze T” może być rozsądnym projektem, ale sam prompt architekta nie jest dowodem poprawności. AGENTS.md pkt 15 wymaga niezależnego uzasadnienia kontraktu, pozytywnych i negatywnych testów semantycznych, kontrprzykładów oraz odpowiednich porównań z CPythonem przed modyfikacją production/tests. Powyższy kontrprzykład wymaga korekty projektu/testów, nie mechanicznego wdrożenia dosłownego kodu.

## ACTIONS

Nie zmieniono `contextor/core/paths.py`, `contextor/core/semantic_logging.py`, profilerów, testów, `audyt MCP.txt`, `refaktoryzacja MCP.md`, `audyt.txt` ani konfiguracji. Nie uruchomiono pytest. Wykonano tylko izolowany przykład semantyki CPythona, bez zapisu plików produkcyjnych.

## EVIDENCE / TEST_RESULT

CPython probe:

```python
import logging
logger = logging.getLogger("semantic_probe")
handler = logging.Handler()
def fail(record):
    raise OSError("handler failed")
handler.emit = fail
logger.addHandler(handler)
logger.setLevel(logging.WARNING)
try:
    logger.warning("stopped")
except Exception as exc:
    print(type(exc).__name__, str(exc))
```

Wynik: `OSError handler failed`. Pierwsza próba uruchomienia tego przykładu przez jednowierszowy PowerShell miała błąd cytowania i nie jest dowodem semantycznym; poprawną próbę wykonano przez here-string do `.venv\Scripts\python.exe -`.

## LIMITATIONS

Nie wykonano testu częściowego zapisu ani pełnego audytu proponowanego nowego modułu. Nie ustalono poprawionej strategii obsługi błędów; wymaga ona instrukcji GPT Web po rozpatrzeniu kontrprzykładów. Status D1 discovery pozostaje odrębny; implementacja I1 nie została rozpoczęta.

## FILES_CHANGED

ACTUAL_DIFF=DIFFS=NONE

Zmodyfikowano jedynie `walkthrough.md` jako raport blokady. Brak diffów source/test/docs.

## NEXT_STEP

GPT Web: popraw dosłowną instrukcję I1 i jej negatywne testy albo jawnie skoryguj kontrakt błędów. Rozstrzygnij, co ma się stać po częściowym zapisie istniejącego pliku JSONL. Przed implementacją uwzględnij niezależny dowód CPythona i wpływ na niezmieniony output narzędzia. Nie oznaczaj I1 PASS.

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
