"""Tests for the authentication and SMTP helpers."""

from __future__ import annotations

import socket
import ssl
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.auth import _attach_file, create_smtp_connection, send_email
from src.config import EmailAccount, SMTPTransport


class DummySMTP:
    """Fake SMTP client used to capture interactions."""

    def __init__(self, server: str, port: int) -> None:
        self.server = server
        self.port = port
        self.started_tls = False
        self.tls_context: ssl.SSLContext | None = None
        self.login_args: tuple[str, str] | None = None
        self.sent_messages: list = []

    def __enter__(self) -> "DummySMTP":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        return None

    def starttls(self, *, context: ssl.SSLContext | None = None) -> None:
        self.started_tls = True
        self.tls_context = context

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
    assert conn.transport == SMTPTransport.STARTTLS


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
    assert isinstance(dummy_smtp.tls_context, ssl.SSLContext)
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


def test_send_email_uses_smtp_ssl_when_requested(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    account = EmailAccount(
        address="sender@example.com",
        password_env_var="SSL_PASS",
        smtp_server="smtp.example.com",
        smtp_port=465,
        transport=SMTPTransport.SSL,
    )
    monkeypatch.setenv("SSL_PASS", "secret")

    sent: dict[str, object] = {}

    class DummySMTPSSL:
        def __init__(self, server: str, port: int, *, context: ssl.SSLContext) -> None:
            sent.update({"server": server, "port": port, "context": context})

        def __enter__(self) -> "DummySMTPSSL":
            return self

        def __exit__(self, exc_type, exc_val, exc_tb) -> None:
            return None

        def login(self, address: str, password: str) -> None:
            sent.update({"login": (address, password)})

        def send_message(self, msg) -> None:  # type: ignore[no-untyped-def]
            sent.update({"message": msg})

    monkeypatch.setattr("smtplib.SMTP_SSL", DummySMTPSSL)
    monkeypatch.setattr(time, "time", lambda: 999)
    monkeypatch.setattr(socket, "getfqdn", lambda: "example.com")

    conn = create_smtp_connection(account)

    message_id = send_email(
        conn,
        to_address="recipient@example.com",
        subject="Subject",
        body="Body",
    )

    assert message_id.startswith("<999.")
    assert sent["server"] == "smtp.example.com"
    assert sent["port"] == 465
    assert isinstance(sent["context"], ssl.SSLContext)
    assert sent["login"] == ("sender@example.com", "secret")
    assert "message" in sent
