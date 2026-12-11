"""
contextor/ui/system_actions.py

GUI controller actions delegated to manage system operations (I/O, opening windows, clearing output).
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tkinter import messagebox

from contextor.core.paths import report_io_path, repository_output_dir, runtime_logs_dir
from contextor.core.repository_identity import RepositoryIdentityError


def _selected_repository_root(repo_path) -> Path:
    if not repo_path or not str(repo_path).strip():
        raise ValueError("No repository selected.")
    root = Path(repo_path).expanduser().resolve()
    if not report_io_path(root).is_dir():
        raise ValueError("Selected repository directory does not exist.")
    return root


def report_picker_initial_dir(repo_path) -> Path:
    """Return a repository-scoped starting directory for report selection."""
    root = _selected_repository_root(repo_path)
    directory = repository_output_dir(root)
    if report_io_path(directory).is_dir():
        return directory
    return root


def _open_folder(path):
    path = path
    if sys.platform.startswith("win"):
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)])
    else:
        subprocess.run(["xdg-open", str(path)])


def handle_open_output_folder(repo_path):
    try:
        root = _selected_repository_root(repo_path)
        directory = repository_output_dir(root)
        if not report_io_path(directory).is_dir():
            messagebox.showinfo(
                "Output folder",
                "Repository output folder does not exist.\n"
                "Run repository analysis to create it.",
            )
            return
        _open_folder(directory)
    except (RepositoryIdentityError, OSError, ValueError, RuntimeError) as exc:
        messagebox.showerror("Output folder", str(exc))


def handle_open_runtime_logs_folder():
    logs_dir = runtime_logs_dir()
    logs_dir.mkdir(parents=True, exist_ok=True)
    _open_folder(logs_dir)


def handle_empty_output_folder(repo_path):
    try:
        root = _selected_repository_root(repo_path)
        directory = repository_output_dir(root)
        io_directory = report_io_path(directory)
        if io_directory.is_symlink() or io_directory.is_junction():
            messagebox.showerror("Empty output", "Refusing to clear a redirected repository output directory.")
            return
        if not io_directory.is_dir():
            messagebox.showinfo("Output folder", "Repository output folder does not exist. Nothing to clear.")
            return
    except (RepositoryIdentityError, OSError, ValueError, RuntimeError) as exc:
        messagebox.showerror("Empty output", str(exc))
        return

    confirm = messagebox.askyesno(
        "Empty repository output",
        f"Repository:\n{root}\n\n"
        f"Delete all contents of:\n{directory}\n\n"
        "This removes current reports, snapshots and projections for the selected repository.\n"
        "This operation cannot be undone.",
    )
    if not confirm:
        return

    errors = []
    try:
        if io_directory.is_symlink() or io_directory.is_junction():
            raise OSError("Repository output directory was redirected.")
        for entry in io_directory.iterdir():
            try:
                if entry.is_symlink():
                    entry.unlink()
                elif entry.is_junction():
                    entry.rmdir()
                elif entry.is_dir():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
            except OSError as exc:
                errors.append(f"{entry.name}: {exc}")
    except OSError as exc:
        errors.append(str(exc))

    if errors:
        messagebox.showwarning("Partial error", "Failed to delete some items:\n" + "\n".join(errors))
    else:
        messagebox.showinfo("Done", f"Repository output cleared:\n{directory}")
