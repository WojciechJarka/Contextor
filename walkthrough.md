# P17-F3-I6-I3-R2 — security descriptor buffer correction

## FILES_CHANGED

- `tests/test_windows_private_directory_validation.py`: wyłącznie dwa odczyty deskryptora w `test_accepts_actually_created_private_directory` używają `bytes(PySECURITY_DESCRIPTOR)` zamiast nieistniejącej metody. Fixture, walidacja, asercje i produkcja bez zmian.
- `walkthrough.md`: ten raport.

## TESTS

- Test integracyjny: **1 passed in 0.76s**.
- Plik I3: **21 passed in 1.54s**.
- Wskazany zestaw regresyjny: **55 passed in 1.99s** na lokalnym CPython 3.15.2/Windows.
- **RUNTIME_VERIFIED:** Test utworzył izolowany trusted parent z DACL ustawioną przez Windows API, następnie rzeczywiste `create_private_directory()` utworzyło dziecko. `validate_private_directory(child) == child` potwierdziło, że rzeczywisty owner, protected DACL i komplet ACE odpowiadają polityce tworzenia. Żadna funkcja ACL nie była mockowana w tym teście.
- **RUNTIME_VERIFIED:** `before == after` porównuje binarne reprezentacje deskryptora odczytanego z rzeczywistego dziecka przed i po walidacji. To dowód niezmienności odczytanych `OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION` w tej próbie; nie obejmuje SACL ani równoczesnej podmiany ścieżki.
- **CONTRACT_PROVED:** [Dokumentacja PySECURITY_DESCRIPTOR](https://timgolden.me.uk/pywin32-docs/PySECURITY_DESCRIPTOR.html) potwierdza buffer interface; `bytes(descriptor)` korzysta z tej reprezentacji. Wskazana wcześniej metoda nie należy do udokumentowanego interfejsu.

## Kontrola MCP i ograniczenia

- Contextor MCP: `get_module_context` oraz `get_symbol_implementation` dla `validate_private_directory`, `_private_directory_sddl`, `create_private_directory` zwróciły aktualne sygnatury i implementacje, `workspace_sync=verified`, `canonical_state=fresh`, rewizja **1624**, `syntax_errors=0`.
- Zgodność modelu ze źródłem dotyczy wskazanego modułu; PASS nie certyfikuje całego projektu ani LIVE runtime po restarcie. Nie badano innych tokenów, POSIX ani odporności na podmianę katalogu między kontrolą a późniejszym użyciem.

## VERDICT

**PASS** — odczytowa walidacja istniejącego prywatnego katalogu przeszła test z rzeczywistym deskryptorem; porównanie binarne wykazało brak jego zmiany w trakcie walidacji.

## FULL_DIFFS

### tests/test_windows_private_directory_validation.py

```diff
diff --git a/tests/test_windows_private_directory_validation.py b/tests/test_windows_private_directory_validation.py
index 5d3633c..1ea5684 100644
--- a/tests/test_windows_private_directory_validation.py
+++ b/tests/test_windows_private_directory_validation.py
@@ -439,24 +439,22 @@ def test_accepts_actually_created_private_directory(
         | security.DACL_SECURITY_INFORMATION
     )
 
-    before = (
+    before = bytes(
         security.GetFileSecurity(
             str(child),
             information,
         )
-        .GetSecurityDescriptorBinaryForm()
     )
 
     assert private.validate_private_directory(
         child
     ) == child
 
-    after = (
+    after = bytes(
         security.GetFileSecurity(
             str(child),
             information,
         )
-        .GetSecurityDescriptorBinaryForm()
     )
 
     assert after == before
```
