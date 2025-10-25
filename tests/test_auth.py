"""Tests for the authentication and SMTP helpers."""

from __future__ import annotations

import socket
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.auth import _attach_file, create_smtp_connection, send_email
from src.config import EmailAccount


class DummySMTP:
    """Fake SMTP client used to capture interactions."""

    def __init__(self, server: str, port: int) -> None:
        self.server = server
        self.port = port
        self.started_tls = False
        self.login_args: tuple[str, str] | None = None
        self.sent_messages: list = []

    def __enter__(self) -> "DummySMTP":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        return None

    def starttls(self) -> None:
        self.started_tls = True

    def login(self, address: str, password: str) -> None:
        self.login_args = (address, password)

    def send_message(self, msg) -> None:  # type: ignore[no-untyped-def]
        self.sent_messages.append(msg)


@pytest.fixture
def smtp_account(monkeypatch: pytest.MonkeyPatch) -> EmailAccount:
    """Provide an `EmailAccount` with environment-based password."""
    monkeypatch.setenv("TEST_PASSWORD", "secret")
    return EmailAccount(
        address="sender@example.com",
        password_env_var="TEST_PASSWORD",
        smtp_server="smtp.example.com",
        smtp_port=587,
    )


def test_create_smtp_connection_reads_password(smtp_account: EmailAccount) -> None:
    conn = create_smtp_connection(smtp_account)

    assert conn.password == "secret"
    assert conn.server == "smtp.example.com"
    assert conn.port == 587
    assert conn.address == "sender@example.com"


def test_send_email_sends_message_with_threading_headers(
    monkeypatch: pytest.MonkeyPatch, smtp_account: EmailAccount, tmp_path: Path
) -> None:
    dummy_smtp = DummySMTP("smtp.example.com", 587)
    monkeypatch.setenv("TEST_PASSWORD", "secret")
    monkeypatch.setattr("smtplib.SMTP", lambda *args, **kwargs: dummy_smtp, raising=False)
    monkeypatch.setattr(time, "time", lambda: 12345)
    monkeypatch.setattr(socket, "getfqdn", lambda: "example.com")

    conn = create_smtp_connection(smtp_account)
    attachment_path = tmp_path / "note.txt"
    attachment_path.write_text("hello", encoding="utf-8")

    message_id = send_email(
        conn,
        to_address="recipient@example.com",
        subject="Subject",
        body="Body",
        in_reply_to="<parent@example.com>",
        references="<root@example.com>",
        attachments=[str(attachment_path)],
    )

    assert message_id == "<12345." + str(id(dummy_smtp.sent_messages[0])) + "@example.com>"
    assert dummy_smtp.started_tls is True
    assert dummy_smtp.login_args == ("sender@example.com", "secret")
    assert dummy_smtp.sent_messages[0]["In-Reply-To"] == "<parent@example.com>"
    assert dummy_smtp.sent_messages[0]["References"] == "<root@example.com>"


def test_attach_file_raises_when_missing(tmp_path: Path) -> None:
    msg = MagicMock()
    missing = tmp_path / "missing.txt"

    with pytest.raises(FileNotFoundError, match="Attachment file not found"):
        _attach_file(msg, str(missing))


def test_attach_file_adds_part(tmp_path: Path) -> None:
    msg = SimpleNamespace(attach=MagicMock())
    file_path = tmp_path / "doc.txt"
    file_path.write_text("content", encoding="utf-8")

    _attach_file(msg, str(file_path))

    assert msg.attach.called is True
