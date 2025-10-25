"""Tests for the main module utilities."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.main import _load_env_file, _resolve_config_path


@pytest.fixture
def temp_project_dir(tmp_path: Path) -> Path:
    """Create a temporary project directory with src/ structure."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    return src_dir


def test_load_env_file_sets_variables(temp_project_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure `_load_env_file` sets variables defined in .env when unset."""
    env_path = temp_project_dir.parent / ".env"
    env_path.write_text("FOO=bar\n", encoding="utf-8")

    monkeypatch.delenv("FOO", raising=False)

    _load_env_file(temp_project_dir)

    assert os.environ["FOO"] == "bar"


def test_load_env_file_preserves_existing_variables(
    temp_project_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Existing environment variables should not be overwritten by .env entries."""
    env_path = temp_project_dir.parent / ".env"
    env_path.write_text("FOO=new\nBAR=baz\n", encoding="utf-8")

    monkeypatch.setenv("FOO", "existing")
    monkeypatch.delenv("BAR", raising=False)

    _load_env_file(temp_project_dir)

    assert os.environ["FOO"] == "existing"
    assert os.environ["BAR"] == "baz"


def test_resolve_config_path_points_to_project_root(temp_project_dir: Path) -> None:
    """`_resolve_config_path` should locate config.yaml at project root."""
    config_path = temp_project_dir.parent / "config.yaml"
    config_path.write_text("placeholder", encoding="utf-8")

    resolved = _resolve_config_path(temp_project_dir)

    assert resolved == config_path.resolve()


def test_resolve_config_path_returns_absolute_when_missing(temp_project_dir: Path) -> None:
    """Even if config.yaml is absent, the resolved path should be absolute."""
    expected = (temp_project_dir.parent / "config.yaml").resolve()

    resolved = _resolve_config_path(temp_project_dir)

    assert resolved == expected
