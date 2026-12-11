# R01-I2-I1F2-I1 — repository-scoped GUI navigation

## GUI_OUTPUT_AUTHORITY

CODE_PATH_PROVED: `ContextorGUI` now forwards `repo_path_var.get()` to both output actions. `system_actions` resolves the selected existing repository and derives `repository_output_dir`; opening targets that namespace. Missing/unregistered repositories raise into an error dialog. Missing namespace yields an informational dialog and creates nothing.

## REPOSITORY_CLEAR_ISOLATION

CONTRACT_PROVED: real isolated files under the selected namespace are deleted only after confirmation; the namespace directory remains. A same-named second repository's report survives. No deletion function was mocked.

## LEGACY_AND_REGISTRY_PRESERVATION

CONTRACT_PROVED: a legacy file directly under global output and both repository identity metadata files retain their bytes after selected namespace clearing. Empty selection never falls back to CWD.

## REDIRECTED_NAMESPACE_REFUSAL

CODE_PATH_PROVED: the selected namespace is checked for symlink or junction before confirmation and again before traversal. Entry symlinks are unlinked, entry junctions removed as junctions. The redirected namespace test passed on this host.

## REPORT_PICKER_AUTHORITY

CODE_PATH_PROVED: rewrite and parser pickers now start at selected repository namespace if it exists, otherwise at selected repository root. They do not start at CWD/output. The file selection remains explicit, including a source outside the namespace; v4 admission remains the authority for source content.

## PARSER_REPOSITORY_SWITCH

CONTRACT_PROVED: parser receives a live repository provider. After a repository switch it clears or reloads remembered selection, warns, and does not execute the old selection. A subsequent browse and parse uses the new repository.

## REMEMBERED_REPORT_BINDING

CODE_PATH_PROVED: `json_file_repo` is stored beside `json_file`. Only an exact matching resolved repository path restores the file. Legacy state without `json_file_repo` is not inferred. State persistence format otherwise remains unchanged.

## LONG_PATH_FILESYSTEM_OPERATIONS

CODE_PATH_PROVED: `report_io_path` is used for selected repository and namespace existence checks and for namespace iteration. Logical paths are passed to Tk and shell. The existing projection I/O long-path contract is unchanged. GUI navigation on a genuine long Windows path was not exercised in this test run.

## TEST_RESULTS

`.venv/Scripts/python.exe -m pytest tests/test_gui_report_navigation.py tests/test_gui_parser_indexed.py tests/test_report_paths.py -q -rs`: 58 passed, 1 skipped, 2 third-party deprecation warnings. Skip reason: `tests/test_report_paths.py:201: Non-Windows path syntax`. The symlink refusal test passed. `git diff --check` on the four changed tracked source files passed; Git emitted only line-ending conversion notices.

## REMAINING_LIMITATIONS

The code checks redirection of the namespace itself before and after confirmation, but cannot prove race-free deletion if filesystem links are changed concurrently during traversal. No GUI shell or Tk long-path interaction was exercised. No production FULL or restart was run.

## FILES_CHANGED

- `contextor/ui/system_actions.py`
- `contextor/ui/gui.py`
- `contextor/ui/gui_parser.py`
- `contextor/ui/path_memory.py`
- `tests/test_gui_report_navigation.py`

## EXACT_DIFFS / FULL_DIFF

```diff
diff --git a/contextor/ui/gui.py b/contextor/ui/gui.py
index 1304c74..50ae85a 100644
--- a/contextor/ui/gui.py
+++ b/contextor/ui/gui.py
@@ -74,6 +74,7 @@ from contextor.ui.system_actions import (
     handle_empty_output_folder,
     handle_open_output_folder,
     handle_open_runtime_logs_folder,
+    report_picker_initial_dir,
 )
 from contextor.ui.test_runner import (
     TestSuiteUnavailable,
@@ -493,23 +494,28 @@ class ContextorGUI:
             self.parser_win.lift()
             self.parser_win.focus_force()
         else:
-            self.parser_win = run_parser_window(repo_path=self.repo_path_var.get(), parent=self.root)
+            self.parser_win = run_parser_window(
+                repo_path=self.repo_path_var.get(),
+                parent=self.root,
+                repo_path_provider=self.repo_path_var.get,
+            )
 
     def open_rewrite_tool(self):
-        import os
-        from tkinter import filedialog, messagebox
-        output_dir = os.path.abspath("output")
-        if not os.path.exists(output_dir):
-            output_dir = os.getcwd()
-        json_path = filedialog.askopenfilename(
-            title="Select indexed compact JSON to rewrite",
-            initialdir=output_dir, 
-            filetypes=[("JSON files", "*.json")]
-        )
+        repo_path = self.repo_path_var.get()
+        try:
+            directory = report_picker_initial_dir(repo_path)
+            json_path = filedialog.askopenfilename(
+                title="Select indexed compact JSON to rewrite",
+                initialdir=str(directory),
+                filetypes=[("JSON files", "*.json")],
+            )
+        except (RepositoryIdentityError, OSError, ValueError, RuntimeError, tk.TclError) as exc:
+            messagebox.showerror("Error", str(exc))
+            return
         if json_path:
             from contextor.ui.gui_parser import rewrite_index_to_text
             try:
-                out_path = rewrite_index_to_text(json_path, self.repo_path_var.get())
+                out_path = rewrite_index_to_text(json_path, repo_path)
                 messagebox.showinfo("Success", f"Rewritten text JSON saved to:\n{out_path}")
             except Exception as e:
                 messagebox.showerror("Error", f"Failed to rewrite JSON:\n{e}")
@@ -2355,10 +2361,10 @@ class ContextorGUI:
         )
 
     def open_output_folder(self):
-        handle_open_output_folder()
+        handle_open_output_folder(self.repo_path_var.get())
 
     def empty_output_folder(self):
-        handle_empty_output_folder()
+        handle_empty_output_folder(self.repo_path_var.get())
 
     def open_mcp_logs(self):
         handle_open_runtime_logs_folder()
diff --git a/contextor/ui/gui_parser.py b/contextor/ui/gui_parser.py
index 2b5f452..1aa34d2 100644
--- a/contextor/ui/gui_parser.py
+++ b/contextor/ui/gui_parser.py
@@ -7,9 +7,9 @@ exploring semantic linkages and public API intersections.
 
 import hashlib
 import json
-import os
 import re
 import tkinter as tk
+from pathlib import Path
 from tkinter import filedialog, messagebox, ttk
 
 from contextor.core.paths import atomic_write, report_io_path, repository_output_dir
@@ -19,9 +19,11 @@ from contextor.core.report_query import (
     rewrite_selected_indices,
 )
 from contextor.core.report_identity import read_bound_report
+from contextor.core.repository_identity import RepositoryIdentityError
 from contextor.ui import theme
 from contextor.ui.path_memory import load_state, save_state
 from contextor.ui.progress_widget import create_progress_bar, run_with_progress
+from contextor.ui.system_actions import report_picker_initial_dir
 from contextor.ui.theme import PAD_LG, PAD_MD, PAD_SM, HeaderTooltipManager
 
 def find_contextor_registry(repo_path):
@@ -146,11 +148,38 @@ def parse_and_filter_json(json_path, search_term, repo_path, output_dir=None, pu
     return _save_projection(parsed_data, repo_path, output_dir, _filtered_projection_filename(search_term, public_api_only))
 
 
-def run_parser_window(repo_path=None, parent=None):
+def _parser_repository(repo_path) -> Path | None:
+    if not repo_path or not str(repo_path).strip():
+        return None
+    try:
+        return Path(repo_path).expanduser().resolve()
+    except (OSError, ValueError, RuntimeError):
+        return None
+
+
+def _remembered_report_path(state: dict, repository: Path | None) -> str:
+    if repository is None:
+        return ""
+    saved_repo = state.get("json_file_repo")
+    if not isinstance(saved_repo, str) or not saved_repo:
+        return ""
+    if Path(saved_repo) != repository:
+        return ""
+    saved_file = state.get("json_file", "")
+    return saved_file if isinstance(saved_file, str) else ""
+
+
+def run_parser_window(repo_path=None, parent=None, *, repo_path_provider=None):
     parser_win = tk.Toplevel(parent) if parent else tk.Toplevel()
     parser_win.title("Parser JSON")
 
     state = load_state()
+
+    def selected_repository():
+        raw = repo_path_provider() if repo_path_provider is not None else repo_path
+        return _parser_repository(raw)
+
+    active_repository = selected_repository()
     parser_pos = state.get("parser_pos", "")
     if parser_pos:
         parser_win.geometry(parser_pos)
@@ -176,7 +205,7 @@ def run_parser_window(repo_path=None, parent=None):
 
     ttk.Label(parser_win, text="JSON File", style="Field.TLabel").pack(anchor="w", padx=PAD_LG)
 
-    json_path_var = tk.StringVar(value=state.get("json_file", ""))
+    json_path_var = tk.StringVar(value=_remembered_report_path(state, active_repository))
     frame_file = ttk.Frame(parser_win)
     frame_file.pack(fill="x", padx=PAD_LG, pady=(2, PAD_MD))
     frame_file.columnconfigure(0, weight=1)
@@ -185,16 +214,28 @@ def run_parser_window(repo_path=None, parent=None):
         row=0, column=0, sticky="ew", padx=(0, PAD_SM)
     )
 
+    def synchronize_repository():
+        nonlocal active_repository
+        selected = selected_repository()
+        if selected == active_repository:
+            return False
+        active_repository = selected
+        json_path_var.set(_remembered_report_path(load_state(), active_repository))
+        return True
+
     def browse_json():
-        output_dir = os.path.abspath("output")
-        if not os.path.exists(output_dir):
-            output_dir = os.getcwd()
-        path = filedialog.askopenfilename(
-            initialdir=output_dir, filetypes=[("JSON files", "*.json")]
-        )
+        synchronize_repository()
+        try:
+            directory = report_picker_initial_dir(active_repository)
+            path = filedialog.askopenfilename(
+                initialdir=str(directory), filetypes=[("JSON files", "*.json")]
+            )
+        except (RepositoryIdentityError, OSError, ValueError, RuntimeError, tk.TclError) as exc:
+            messagebox.showerror("Error", str(exc), parent=parser_win)
+            return
         if path:
             json_path_var.set(path)
-            save_state(json_file=path)
+            save_state(json_file=path, json_file_repo=str(active_repository))
 
     b_browse = ttk.Button(
         frame_file, text="Browse…", style="Secondary.TButton", command=browse_json
@@ -240,6 +281,16 @@ def run_parser_window(repo_path=None, parent=None):
         parser_win.destroy()
 
     def execute_parsing():
+        if synchronize_repository():
+            messagebox.showwarning(
+                "Repository changed",
+                "The selected repository has changed.\nVerify or select the report again.",
+                parent=parser_win,
+            )
+            return
+        if active_repository is None:
+            messagebox.showwarning("Error", "No repository loaded in the main window.", parent=parser_win)
+            return
         json_path = json_path_var.get()
         term = search_var.get()
         public_api = public_api_var.get()
@@ -248,12 +299,9 @@ def run_parser_window(repo_path=None, parent=None):
             messagebox.showwarning("Error", "Fill in both paths", parent=parser_win)
             return
 
-        if not repo_path:
-            messagebox.showwarning("Error", "No repository loaded in the main window.", parent=parser_win)
-            return
-
+        selected_repo_path = str(active_repository)
         def task():
-            return parse_and_filter_json(json_path, term, repo_path, public_api_only=public_api)
+            return parse_and_filter_json(json_path, term, selected_repo_path, public_api_only=public_api)
 
         def on_success(out):
             messagebox.showinfo("Success", f"Output file:\n{out}", parent=parser_win)
diff --git a/contextor/ui/path_memory.py b/contextor/ui/path_memory.py
index 84d40e5..422937d 100644
--- a/contextor/ui/path_memory.py
+++ b/contextor/ui/path_memory.py
@@ -13,6 +13,7 @@ DEFAULT_STATE = {
     "layer": "",
     "python_file": "",
     "json_file": "",
+    "json_file_repo": "",
     "search_term": "",
     "public_api_only": False,
     "theme": "light",
diff --git a/contextor/ui/system_actions.py b/contextor/ui/system_actions.py
index 0fcbdbb..4ce329b 100644
--- a/contextor/ui/system_actions.py
+++ b/contextor/ui/system_actions.py
@@ -8,10 +8,29 @@ import os
 import shutil
 import subprocess
 import sys
+from pathlib import Path
 from tkinter import messagebox
 
-from contextor.core.paths import output_dir as resolve_output_dir
-from contextor.core.paths import runtime_logs_dir
+from contextor.core.paths import report_io_path, repository_output_dir, runtime_logs_dir
+from contextor.core.repository_identity import RepositoryIdentityError
+
+
+def _selected_repository_root(repo_path) -> Path:
+    if not repo_path or not str(repo_path).strip():
+        raise ValueError("No repository selected.")
+    root = Path(repo_path).expanduser().resolve()
+    if not report_io_path(root).is_dir():
+        raise ValueError("Selected repository directory does not exist.")
+    return root
+
+
+def report_picker_initial_dir(repo_path) -> Path:
+    """Return a repository-scoped starting directory for report selection."""
+    root = _selected_repository_root(repo_path)
+    directory = repository_output_dir(root)
+    if report_io_path(directory).is_dir():
+        return directory
+    return root
 
 
 def _open_folder(path):
@@ -24,18 +43,20 @@ def _open_folder(path):
         subprocess.run(["xdg-open", str(path)])
 
 
-def handle_open_output_folder():
-    # Resolved centrally so the GUI always opens the directory the
-    # reporting layer actually writes to.
-    output_dir = resolve_output_dir()
-
-    if not output_dir.exists():
-        messagebox.showinfo(
-            "Output folder", "Output folder does not exist.\nRun repository analysis to create it."
-        )
-        return
-
-    _open_folder(output_dir)
+def handle_open_output_folder(repo_path):
+    try:
+        root = _selected_repository_root(repo_path)
+        directory = repository_output_dir(root)
+        if not report_io_path(directory).is_dir():
+            messagebox.showinfo(
+                "Output folder",
+                "Repository output folder does not exist.\n"
+                "Run repository analysis to create it.",
+            )
+            return
+        _open_folder(directory)
+    except (RepositoryIdentityError, OSError, ValueError, RuntimeError) as exc:
+        messagebox.showerror("Output folder", str(exc))
 
 
 def handle_open_runtime_logs_folder():
@@ -44,35 +65,51 @@ def handle_open_runtime_logs_folder():
     _open_folder(logs_dir)
 
 
-def handle_empty_output_folder():
-    output_dir = resolve_output_dir()
-
-    if not output_dir.exists():
-        messagebox.showinfo("Output folder", "Output folder does not exist. Nothing to clear.")
+def handle_empty_output_folder(repo_path):
+    try:
+        root = _selected_repository_root(repo_path)
+        directory = repository_output_dir(root)
+        io_directory = report_io_path(directory)
+        if io_directory.is_symlink() or io_directory.is_junction():
+            messagebox.showerror("Empty output", "Refusing to clear a redirected repository output directory.")
+            return
+        if not io_directory.is_dir():
+            messagebox.showinfo("Output folder", "Repository output folder does not exist. Nothing to clear.")
+            return
+    except (RepositoryIdentityError, OSError, ValueError, RuntimeError) as exc:
+        messagebox.showerror("Empty output", str(exc))
         return
 
     confirm = messagebox.askyesno(
-        "Empty output",
-        f"Are you sure you want to delete all contents of the folder:\n{output_dir}\n\n"
+        "Empty repository output",
+        f"Repository:\n{root}\n\n"
+        f"Delete all contents of:\n{directory}\n\n"
+        "This removes current reports, snapshots and projections for the selected repository.\n"
         "This operation cannot be undone.",
     )
-
     if not confirm:
         return
 
     errors = []
-    for entry in output_dir.iterdir():
-        try:
-            if entry.is_dir():
-                shutil.rmtree(entry)
-            else:
-                entry.unlink()
-        except OSError as exc:
-            errors.append(f"{entry.name}: {exc}")
+    try:
+        if io_directory.is_symlink() or io_directory.is_junction():
+            raise OSError("Repository output directory was redirected.")
+        for entry in io_directory.iterdir():
+            try:
+                if entry.is_symlink():
+                    entry.unlink()
+                elif entry.is_junction():
+                    entry.rmdir()
+                elif entry.is_dir():
+                    shutil.rmtree(entry)
+                else:
+                    entry.unlink()
+            except OSError as exc:
+                errors.append(f"{entry.name}: {exc}")
+    except OSError as exc:
+        errors.append(str(exc))
 
     if errors:
-        messagebox.showwarning(
-            "Partial error", "Failed to delete some items:\n" + "\n".join(errors)
-        )
+        messagebox.showwarning("Partial error", "Failed to delete some items:\n" + "\n".join(errors))
     else:
-        messagebox.showinfo("Done", "The contents of the 'output' folder have been deleted.")
+        messagebox.showinfo("Done", f"Repository output cleared:\n{directory}")
diff --git a/tests/test_gui_report_navigation.py b/tests/test_gui_report_navigation.py
new file mode 100644
index 0000000..28f8d00
--- /dev/null
+++ b/tests/test_gui_report_navigation.py
@@ -0,0 +1,235 @@
+from pathlib import Path
+from types import SimpleNamespace
+
+import pytest
+
+from contextor.core.paths import atomic_write, output_dir, report_io_path, repository_output_dir
+from contextor.core.repository_identity import ensure_repository_identity, registry_meta_path
+from contextor.ui import gui_parser, system_actions
+
+
+def _registered_repo(path):
+    path.mkdir(parents=True, exist_ok=True)
+    ensure_repository_identity(path)
+    return path.resolve()
+
+
+def _write(path, content):
+    atomic_write(report_io_path(path), content)
+
+
+@pytest.fixture
+def dialogs(monkeypatch):
+    state = SimpleNamespace(confirmations=[], errors=[], warnings=[], infos=[], opened=[], confirm=True)
+
+    def askyesno(title, message, **kwargs):
+        state.confirmations.append(message)
+        return state.confirm
+
+    monkeypatch.setattr(system_actions.messagebox, "askyesno", askyesno)
+    monkeypatch.setattr(system_actions.messagebox, "showerror", lambda title, message, **kwargs: state.errors.append(message))
+    monkeypatch.setattr(system_actions.messagebox, "showwarning", lambda title, message, **kwargs: state.warnings.append(message))
+    monkeypatch.setattr(system_actions.messagebox, "showinfo", lambda title, message, **kwargs: state.infos.append(message))
+    monkeypatch.setattr(system_actions, "_open_folder", state.opened.append)
+    return state
+
+
+def test_open_output_selects_only_repository(isolated_dirs, dialogs):
+    first = _registered_repo(isolated_dirs / "a" / "same")
+    second = _registered_repo(isolated_dirs / "b" / "same")
+    first_dir = repository_output_dir(first)
+    second_dir = repository_output_dir(second)
+    report_io_path(first_dir).mkdir(parents=True)
+    report_io_path(second_dir).mkdir(parents=True)
+    system_actions.handle_open_output_folder(str(second))
+    assert dialogs.opened == [second_dir]
+    assert first_dir != second_dir
+    assert not dialogs.errors
+
+
+def test_empty_output_isolates_repositories_and_legacy(isolated_dirs, dialogs):
+    first = _registered_repo(isolated_dirs / "a" / "same")
+    second = _registered_repo(isolated_dirs / "b" / "same")
+    first_dir = repository_output_dir(first)
+    second_dir = repository_output_dir(second)
+    files = [
+        first_dir / "full" / "current" / "summary.json",
+        first_dir / "layers" / ("a" * 64) / "snapshots" / ("b" * 32) / "summary.json",
+        first_dir / "projections" / ("c" * 64) / ("d" * 64 + ".json"),
+    ]
+    for path in files:
+        _write(path, "selected")
+    foreign = second_dir / "full" / "current" / "summary.json"
+    legacy = output_dir() / "legacy_summary.json"
+    _write(foreign, "foreign")
+    _write(legacy, "legacy")
+    first_meta = registry_meta_path(first)
+    second_meta = registry_meta_path(second)
+    first_meta_before = first_meta.read_bytes()
+    second_meta_before = second_meta.read_bytes()
+    dialogs.confirm = False
+    system_actions.handle_empty_output_folder(str(first))
+    assert all(report_io_path(path).is_file() for path in files)
+    dialogs.confirm = True
+    system_actions.handle_empty_output_folder(str(first))
+    assert len(dialogs.confirmations) == 2
+    assert str(first_dir) in dialogs.confirmations[-1]
+    assert str(first) in dialogs.confirmations[-1]
+    assert report_io_path(first_dir).is_dir()
+    assert not list(report_io_path(first_dir).iterdir())
+    assert report_io_path(foreign).read_text(encoding="utf-8") == "foreign"
+    assert report_io_path(legacy).read_text(encoding="utf-8") == "legacy"
+    assert first_meta.read_bytes() == first_meta_before
+    assert second_meta.read_bytes() == second_meta_before
+    assert not dialogs.errors
+    assert not dialogs.warnings
+
+
+@pytest.mark.parametrize("registered", [False, True])
+def test_missing_output_does_not_create_directories(isolated_dirs, dialogs, registered):
+    root = isolated_dirs / "repo"
+    root.mkdir()
+    if registered:
+        ensure_repository_identity(root)
+    system_actions.handle_open_output_folder(str(root))
+    system_actions.handle_empty_output_folder(str(root))
+    assert not output_dir().exists()
+    assert not dialogs.opened
+    assert not dialogs.confirmations
+    if registered:
+        assert len(dialogs.infos) == 2
+    else:
+        assert len(dialogs.errors) == 2
+        assert registry_meta_path(root) is None
+
+
+def test_empty_repository_selection_never_uses_cwd(isolated_dirs, dialogs, monkeypatch):
+    monkeypatch.chdir(isolated_dirs)
+    sentinel = output_dir() / "must_survive.json"
+    _write(sentinel, "keep")
+    system_actions.handle_open_output_folder("")
+    system_actions.handle_empty_output_folder("")
+    assert report_io_path(sentinel).is_file()
+    assert not dialogs.opened
+    assert not dialogs.confirmations
+    assert len(dialogs.errors) == 2
+
+
+def test_redirected_namespace_is_not_cleared(isolated_dirs, dialogs):
+    first = _registered_repo(isolated_dirs / "first")
+    second = _registered_repo(isolated_dirs / "second")
+    first_dir = repository_output_dir(first)
+    second_dir = repository_output_dir(second)
+    sentinel = second_dir / "must_survive.json"
+    _write(sentinel, "keep")
+    try:
+        first_dir.symlink_to(second_dir, target_is_directory=True)
+    except OSError as exc:
+        pytest.skip(f"Directory symlink unavailable: {exc}")
+    system_actions.handle_empty_output_folder(str(first))
+    assert report_io_path(sentinel).is_file()
+    assert not dialogs.confirmations
+    assert dialogs.errors
+
+
+def test_report_picker_uses_namespace_not_cwd(isolated_dirs, monkeypatch):
+    root = _registered_repo(isolated_dirs / "repo")
+    unrelated = isolated_dirs / "unrelated"
+    unrelated.mkdir()
+    monkeypatch.chdir(unrelated)
+    directory = repository_output_dir(root)
+    assert system_actions.report_picker_initial_dir(root) == root
+    assert not report_io_path(directory).exists()
+    report_io_path(directory).mkdir(parents=True)
+    assert system_actions.report_picker_initial_dir(root) == directory
+    assert directory != unrelated
+
+
+def test_remembered_report_requires_matching_repository(isolated_dirs):
+    first = (isolated_dirs / "first").resolve()
+    second = (isolated_dirs / "second").resolve()
+    state = {"json_file": "report.json", "json_file_repo": str(first)}
+    assert gui_parser._remembered_report_path(state, first) == "report.json"
+    assert gui_parser._remembered_report_path(state, second) == ""
+    assert gui_parser._remembered_report_path(state, None) == ""
+    assert gui_parser._remembered_report_path({"json_file": "legacy.json"}, first) == ""
+
+
+def test_parser_repository_switch_does_not_execute_old_selection(isolated_dirs, monkeypatch, dialogs):
+    first = _registered_repo(isolated_dirs / "first")
+    second = _registered_repo(isolated_dirs / "second")
+    first_source = first / "report.json"
+    second_source = second / "report.json"
+    second_dir = repository_output_dir(second)
+    report_io_path(second_dir).mkdir(parents=True)
+    selected = [str(first)]
+    commands, calls, picker_calls = {}, [], []
+    state = {"json_file": str(first_source), "json_file_repo": str(first), "search_term": "pkg.py"}
+
+    class Variable:
+        def __init__(self, value=None, **kwargs):
+            self.value = value
+
+        def get(self):
+            return self.value
+
+        def set(self, value):
+            self.value = value
+
+    class Widget:
+        def __init__(self, *args, **kwargs):
+            command = kwargs.get("command")
+            if command is not None:
+                commands[kwargs["text"]] = command
+
+        def __getattr__(self, name):
+            return lambda *args, **kwargs: None
+
+    monkeypatch.setattr(gui_parser.tk, "Toplevel", Widget)
+    monkeypatch.setattr(gui_parser.tk, "StringVar", Variable)
+    monkeypatch.setattr(gui_parser.tk, "BooleanVar", Variable)
+    for name in ("Label", "Frame", "Entry", "Button", "Checkbutton"):
+        monkeypatch.setattr(gui_parser.ttk, name, Widget)
+    monkeypatch.setattr(gui_parser.theme, "retint", lambda *args: None)
+    monkeypatch.setattr(gui_parser, "HeaderTooltipManager", Widget)
+    monkeypatch.setattr(gui_parser, "create_progress_bar", lambda *args: Widget())
+    monkeypatch.setattr(gui_parser, "load_state", lambda: dict(state))
+    monkeypatch.setattr(gui_parser, "save_state", lambda **kwargs: state.update(kwargs))
+
+    def picker(**kwargs):
+        picker_calls.append(kwargs)
+        return str(second_source)
+
+    monkeypatch.setattr(gui_parser.filedialog, "askopenfilename", picker)
+
+    def parse(json_path, query, repo_path, **kwargs):
+        calls.append((json_path, query, repo_path, kwargs))
+
+    monkeypatch.setattr(gui_parser, "parse_and_filter_json", parse)
+    monkeypatch.setattr(gui_parser, "run_with_progress", lambda parent, progress, task, **kwargs: task())
+    gui_parser.run_parser_window(repo_path=str(first), repo_path_provider=lambda: selected[0])
+    selected[0] = str(second)
+    commands["Parse JSON"]()
+    assert calls == []
+    assert dialogs.warnings
+    commands["Parse JSON"]()
+    assert calls == []
+    commands["Browse…"]()
+    assert picker_calls[-1]["initialdir"] == str(second_dir)
+    assert state["json_file"] == str(second_source)
+    assert state["json_file_repo"] == str(second)
+    commands["Parse JSON"]()
+    assert calls == [(str(second_source), "pkg.py", str(second), {"public_api_only": False})]
+
+
+def test_main_gui_output_wrappers_forward_selected_repository(isolated_dirs, monkeypatch):
+    from contextor.ui import gui
+
+    selected = str(isolated_dirs / "repo")
+    controller = SimpleNamespace(repo_path_var=SimpleNamespace(get=lambda: selected))
+    calls = []
+    monkeypatch.setattr(gui, "handle_open_output_folder", lambda path: calls.append(("open", path)))
+    monkeypatch.setattr(gui, "handle_empty_output_folder", lambda path: calls.append(("clear", path)))
+    gui.ContextorGUI.open_output_folder(controller)
+    gui.ContextorGUI.empty_output_folder(controller)
+    assert calls == [("open", selected), ("clear", selected)]
```
