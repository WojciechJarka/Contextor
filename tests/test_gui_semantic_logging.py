from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from contextor.core import semantic_logging as sl
from contextor.core.paths import semantic_logging_settings_path
from contextor.ui import gui, theme


def _controller(limit):
    return SimpleNamespace(
        root=object(),
        _semantic_sample_limit=limit,
        semantic_sample_limit_var=Mock(),
        semantic_sample_limit_label=Mock(),
    )


@pytest.mark.parametrize("value,expected", [("0", 0), ("0.4", 0), ("0.6", 1), ("31.7", 32), ("100", 100)])
def test_slider_persists_only_changed_integer(isolated_dirs, monkeypatch, value, expected):
    sl.save_sample_limit(0)
    controller = _controller(0)
    save = Mock(wraps=sl.save_sample_limit)
    monkeypatch.setattr(gui, "save_sample_limit", save)
    gui.ContextorGUI._set_semantic_sample_limit(controller, value)
    assert controller._semantic_sample_limit == expected
    assert sl.load_sample_limit() == expected
    controller.semantic_sample_limit_var.set.assert_called_once_with(expected)
    controller.semantic_sample_limit_label.configure.assert_called_once_with(text=f"T: {expected}")
    if expected:
        save.assert_called_once_with(expected)
    else:
        save.assert_not_called()
    save.reset_mock()
    gui.ContextorGUI._set_semantic_sample_limit(controller, str(expected))
    save.assert_not_called()


def test_slider_save_failure_restores_committed_value(isolated_dirs, monkeypatch):
    sl.save_sample_limit(11)
    controller = _controller(11)
    show = Mock()
    monkeypatch.setattr(gui.messagebox, "showerror", show)
    monkeypatch.setattr(sl.os, "replace", Mock(side_effect=OSError("injected replace failure")))
    gui.ContextorGUI._set_semantic_sample_limit(controller, "22")
    assert sl.load_sample_limit() == 11
    assert controller._semantic_sample_limit == 11
    controller.semantic_sample_limit_var.set.assert_called_once_with(11)
    controller.semantic_sample_limit_label.configure.assert_not_called()
    show.assert_called_once_with(
        "Semantic logging", "Could not save the semantic logging sample limit.", parent=controller.root,
    )


@pytest.fixture
def tk_root():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display available")
    root.withdraw()
    previous_theme = theme.active_mode()
    try:
        theme.apply_theme(root, "light")
        yield root
    finally:
        try:
            theme.apply_theme(root, previous_theme)
        finally:
            root.destroy()


def _header(root):
    controller = gui.ContextorGUI.__new__(gui.ContextorGUI)
    controller.root = root
    controller.theme_mode = "light"
    controller.container = gui.ttk.Frame(root)
    controller.container.pack()
    controller._setup_header()
    root.update_idletasks()
    return controller


def test_real_header_slider_and_persistence(isolated_dirs, monkeypatch, tk_root):
    save = Mock(wraps=sl.save_sample_limit)
    monkeypatch.setattr(gui, "save_sample_limit", save)
    controller = _header(tk_root)
    assert controller._semantic_sample_limit == 0
    assert controller.semantic_sample_limit_var.get() == 0
    assert controller.semantic_sample_limit_label.cget("text") == "T: 0"
    assert not semantic_logging_settings_path().exists()
    save.assert_not_called()
    scale = controller.semantic_sample_limit_scale
    assert float(scale.cget("from")) == 0
    assert float(scale.cget("to")) == sl.MAX_SAMPLE_LIMIT
    siblings = scale.master.pack_slaves()
    index = siblings.index(controller.mcp_logs_btn)
    assert siblings[index + 1:index + 3] == [controller.semantic_sample_limit_label, scale]
    scale.set(12.6)
    tk_root.update_idletasks()
    assert controller.semantic_sample_limit_var.get() == 13
    assert sl.load_sample_limit() == 13
    assert controller.semantic_sample_limit_label.cget("text") == "T: 13"
    save.assert_called_once_with(13)
    controller.container.destroy()
    save.reset_mock()
    reloaded = _header(tk_root)
    assert reloaded.semantic_sample_limit_var.get() == 13
    assert reloaded.semantic_sample_limit_label.cget("text") == "T: 13"
    save.assert_not_called()
    theme.set_theme(tk_root, "dark")
    assert gui.ttk.Style(tk_root).lookup("Horizontal.TScale", "troughcolor") == theme.DARK.bg
    reloaded.semantic_sample_limit_scale.set(0)
    tk_root.update_idletasks()
    assert sl.load_sample_limit() == 0
    assert reloaded.semantic_sample_limit_label.cget("text") == "T: 0"
    save.assert_called_once_with(0)


def test_real_slider_failed_save_does_not_reenter(isolated_dirs, monkeypatch, tk_root):
    sl.save_sample_limit(11)
    controller = _header(tk_root)
    save = Mock(side_effect=OSError("injected failure"))
    show = Mock()
    monkeypatch.setattr(gui, "save_sample_limit", save)
    monkeypatch.setattr(gui.messagebox, "showerror", show)
    controller.semantic_sample_limit_scale.set(22)
    tk_root.update_idletasks()
    save.assert_called_once_with(22)
    show.assert_called_once()
    assert controller.semantic_sample_limit_var.get() == 11
    assert controller.semantic_sample_limit_label.cget("text") == "T: 11"
    assert sl.load_sample_limit() == 11
