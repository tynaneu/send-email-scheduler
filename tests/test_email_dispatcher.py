"""Tests for email dispatcher."""

from unittest.mock import MagicMock, patch

import pytest

from src.config import Config, EmailAccount, Scenario, TimingConfig, GoogleSheetsConfig
from src.email_dispatcher import EmailDispatcher, ThreadContext
from src.sheets import EmailStep


@pytest.fixture
def mock_config() -> Config:
    """Create a mock configuration for testing."""
    return Config(
        target_recipient_address="recipient@example.com",
        scenarios=[
            Scenario(
                name="Test", sheet_id="SHEET_ID", initial_delay_seconds=0
            )
        ],
        email_accounts={
            "me": EmailAccount(
                address="me@example.com",
                password_env_var="ME_PASS",
                smtp_server="smtp.example.com",
                smtp_port=587,
            )
        },
        timing=TimingConfig(
            default_delay_seconds=5, batch_size=10, pause_after_batch_seconds=60
        ),
        google_sheets=GoogleSheetsConfig(use_oauth=False, api_key="test_key"),
    )


class TestThreadContext:
    """Tests for ThreadContext."""

    def test_thread_context_first_email(self) -> None:
        """Test thread context for first email (no In-Reply-To)."""
        ctx = ThreadContext(conversation_name="test")

        assert ctx.get_in_reply_to() is None
        assert ctx.get_references() is None

    def test_thread_context_subsequent_emails(self) -> None:
        """Test thread context for subsequent emails."""
        ctx = ThreadContext(conversation_name="test")

        # Record first email
        ctx.record_sent_email("<msg1@example.com>")
        assert ctx.get_in_reply_to() == "<msg1@example.com>"
        assert ctx.get_references() == "<msg1@example.com>"

        # Record second email
        ctx.record_sent_email("<msg2@example.com>")
        assert ctx.get_in_reply_to() == "<msg2@example.com>"
        assert ctx.get_references() == "<msg1@example.com> <msg2@example.com>"

    def test_thread_context_references_chain(self) -> None:
        """Test that references chain is maintained correctly."""
        ctx = ThreadContext(conversation_name="test")

        message_ids = ["<msg1@example.com>", "<msg2@example.com>", "<msg3@example.com>"]
        for msg_id in message_ids:
            ctx.record_sent_email(msg_id)

        expected_refs = " ".join(message_ids)
        assert ctx.get_references() == expected_refs


class TestEmailDispatcher:
    """Tests for EmailDispatcher."""

    def test_dispatcher_initialization(self, mock_config: Config) -> None:
        """Test dispatcher initialization."""
        dispatcher = EmailDispatcher(mock_config)

        assert dispatcher.config == mock_config
        assert len(dispatcher.smtp_connections) == 0
        assert len(dispatcher.thread_contexts) == 0

    @patch("src.auth.create_smtp_connection")
    def test_initialize_smtp_connections(
        self, mock_create_conn, mock_config: Config
    ) -> None:
        """Test SMTP connection initialization."""
        mock_smtp = MagicMock()
        mock_create_conn.return_value = mock_smtp

        dispatcher = EmailDispatcher(mock_config)
        dispatcher.initialize_smtp_connections()

        assert "me" in dispatcher.smtp_connections
        mock_create_conn.assert_called_once()

    @patch("src.email_dispatcher.send_email")
    def test_send_conversation_step_first_email(
        self, mock_send, mock_config: Config
    ) -> None:
        """Test sending first email in a conversation."""
        mock_send.return_value = "<msg1@example.com>"

        dispatcher = EmailDispatcher(mock_config)
        dispatcher.smtp_connections["me"] = MagicMock()

        step = EmailStep(
            sender_id="me",
            subject="Test Subject",
            content="Test content",
        )

        message_id = dispatcher.send_conversation_step(
            conversation_name="test_conv",
            step=step,
            sender_account_id="me",
        )

        assert message_id == "<msg1@example.com>"
        mock_send.assert_called_once()

        # Verify first email has no In-Reply-To
        call_kwargs = mock_send.call_args[1]
        assert call_kwargs["in_reply_to"] is None
        assert call_kwargs["references"] is None

    @patch("src.email_dispatcher.send_email")
    def test_send_conversation_step_threading(
        self, mock_send, mock_config: Config
    ) -> None:
        """Test email threading with multiple emails."""
        mock_send.side_effect = [
            "<msg1@example.com>",
            "<msg2@example.com>",
        ]

        dispatcher = EmailDispatcher(mock_config)
        dispatcher.smtp_connections["me"] = MagicMock()

        # Send first email
        step1 = EmailStep(
            sender_id="me",
            subject="First",
            content="Content 1",
        )
        dispatcher.send_conversation_step("test_conv", step1, "me")

        # Send second email
        step2 = EmailStep(
            sender_id="me",
            subject="Re: First",
            content="Content 2",
        )
        dispatcher.send_conversation_step("test_conv", step2, "me")

        # Verify threading headers on second email
        second_call_kwargs = mock_send.call_args_list[1][1]
        assert second_call_kwargs["in_reply_to"] == "<msg1@example.com>"
        assert second_call_kwargs["references"] == "<msg1@example.com>"

    def test_get_thread_context(self, mock_config: Config) -> None:
        """Test retrieving thread context."""
        dispatcher = EmailDispatcher(mock_config)
        dispatcher.smtp_connections["me"] = MagicMock()

        # Context doesn't exist yet
        assert dispatcher.get_thread_context("nonexistent") is None

        # Create context by sending email
        with patch("src.email_dispatcher.send_email", return_value="<msg1@example.com>"):
            step = EmailStep(sender_id="me", subject="Test", content="Content")
            dispatcher.send_conversation_step("test_conv", step, "me")

        # Now context exists
        ctx = dispatcher.get_thread_context("test_conv")
        assert ctx is not None
        assert ctx.conversation_name == "test_conv"

    def test_send_conversation_step_invalid_account(
        self, mock_config: Config
    ) -> None:
        """Test error when sender account not initialized."""
        dispatcher = EmailDispatcher(mock_config)

        step = EmailStep(sender_id="me", subject="Test", content="Content")

        with pytest.raises(ValueError, match="SMTP connection not initialized"):
            dispatcher.send_conversation_step("test_conv", step, "me")
