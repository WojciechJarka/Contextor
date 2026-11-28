
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from contextor.core.windows_user_profile import (
    WindowsUserProfileError,
    current_windows_user_profile,
)


_ENVIRONMENT_OVERRIDES = (
    "CONTEXTOR_STATE_DIR",
    "CONTEXTOR_REGISTRY_DIR",
    "APPDATA",
    "LOCALAPPDATA",
    "USERPROFILE",
    "HOME",
    "HOMEDRIVE",
    "HOMEPATH",
    "XDG_CONFIG_HOME",
)


_WINDOWS_ONLY = pytest.mark.skipif(
    os.name != "nt",
    reason="Requires native Windows profile API",
)


def test_non_windows_fails_closed(monkeypatch):
    from contextor.core import windows_user_profile

    monkeypatch.setattr(
        windows_user_profile.os,
        "name",
        "posix",
    )

    with pytest.raises(
        WindowsUserProfileError,
        match="requires Windows",
    ):
        current_windows_user_profile()


@_WINDOWS_ONLY
def test_returns_existing_absolute_directory():
    profile = current_windows_user_profile()

    assert isinstance(profile, Path)
    assert profile.is_absolute()
    assert profile.is_dir()


@_WINDOWS_ONLY
def test_repeated_resolution_returns_same_profile():
    first = current_windows_user_profile()
    second = current_windows_user_profile()

    assert first == second


@_WINDOWS_ONLY
@pytest.mark.parametrize(
    "variable",
    _ENVIRONMENT_OVERRIDES,
)
def test_independent_of_environment_override(
    tmp_path,
    monkeypatch,
    variable,
):
    expected = current_windows_user_profile()

    override = tmp_path / variable.lower()

    monkeypatch.setenv(
        variable,
        str(override),
    )

    assert current_windows_user_profile() == expected
    assert not override.exists()


def _read_child_profile(environment):
    program = """
import json

from contextor.core.windows_private_directory import (
    _current_token_user_sid,
)
from contextor.core.windows_user_profile import (
    current_windows_user_profile,
)

print(json.dumps({
    "sid": _current_token_user_sid(),
    "profile": str(current_windows_user_profile()),
}))
"""

    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            program,
        ],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )

    return json.loads(completed.stdout)


@_WINDOWS_ONLY
def test_cross_process_profile_independent_of_environment(
    tmp_path,
):
    from contextor.core.windows_private_directory import (
        _current_token_user_sid,
    )

    expected_sid = _current_token_user_sid()
    expected_profile = current_windows_user_profile()

    environment = os.environ.copy()

    overrides = {
        variable: str(
            tmp_path / variable.lower()
        )
        for variable in _ENVIRONMENT_OVERRIDES
    }

    environment.update(overrides)

    result = _read_child_profile(environment)

    assert result["sid"] == expected_sid

    assert Path(
        result["profile"]
    ) == expected_profile

    assert all(
        not Path(value).exists()
        for value in overrides.values()
    )

