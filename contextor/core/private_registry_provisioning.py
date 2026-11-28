"""Explicit provisioning of a private repository registry root."""

from __future__ import annotations

from pathlib import Path

from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
    _assert_trusted_parent_acl,
    create_private_directory,
)


def provision_private_registry_root(
    state_directory: str | Path,
) -> Path:
    """
    Create a new private registry root beneath a selected
    Contextor state directory.

    Does not adopt an existing registry root.
    Does not migrate identities or change runtime routing.

    The caller must separately establish trust in the
    ancestors of the state directory's parent.
    """
    state = Path(state_directory).expanduser()

    if not state.is_absolute():
        raise ValueError(
            "State directory must be absolute"
        )

    parent = state.parent

    if (
        not parent.is_dir()
        or parent.is_symlink()
        or parent.is_junction()
    ):
        raise PrivateDirectoryError(
            "State directory parent is invalid"
        )

    _assert_trusted_parent_acl(parent)

    if state.is_symlink() or state.is_junction():
        raise PrivateDirectoryError(
            "State directory is a reparse point"
        )

    if state.exists():
        if not state.is_dir():
            raise PrivateDirectoryError(
                "State directory is not a directory"
            )

        _assert_trusted_parent_acl(state)
    else:
        create_private_directory(
            parent,
            state.name,
        )

    return create_private_directory(
        state,
        "repositories",
    )
