from pathlib import Path
from types import SimpleNamespace

import pytest

from contextor.core.paths import atomic_write, output_dir, report_io_path, repository_output_dir
from contextor.core.repository_identity import ensure_repository_identity, registry_meta_path
from contextor.ui import gui_parser, system_actions


def _registered_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    ensure_repository_identity(path)
    return path.resolve()


def _write(path, content):
    atomic_write(report_io_path(path), content)


@pytest.fixture
def dialogs(monkeypatch):
    state = SimpleNamespace(confirmations=[], errors=[], warnings=[], infos=[], opened=[], confirm=True)

    def askyesno(title, message, **kwargs):
        state.confirmations.append(message)
        return state.confirm

    monkeypatch.setattr(system_actions.messagebox, "askyesno", askyesno)
    monkeypatch.setattr(system_actions.messagebox, "showerror", lambda title, message, **kwargs: state.errors.append(message))
    monkeypatch.setattr(system_actions.messagebox, "showwarning", lambda title, message, **kwargs: state.warnings.append(message))
    monkeypatch.setattr(system_actions.messagebox, "showinfo", lambda title, message, **kwargs: state.infos.append(message))
    monkeypatch.setattr(system_actions, "_open_folder", state.opened.append)
    return state


def test_open_output_selects_only_repository(isolated_dirs, dialogs):
    first = _registered_repo(isolated_dirs / "a" / "same")
    second = _registered_repo(isolated_dirs / "b" / "same")
    first_dir = repository_output_dir(first)
    second_dir = repository_output_dir(second)
    report_io_path(first_dir).mkdir(parents=True)
    report_io_path(second_dir).mkdir(parents=True)
    system_actions.handle_open_output_folder(str(second))
    assert dialogs.opened == [second_dir]
    assert first_dir != second_dir
    assert not dialogs.errors


def test_empty_output_isolates_repositories_and_legacy(isolated_dirs, dialogs):
    first = _registered_repo(isolated_dirs / "a" / "same")
    second = _registered_repo(isolated_dirs / "b" / "same")
    first_dir = repository_output_dir(first)
    second_dir = repository_output_dir(second)
    files = [
        first_dir / "full" / "current" / "summary.json",
        first_dir / "layers" / ("a" * 64) / "snapshots" / ("b" * 32) / "summary.json",
        first_dir / "projections" / ("c" * 64) / ("d" * 64 + ".json"),
    ]
    for path in files:
        _write(path, "selected")
    foreign = second_dir / "full" / "current" / "summary.json"
    legacy = output_dir() / "legacy_summary.json"
    _write(foreign, "foreign")
    _write(legacy, "legacy")
    first_meta = registry_meta_path(first)
    second_meta = registry_meta_path(second)
    first_meta_before = first_meta.read_bytes()
    second_meta_before = second_meta.read_bytes()
    dialogs.confirm = False
    system_actions.handle_empty_output_folder(str(first))
    assert all(report_io_path(path).is_file() for path in files)
    dialogs.confirm = True
    system_actions.handle_empty_output_folder(str(first))
    assert len(dialogs.confirmations) == 2
    assert str(first_dir) in dialogs.confirmations[-1]
    assert str(first) in dialogs.confirmations[-1]
    assert report_io_path(first_dir).is_dir()
    assert not list(report_io_path(first_dir).iterdir())
    assert report_io_path(foreign).read_text(encoding="utf-8") == "foreign"
    assert report_io_path(legacy).read_text(encoding="utf-8") == "legacy"
    assert first_meta.read_bytes() == first_meta_before
    assert second_meta.read_bytes() == second_meta_before
    assert not dialogs.errors
    assert not dialogs.warnings


@pytest.mark.parametrize("registered", [False, True])
def test_missing_output_does_not_create_directories(isolated_dirs, dialogs, registered):
    root = isolated_dirs / "repo"
    root.mkdir()
    if registered:
        ensure_repository_identity(root)
    system_actions.handle_open_output_folder(str(root))
    system_actions.handle_empty_output_folder(str(root))
    assert not output_dir().exists()
    assert not dialogs.opened
    assert not dialogs.confirmations
    if registered:
        assert len(dialogs.infos) == 2
    else:
        assert len(dialogs.errors) == 2
        assert registry_meta_path(root) is None


def test_empty_repository_selection_never_uses_cwd(isolated_dirs, dialogs, monkeypatch):
    monkeypatch.chdir(isolated_dirs)
    sentinel = output_dir() / "must_survive.json"
    _write(sentinel, "keep")
    system_actions.handle_open_output_folder("")
    system_actions.handle_empty_output_folder("")
    assert report_io_path(sentinel).is_file()
    assert not dialogs.opened
    assert not dialogs.confirmations
    assert len(dialogs.errors) == 2


def test_redirected_namespace_is_not_cleared(isolated_dirs, dialogs):
    first = _registered_repo(isolated_dirs / "first")
    second = _registered_repo(isolated_dirs / "second")
    first_dir = repository_output_dir(first)
    second_dir = repository_output_dir(second)
    sentinel = second_dir / "must_survive.json"
    _write(sentinel, "keep")
    try:
        first_dir.symlink_to(second_dir, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Directory symlink unavailable: {exc}")
    system_actions.handle_empty_output_folder(str(first))
    assert report_io_path(sentinel).is_file()
    assert not dialogs.confirmations
    assert dialogs.errors


def test_report_picker_uses_namespace_not_cwd(isolated_dirs, monkeypatch):
    root = _registered_repo(isolated_dirs / "repo")
    unrelated = isolated_dirs / "unrelated"
    unrelated.mkdir()
    monkeypatch.chdir(unrelated)
    directory = repository_output_dir(root)
    assert system_actions.report_picker_initial_dir(root) == root
    assert not report_io_path(directory).exists()
    report_io_path(directory).mkdir(parents=True)
    assert system_actions.report_picker_initial_dir(root) == directory
    assert directory != unrelated


def test_remembered_report_requires_matching_repository(isolated_dirs):
    first = (isolated_dirs / "first").resolve()
    second = (isolated_dirs / "second").resolve()
    state = {"json_file": "report.json", "json_file_repo": str(first)}
    assert gui_parser._remembered_report_path(state, first) == "report.json"
    assert gui_parser._remembered_report_path(state, second) == ""
    assert gui_parser._remembered_report_path(state, None) == ""
    assert gui_parser._remembered_report_path({"json_file": "legacy.json"}, first) == ""


def test_parser_repository_switch_does_not_execute_old_selection(isolated_dirs, monkeypatch, dialogs):
    first = _registered_repo(isolated_dirs / "first")
    second = _registered_repo(isolated_dirs / "second")
    first_source = first / "report.json"
    second_source = second / "report.json"
    second_dir = repository_output_dir(second)
    report_io_path(second_dir).mkdir(parents=True)
    selected = [str(first)]
    commands, calls, picker_calls = {}, [], []
    state = {"json_file": str(first_source), "json_file_repo": str(first), "search_term": "pkg.py"}

    class Variable:
        def __init__(self, value=None, **kwargs):
            self.value = value

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    class Widget:
        def __init__(self, *args, **kwargs):
            command = kwargs.get("command")
            if command is not None:
                commands[kwargs["text"]] = command

        def __getattr__(self, name):
            return lambda *args, **kwargs: None

    monkeypatch.setattr(gui_parser.tk, "Toplevel", Widget)
    monkeypatch.setattr(gui_parser.tk, "StringVar", Variable)
    monkeypatch.setattr(gui_parser.tk, "BooleanVar", Variable)
    for name in ("Label", "Frame", "Entry", "Button", "Checkbutton"):
        monkeypatch.setattr(gui_parser.ttk, name, Widget)
    monkeypatch.setattr(gui_parser.theme, "retint", lambda *args: None)
    monkeypatch.setattr(gui_parser, "HeaderTooltipManager", Widget)
    monkeypatch.setattr(gui_parser, "create_progress_bar", lambda *args: Widget())
    monkeypatch.setattr(gui_parser, "load_state", lambda: dict(state))
    monkeypatch.setattr(gui_parser, "save_state", lambda **kwargs: state.update(kwargs))

    def picker(**kwargs):
        picker_calls.append(kwargs)
        return str(second_source)

    monkeypatch.setattr(gui_parser.filedialog, "askopenfilename", picker)

    def parse(json_path, query, repo_path, **kwargs):
        calls.append((json_path, query, repo_path, kwargs))

    monkeypatch.setattr(gui_parser, "parse_and_filter_json", parse)
    monkeypatch.setattr(gui_parser, "run_with_progress", lambda parent, progress, task, **kwargs: task())
    gui_parser.run_parser_window(repo_path=str(first), repo_path_provider=lambda: selected[0])
    selected[0] = str(second)
    commands["Parse JSON"]()
    assert calls == []
    assert dialogs.warnings
    commands["Parse JSON"]()
    assert calls == []
    commands["Browse…"]()
    assert picker_calls[-1]["initialdir"] == str(second_dir)
    assert state["json_file"] == str(second_source)
    assert state["json_file_repo"] == str(second)
    commands["Parse JSON"]()
    assert calls == [(str(second_source), "pkg.py", str(second), {"public_api_only": False})]


def test_main_gui_output_wrappers_forward_selected_repository(isolated_dirs, monkeypatch):
    from contextor.ui import gui

    selected = str(isolated_dirs / "repo")
    controller = SimpleNamespace(repo_path_var=SimpleNamespace(get=lambda: selected))
    calls = []
    monkeypatch.setattr(gui, "handle_open_output_folder", lambda path: calls.append(("open", path)))
    monkeypatch.setattr(gui, "handle_empty_output_folder", lambda path: calls.append(("clear", path)))
    gui.ContextorGUI.open_output_folder(controller)
    gui.ContextorGUI.empty_output_folder(controller)
    assert calls == [("open", selected), ("clear", selected)]
