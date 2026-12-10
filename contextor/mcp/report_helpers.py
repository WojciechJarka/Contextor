from pathlib import Path

from contextor.core.paths import current_report_dir, report_io_path
from contextor.core.repository_identity import RepositoryIdentityError


def get_canonical_report(
    repo_path: str | Path,
    filename: str,
    *,
    scope: str = "full",
    target: str | Path | None = None,
) -> Path | None:
    """Resolve a current report within one repository scope."""
    if (
        not isinstance(filename, str)
        or filename in {"", ".", ".."}
        or "/" in filename
        or "\\" in filename
        or Path(filename).anchor
    ):
        raise ValueError("Invalid report filename")
    try:
        directory = current_report_dir(repo_path, scope, target)
    except RepositoryIdentityError:
        return None
    path = directory / filename
    return path if report_io_path(path).is_file() else None
