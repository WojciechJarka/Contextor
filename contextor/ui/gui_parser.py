"""
ui/gui_parser.py

Search tool GUI for filtering JSON output matrices,
exploring semantic linkages and public API intersections.
"""

import hashlib
import json
import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from contextor.core.paths import atomic_write, report_io_path, repository_output_dir
from contextor.core.report_query import (
    filter_public_artifact_report,
    query_indexed_report,
    rewrite_selected_indices,
)
from contextor.core.report_identity import read_bound_report
from contextor.core.repository_identity import RepositoryIdentityError
from contextor.ui import theme
from contextor.ui.path_memory import load_state, save_state
from contextor.ui.progress_widget import create_progress_bar, run_with_progress
from contextor.ui.system_actions import report_picker_initial_dir
from contextor.ui.theme import PAD_LG, PAD_MD, PAD_SM, HeaderTooltipManager

def find_contextor_registry(repo_path):
    """Resolve one repository's dictionaries from Contextor's central registry."""

    from contextor.core.repository_identity import registry_meta_path

    meta_path = registry_meta_path(repo_path)
    if meta_path is not None:
        mod_reg = meta_path.parent / "module_registry.json"
        art_reg = meta_path.parent / "artifact_registry.json"
        if mod_reg.is_file() and art_reg.is_file():
            return str(mod_reg), str(art_reg)

    raise Exception(f"Could not find central Contextor registries for {repo_path}")


def _save_projection(projection: dict, repo_path, output_dir, filename: str) -> str:
    """Persist a projection in its source report namespace."""
    directory = (repository_output_dir(repo_path, base=output_dir) / "projections" / projection["source_report_digest"])
    output_path = directory / filename
    atomic_write(report_io_path(output_path), json.dumps(projection, indent=2, ensure_ascii=False))
    return str(output_path)


def _filtered_projection_filename(search_term: str, public_api_only: bool) -> str:
    """Derive a stable identity from complete filter inputs."""
    serialized = json.dumps([search_term, public_api_only], ensure_ascii=True, separators=(",", ":")).encode("utf-8")
    return f"filter_{hashlib.sha256(serialized).hexdigest()}.json"


def rewrite_index_to_text(json_path, repo_path, output_dir=None):
    """Rewrite a verified compact report with its historical index."""

    if not report_io_path(json_path).exists():
        raise FileNotFoundError(f"File {json_path} does not exist.")

    data, catalog = read_bound_report(json_path, repo_path)

    artifacts = data.get("artifacts", {})
    if not isinstance(artifacts, dict):
        raise Exception("Report must contain an 'artifacts' object.")
    rewritten_artifacts, diagnostics = rewrite_selected_indices(artifacts, catalog)

    rewritten_data = {
        "_format_version": "4_text",
        "_format_note": (
            "Named projection of a verified schema-v4 compact "
            "artifact report using its historical index."
        ),
        "report_header": data.get("report_header", {}),
        "runtime": data.get("runtime", {}),
        "debug_info": data.get("debug_info", {}),
        "module_count": data.get("module_count", 0),
        "artifact_count": len(rewritten_artifacts),
        "shared_artifact_count": data.get("shared_artifact_count", 0),
        "index_diagnostics": diagnostics,
        "artifacts": rewritten_artifacts,
        "report_identity": data["report_identity"],
        "source_report_digest": data["report_digest"],
    }

    if "shared_artifact_keys" in data:
        shared_artifacts = []
        for key in data["shared_artifact_keys"]:
            str_key = str(key)
            resolved = catalog.artifacts.get(str_key) or (
                catalog.recovered_artifacts or {}
            ).get(str_key)
            if resolved:
                shared_artifacts.append(resolved)
            else:
                diagnostics["dropped_references"].append(
                    {"field": "shared_artifact_keys", "artifact_id": str_key}
                )
        rewritten_data["shared_artifacts"] = shared_artifacts

    return _save_projection(rewritten_data, repo_path, output_dir, "rewrite.json")

# ==========================================================
# This parser requires a verified schema-v4 compact report and its historical index.
# ==========================================================
def parse_and_filter_json(json_path, search_term, repo_path, output_dir=None, public_api_only=False):
    """Select complete indexed artifact blocks and save their resolved text form."""

    if not report_io_path(json_path).exists():
        raise FileNotFoundError(f"File {json_path} does not exist.")

    data, catalog = read_bound_report(json_path, repo_path)

    if not isinstance(data.get("artifacts"), dict) or not data["artifacts"]:
        raise Exception("Report must contain 'artifacts'.")
    query_data = filter_public_artifact_report(data, catalog) if public_api_only else data
    query_result = query_indexed_report(
        query_data,
        search_term,
        catalog,
        repo_root=repo_path,
        resolve_indices=True,
    )
    filtered_artifacts = query_result["artifacts"]

    parsed_data = {
        "_format_version": "4_text",
        "_format_note": (
            "Filtered named projection of a verified schema-v4 "
            "compact artifact report using its historical index."
        ),
        "report_header": data.get("report_header", {}),
        "runtime": data.get("runtime", {}),
        "debug_info": data.get("debug_info", {}),
        "module_count": data.get("module_count", 0),
        "artifact_count": len(filtered_artifacts),
        "shared_artifact_count": data.get("shared_artifact_count", 0),
        "query_resolution": query_result["resolution"],
        "query_diagnostics": query_result["diagnostics"],
        "artifacts": filtered_artifacts,
        "report_identity": data["report_identity"],
        "source_report_digest": data["report_digest"],
    }

    return _save_projection(parsed_data, repo_path, output_dir, _filtered_projection_filename(search_term, public_api_only))


def _parser_repository(repo_path) -> Path | None:
    if not repo_path or not str(repo_path).strip():
        return None
    try:
        return Path(repo_path).expanduser().resolve()
    except (OSError, ValueError, RuntimeError):
        return None


def _remembered_report_path(state: dict, repository: Path | None) -> str:
    if repository is None:
        return ""
    saved_repo = state.get("json_file_repo")
    if not isinstance(saved_repo, str) or not saved_repo:
        return ""
    if Path(saved_repo) != repository:
        return ""
    saved_file = state.get("json_file", "")
    return saved_file if isinstance(saved_file, str) else ""


def run_parser_window(repo_path=None, parent=None, *, repo_path_provider=None):
    parser_win = tk.Toplevel(parent) if parent else tk.Toplevel()
    parser_win.title("Parser JSON")

    state = load_state()

    def selected_repository():
        raw = repo_path_provider() if repo_path_provider is not None else repo_path
        return _parser_repository(raw)

    active_repository = selected_repository()
    parser_pos = state.get("parser_pos", "")
    if parser_pos:
        parser_win.geometry(parser_pos)

    parser_win.minsize(700, 250)
    parser_win.configure(bg=theme.BG)
    theme.retint(parser_win)

    ttk.Label(parser_win, text="Parse JSON", style="Header.TLabel").pack(
        anchor="w", padx=PAD_LG, pady=(PAD_LG, 0)
    )
    sub_label = ttk.Label(
        parser_win,
        text="Filter artifact report by file name or symbol (it must be a full artifact JSON report)",
        style="Sub.TLabel",
    )
    sub_label.pack(anchor="w", padx=PAD_LG, pady=(2, PAD_MD))

    p_tooltip = HeaderTooltipManager(
        sub_label,
        "Filter artifact report by file name or symbol (it must be a full artifact JSON report)",
    )

    ttk.Label(parser_win, text="JSON File", style="Field.TLabel").pack(anchor="w", padx=PAD_LG)

    json_path_var = tk.StringVar(value=_remembered_report_path(state, active_repository))
    frame_file = ttk.Frame(parser_win)
    frame_file.pack(fill="x", padx=PAD_LG, pady=(2, PAD_MD))
    frame_file.columnconfigure(0, weight=1)

    ttk.Entry(frame_file, textvariable=json_path_var).grid(
        row=0, column=0, sticky="ew", padx=(0, PAD_SM)
    )

    def synchronize_repository():
        nonlocal active_repository
        selected = selected_repository()
        if selected == active_repository:
            return False
        active_repository = selected
        json_path_var.set(_remembered_report_path(load_state(), active_repository))
        return True

    def browse_json():
        synchronize_repository()
        try:
            directory = report_picker_initial_dir(active_repository)
            path = filedialog.askopenfilename(
                initialdir=str(directory), filetypes=[("JSON files", "*.json")]
            )
        except (RepositoryIdentityError, OSError, ValueError, RuntimeError, tk.TclError) as exc:
            messagebox.showerror("Error", str(exc), parent=parser_win)
            return
        if path:
            json_path_var.set(path)
            save_state(json_file=path, json_file_repo=str(active_repository))

    b_browse = ttk.Button(
        frame_file, text="Browse…", style="Secondary.TButton", command=browse_json
    )
    b_browse.grid(row=0, column=1)
    p_tooltip.bind_tooltip(b_browse, "Select JSON file generated by Contextor.")

    ttk.Label(
        parser_win, text="File name or symbol (e.g. main.py or main)", style="Field.TLabel"
    ).pack(anchor="w", padx=PAD_LG)

    search_var = tk.StringVar(value=state.get("search_term", ""))
    name_entry = ttk.Entry(parser_win, textvariable=search_var)
    name_entry.pack(fill="x", padx=PAD_LG, pady=(2, PAD_LG))

    public_api_var = tk.BooleanVar(value=state.get("public_api_only", False))
    cb_api = ttk.Checkbutton(
        parser_win,
        text="Public API Only (hide private names)",
        variable=public_api_var,
        style="TCheckbutton",
    )
    cb_api.pack(anchor="w", padx=PAD_LG, pady=(0, PAD_LG))
    p_tooltip.bind_tooltip(
        cb_api, "Filter private names; zero detected consumers does not make an API private."
    )

    def on_closing():
        import re

        geom = parser_win.geometry()
        m = re.match(r"^(\d+x\d+)([+-]?\d+)([+-]?\d+)$", geom.replace("+-", "-"))
        if m:
            size = m.group(1)
            x, y = max(0, int(m.group(2))), max(0, int(m.group(3)))
            pos = f"{size}+{x}+{y}"
        else:
            pos = ""

        save_state(
            parser_pos=pos, search_term=search_var.get(), public_api_only=public_api_var.get()
        )
        parser_win.destroy()

    def execute_parsing():
        if synchronize_repository():
            messagebox.showwarning(
                "Repository changed",
                "The selected repository has changed.\nVerify or select the report again.",
                parent=parser_win,
            )
            return
        if active_repository is None:
            messagebox.showwarning("Error", "No repository loaded in the main window.", parent=parser_win)
            return
        json_path = json_path_var.get()
        term = search_var.get()
        public_api = public_api_var.get()

        if not json_path or not term:
            messagebox.showwarning("Error", "Fill in both paths", parent=parser_win)
            return

        selected_repo_path = str(active_repository)
        def task():
            return parse_and_filter_json(json_path, term, selected_repo_path, public_api_only=public_api)

        def on_success(out):
            messagebox.showinfo("Success", f"Output file:\n{out}", parent=parser_win)

        def on_error(exc):
            messagebox.showerror("Error", str(exc), parent=parser_win)

        run_with_progress(
            parser_win,
            progress_bar,
            task,
            on_success=on_success,
            on_error=on_error,
            buttons=[parse_btn],
        )

    parse_btn = ttk.Button(
        parser_win, text="Parse JSON", style="Primary.TButton", command=execute_parsing
    )
    parse_btn.pack(padx=PAD_LG, pady=(0, PAD_MD), fill="x")
    p_tooltip.bind_tooltip(parse_btn, "Execute filtering and generate a new parsed JSON report.")

    progress_bar = create_progress_bar(parser_win)

    parser_win.protocol("WM_DELETE_WINDOW", on_closing)
    return parser_win
