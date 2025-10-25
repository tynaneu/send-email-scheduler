"""Tests for Google Sheets helpers."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import src.sheets as sheets
from src.sheets import (
    ConversationSheet,
    get_conversation_sheet,
    get_conversation_sheets_list,
    get_sheets_service,
)


class DummyValues:
    def __init__(self, response: dict[str, Any]) -> None:
        self._response = response

    def get(self, *, spreadsheetId: str, range: str) -> SimpleNamespace:  # type: ignore[override]
        return SimpleNamespace(execute=lambda: self._response)


class DummySpreadsheets:
    def __init__(self, response: dict[str, Any]) -> None:
        self._response = response

    def values(self) -> DummyValues:
        return DummyValues(self._response)


class DummyService:
    def __init__(self, response: dict[str, Any]) -> None:
        self._response = response

    def spreadsheets(self) -> DummySpreadsheets:
        return DummySpreadsheets(self._response)


def test_get_sheets_service_with_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_build(service: str, version: str, *, developerKey: str) -> str:
        captured.update({"service": service, "version": version, "developerKey": developerKey})
        return "built"

    monkeypatch.setattr(sheets, "build", fake_build)

    config = SimpleNamespace(use_oauth=False, api_key="abc123")

    result = get_sheets_service(config)

    assert result == "built"
    assert captured == {"service": "sheets", "version": "v4", "developerKey": "abc123"}


def test_get_sheets_service_missing_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    config = SimpleNamespace(use_oauth=False, api_key="")

    with pytest.raises(ValueError, match="API key is required"):
        get_sheets_service(config)


def test_get_sheets_service_oauth_flow(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    credentials_json = tmp_path / "creds.json"
    credentials_json.write_text("{}", encoding="utf-8")

    fake_creds_file = tmp_path / "token.json"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GOOGLE_SHEETS_CREDENTIALS_JSON", str(credentials_json))
    monkeypatch.setattr(os.path, "exists", lambda path: False)

    class FakeFlow:
        def run_local_server(self, port: int) -> SimpleNamespace:
            return SimpleNamespace(to_json=lambda: "token-data")

    monkeypatch.setattr(
        sheets.InstalledAppFlow,
        "from_client_secrets_file",
        lambda *args, **kwargs: FakeFlow(),
    )

    captured: dict[str, Any] = {}

    def fake_build(service: str, version: str, *, credentials: Any) -> str:
        captured.update({"service": service, "version": version, "credentials": credentials})
        return "oauth-service"

    monkeypatch.setattr(sheets, "build", fake_build)

    config = SimpleNamespace(use_oauth=True, api_key=None)

    result = get_sheets_service(config)

    assert result == "oauth-service"
    assert fake_creds_file.exists()
    assert captured["credentials"].to_json() == "token-data"


def test_get_sheets_service_oauth_missing_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_SHEETS_CREDENTIALS_JSON", raising=False)

    with pytest.raises(ValueError, match="GOOGLE_SHEETS_CREDENTIALS_JSON"):
        sheets._get_oauth_service()


def test_get_conversation_sheet_parses_rows() -> None:
    response = {
        "values": [
            ["Sender", "Subject", "Body", "Note", "file1.txt, file2.pdf"],
            ["me", "Hello", "Hi there", "", " file1.txt , file2.pdf "],
            ["client", "Re: Hello", "Reply", "", ""],
        ]
    }
    service = DummyService(response)

    conversation = get_conversation_sheet(service, "sheet-id", "sheet-name")

    assert isinstance(conversation, ConversationSheet)
    assert conversation.name == "sheet-name"
    assert [step.sender_id for step in conversation.steps] == ["me", "client"]
    assert conversation.steps[0].attachments == ["file1.txt", "file2.pdf"]
    assert conversation.steps[1].attachments is None


def test_get_conversation_sheet_no_data_raises() -> None:
    service = DummyService({"values": []})

    with pytest.raises(ValueError, match="No data found"):
        get_conversation_sheet(service, "sheet-id", "sheet-name")


def test_get_conversation_sheets_list_returns_names() -> None:
    response = {
        "values": [
            ["Name"],
            [" Scenario_A "],
            ["Scenario_B"],
            [""],
        ]
    }
    service = DummyService(response)

    sheet_names = get_conversation_sheets_list(service, "sheet-id")

    assert sheet_names == ["Scenario_A", "Scenario_B"]


def test_get_conversation_sheets_list_no_data_raises() -> None:
    service = DummyService({"values": []})

    with pytest.raises(ValueError, match="No data found"):
        get_conversation_sheets_list(service, "sheet-id")
