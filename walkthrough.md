# P17-F3-CLEAN-GUI-I1 — repository ID label path equivalence

## VERDICT

**PASS** dla wskazanego kontraktu porównania ścieżek. Testy nie potwierdzają, że to była jedyna przyczyna obserwowanego wcześniej objawu w działającym GUI.

## FILES_CHANGED

- `contextor/ui/gui.py`
- `tests/test_gui_live_startup.py`

## TEST_RESULTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_gui_live_startup.py::test_refresh_repo_identity_matches_equivalent_path_separators tests/test_gui_live_startup.py tests/test_live_desktop_integration.py`: **62 passed**, 2 ostrzeżenia deprecacyjne zależności.
- Nowy test: ścieżka GUI z `/` i callback z `\` wskazują ten sam katalog, więc etykieta otrzymuje `repo_id`; callback dla innego katalogu nie nadpisuje etykiety.
- Nie uruchomiono Desktop, FULL scan ani migracji. Działający proces GUI nie został przeładowany; adopcja zmienionego kodu w tym procesie pozostaje **UNKNOWN**.

## FULL_DIFFS

```diff
diff --git a/contextor/ui/gui.py b/contextor/ui/gui.py
index 2a49d55..1304c74 100644
--- a/contextor/ui/gui.py
+++ b/contextor/ui/gui.py
@@ -2199,7 +2199,14 @@ class ContextorGUI:
             if getattr(self, "_closing", False):
                 return
             repo_path_var = getattr(self, "repo_path_var", None)
-            if repo_path_var is None or repo_path_var.get() == str(path):
+            if (
+                repo_path_var is None
+                or (
+                    repo_path_var.get()
+                    and Path(repo_path_var.get()).expanduser().resolve()
+                    == Path(path).expanduser().resolve()
+                )
+            ):
                 self.repo_id_var.set(label)
         if threading.current_thread() is threading.main_thread():
             apply_label()
diff --git a/tests/test_gui_live_startup.py b/tests/test_gui_live_startup.py
index 9c4eaa6..9d30f09 100644
--- a/tests/test_gui_live_startup.py
+++ b/tests/test_gui_live_startup.py
@@ -124,6 +124,26 @@ def _make_controller(repo_path, root=None):
     return controller
 
 
+def test_refresh_repo_identity_matches_equivalent_path_separators(tmp_path):
+    repo = tmp_path / "repo"
+    repo.mkdir()
+    identity = PersistentIdentityRegistry(str(repo))
+    controller = _make_controller(str(repo).replace("\\", "/"))
+
+    result = ContextorGUI._refresh_repo_identity(controller, str(repo))
+
+    assert result.repo_id == identity.repo_id
+    assert controller.repo_id_var.get() == f"Repo ID: {identity.repo_id}"
+
+    other = tmp_path / "other"
+    other.mkdir()
+    other_identity = PersistentIdentityRegistry(str(other))
+    result = ContextorGUI._refresh_repo_identity(controller, str(other))
+
+    assert result.repo_id == other_identity.repo_id
+    assert controller.repo_id_var.get() == f"Repo ID: {identity.repo_id}"
+
+
 def test_selected_live_repository_predicate_does_not_read_tk_variable(tmp_path):
     selected = tmp_path / "selected"
     other = tmp_path / "other"
```
