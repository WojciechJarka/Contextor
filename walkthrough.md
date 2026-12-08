# MCP-15-I1 — canonical private storage resolver

## IMPLEMENTATION

**BLOCKED_SEMANTIC_INTEGRITY.** Nie pozostawiono implementacji. Tymczasowo dodane `contextor/core/windows_private_storage.py` i `tests/test_windows_private_storage.py` zostały usunięte po wykryciu sprzeczności między wskazaną dosłowną implementacją a wymaganym kontraktem. Nie zmieniono istniejących resolverów, ACL, admission, routingu, cache ani konfiguracji. Nie utworzono produkcyjnego private storage i nie migrowano danych.

Contextor MCP: próba `get_symbol_implementation` dla `_assert_plain_directory_path` zakończyła się błędem `Cannot establish registry admission location`, związanym ze znaną odmową admission. Dokładne anchory odczytano wtedy bezpośrednio w `contextor/core/registry_migration_inventory.py:47-97` i `tests/test_windows_user_profile.py`. `_assert_plain_directory_path` jest odczytowy i odrzuca brakujące komponenty, symlinki oraz reparse points; zwraca `RegistryMigrationError`, który wskazana implementacja opakowuje w `PrivateDirectoryError`.

## CONTRACT_VERIFICATION

DIRECT_EVIDENCE: w procesie bazowym `shell.SHGetKnownFolderPath(shell.FOLDERID_RoamingAppData, 0, None)` zwróciło istniejący `C:\Users\DafoO\AppData\Roaming`. W osobnym procesie z override `APPDATA` wskazującym **istniejący** `...\AppData\Local` ta sama funkcja zwróciła tę samą ścieżkę Roaming. Jednak w osobnym procesie z override `APPDATA`, `LOCALAPPDATA`, `USERPROFILE`, `CONTEXTOR_STATE_DIR`, `CONTEXTOR_CACHE_DIR`, `CONTEXTOR_REGISTRY_DIR` wskazującymi nieistniejące ścieżki, `SHGetKnownFolderPath(..., 0, None)` zgłosiło `pywintypes.com_error: (-2147024893, 'The system cannot find the path specified.', None, None)`. Wskazany resolver opakował to w `PrivateDirectoryError: Cannot resolve system application data directory`.

To jest kontrprzykład dla wymogu 2 i 3: przy innych override’ach dwóch procesów tego samego użytkownika literalna implementacja nie gwarantuje identycznej lokalizacji, bo w jednym procesie może odmówić resolution. Sam pozytywny przypadek z istniejącą wartością override nie usuwa kontrprzykładu. Nie należy zmieniać oczekiwania testu ani dopisywać wyjątku specyficznego dla Contextora tylko po to, by uzyskać zielony wynik. Przy regule `AGENTS.md` 15 brak niezależnie uzasadnionego sposobu spełnienia całego kontraktu blokuje produkcyjną zmianę.

## TEST_RESULTS

Uruchomiono wskazany focused zestaw (bez FULL):

```text
.venv\Scripts\python.exe -B -m pytest -q tests/test_windows_private_storage.py tests/test_windows_user_profile.py tests/test_windows_private_directory_owner_policy.py
31 passed, 13 failed in 3.63s
```

Jeden fail nowego testu: `test_two_processes_same_user_with_distinct_overrides` — child process `CalledProcessError`, root error `SHGetKnownFolderPath` opisany wyżej. Powtórzenie tylko tego testu `--tb=short` potwierdziło fail (`1 failed in 1.55s`). Pozostałe dwanaście fail dotyczy istniejącego `tests/test_windows_user_profile.py`, z `WindowsUserProfileError: Cannot determine system profile buffer size` w `current_windows_user_profile()`; nie przypisano im nieudowodnionej przyczyny. Testów nie uruchamiano ponownie po usunięciu tymczasowych plików. Wyniki nowego testu nie są wynikami obecnego drzewa, ponieważ plik usunięto zgodnie z blokadą.

## EXACT_DIFFS

FILES_CHANGED: tylko `walkthrough.md` — bieżący raport. Tymczasowo dodane source/test zostały w całości usunięte, więc ich **net ACTUAL_DIFF/FULL_DIFF=NONE**. `walkthrough.md` jako raport nie jest source/test/docs według `AGENTS.md` 10. Żaden plik produkcyjny, testowy ani dokumentacyjny nie pozostaje zmieniony przez ten etap.

## UNKNOWN

- Dlaczego `SHGetKnownFolderPath(..., flags=0)` odmawia w tym środowisku przy nieistniejących override’ach oraz jaki ogólny, udokumentowany kontrakt Windows może spełnić jednocześnie niezależność od override i odmowę dla nieistniejącej lokalizacji: wymaga dodatkowego discovery, bez projektowania na podstawie pojedynczego przypadku.
- Przyczyna dwunastu błędów istniejącego `windows_user_profile` w tym uruchomieniu. Nie zmieniano tego modułu ani jego testów.
- Zachowanie docelowej ścieżki w innych kontach i konfiguracjach Windows; nie zostało ustanowione przez obecne pozytywne przypadki.
