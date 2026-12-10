# R01-I2-I1B — BLOCKED_SEMANTIC_INTEGRITY

## FULL_WRITER_MIGRATION

UNKNOWN / BLOCKED: proponowana migracja została wycofana po celowanej weryfikacji. Nie pozostawiono zmiany produkcyjnej. `write_global_reports` pozostał przy dotychczasowym kontrakcie.

## LAYER_WRITER_MIGRATION

DIRECT_EVIDENCE: żądany `automatic_layer|layer/<64-znakowy SHA-256>/snapshots/<32-znakowy run_id>/summary.json.tmp` na Windows przekracza limit ścieżki w rzeczywistym zapisie przez `save_json → atomic_write`. Błędy powtarzały się w pięciu testach writerów layer i w teście produkcyjnej analizy layer. `atomic_write` po `mkdir` nie mógł otworzyć `.tmp` (`FileNotFoundError`), a w teście automatic high-risk samo `mkdir` zwróciło `WinError 206: The filename or extension is too long`. To jest rzeczywisty kontrprzykład dla proponowanego layoutu w środowisku testowym, nie hipoteza o registry ani o uprawnieniach. Skracanie fixture path tylko ukryłoby problem produkcyjny.

## AUTOMATIC_LAYER_BINDING

BLOCKED: proponowane wiązanie v4 w transakcji zostało wycofane razem z migracją writerów. Test automatic high-risk nie dotarł do admission, ponieważ utworzenie katalogu snapshot zakończyło się `WinError 206`.

## REPOSITORY_DIFF_ISOLATION

CONTRACT_PROVED częściowo: testy, które nie trafiały w długą ścieżkę layer, przeszły. Nie certyfikuję migracji, ponieważ pełny wymagany zestaw nie przeszedł.

## SCOPE_WRITE_ISOLATION

BLOCKED: proponowana przestrzeń layer nie jest zapisywalna dla typowej długości katalogu `isolated_dirs` na tym Windows. Potrzebna jest decyzja audytora o kontrakcie ścieżek Windows i granicach długości; ten etap nie projektuje rozwiązania.

## SNAPSHOT_IDENTITY

BLOCKED: 32-znakowy run ID nie został zakwestionowany jako identyfikator, lecz jego połączenie z 64-znakowym digestem scope i pozostałymi komponentami ścieżki nie przeszło rzeczywistego zapisu. Nie zmieniano `paths.py`.

## TEST_RESULTS

Wymagany CPython 3.15.2: 90 passed, 8 failed w `tests/test_io_manager.py tests/test_pipeline.py tests/test_repository_identity_initialization.py tests/test_report_identity.py tests/test_report_paths.py -q`. Siedem failures dotyczyło długości ścieżki snapshot layer / automatic layer (`FileNotFoundError` przy `.tmp` albo `WinError 206` przy `mkdir`). Ósmy: istniejący `test_layer_report_writers_receive_datestamp` w `tests/test_pipeline.py` oczekuje `forwarded["datestamp"]` dla obu writerów; proponowany kontrakt usuwa ten argument, a prompt nie obejmował aktualizacji tego testu. To niezależny SOURCE_DRIFT kontraktu testowego. Po wycofaniu zmian produkcyjnych i testowych w statusie pozostaje tylko `walkthrough.md`. Nie uruchomiono produkcyjnego FULL ani restartu.

## EXACT_DIFFS

FILES_CHANGED=NONE
ACTUAL_DIFF=DIFFS=NONE

## REMAINING_LIMITATIONS

R01-I2-I1A pozostaje w HEAD. I1B nie zostało wdrożone. Wymagane są poprawione instrukcje uwzględniające limit ścieżek Windows oraz istniejący test kontraktowy `test_layer_report_writers_receive_datestamp`; bez tego obowiązuje `BLOCKED_SEMANTIC_INTEGRITY` zgodnie z AGENTS.md pkt 15. Nie wykonano stagingu, commitu ani push.
