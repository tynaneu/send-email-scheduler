"""Integration tests for email conversation simulator."""

import os
import tempfile
from unittest.mock import patch

import pytest

from src.config import load_config
from src.scheduler import ScenarioScheduler
from src.sheets import ConversationSheet, EmailStep


@pytest.fixture
def temp_config_file() -> str:
    """Create a temporary config file for testing."""
    config_content = """
target_recipient_address: "recipient@example.com"
scenarios:
  - name: "Test_Scenario"
    sheet_id: "SHEET_ID_TEST"
    initial_delay_seconds: 0
email_accounts:
  me:
    address: "me@example.com"
    password_env_var: "TEST_ME_PASS"
    smtp_server: "smtp.example.com"
    smtp_port: 587
  client_1:
    address: "client1@example.com"
    password_env_var: "TEST_CLIENT1_PASS"
    smtp_server: "smtp.client.com"
    smtp_port: 587
timing:
  default_delay_seconds: 0
  batch_size: 2
  pause_after_batch_seconds: 0
google_sheets:
  use_oauth: false
  api_key: "test_key"
"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(config_content)
        f.flush()
        yield f.name

    os.unlink(f.name)


class TestIntegration:
    """Integration tests for the email simulator."""

    def test_full_scenario_execution(self, temp_config_file: str) -> None:
        """Test complete scenario execution from config to email sending."""
        # Set environment variables
        os.environ["TEST_ME_PASS"] = "password123"
        os.environ["TEST_CLIENT1_PASS"] = "password456"

        try:
            config = load_config(temp_config_file)

            # Create mock conversation data
            steps = [
                EmailStep(sender_id="me", subject="Initial", content="Hello"),
                EmailStep(sender_id="client_1", subject="Re: Initial", content="Hi"),
                EmailStep(sender_id="me", subject="Re: Initial", content="Thanks"),
            ]

            scheduler = ScenarioScheduler(config)

            with patch("src.email_dispatcher.send_email") as mock_send:
                mock_send.side_effect = [
                    "<msg1@example.com>",
                    "<msg2@example.com>",
                    "<msg3@example.com>",
                ]

                with patch.object(scheduler, "_get_conversation_sheets", return_value=["test_conv"]):
                    with patch.object(scheduler, "_process_conversation_sheet") as mock_process:
                        def process_side_effect(scenario, sheet_name):
                            # Simulate processing by calling _send_email_step for each step
                            for step in steps:
                                scheduler._send_email_step(scenario, sheet_name, step, 1)

                        mock_process.side_effect = process_side_effect
                        scheduler.run()

            # Verify all emails were sent
            assert mock_send.call_count == 3

            # Verify threading headers
            calls = mock_send.call_args_list

            # First email: no threading
            assert calls[0][1]["in_reply_to"] is None
            assert calls[0][1]["references"] is None

            # Second email: reply to first
            assert calls[1][1]["in_reply_to"] == "<msg1@example.com>"
            assert calls[1][1]["references"] == "<msg1@example.com>"

            # Third email: reply chain
            assert calls[2][1]["in_reply_to"] == "<msg2@example.com>"
            assert (
                calls[2][1]["references"]
                == "<msg1@example.com> <msg2@example.com>"
            )

        finally:
            # Clean up environment
            os.environ.pop("TEST_ME_PASS", None)
            os.environ.pop("TEST_CLIENT1_PASS", None)

    def test_multiple_scenarios_execution(self, temp_config_file: str) -> None:
        """Test execution of multiple scenarios."""
        # Create config with multiple scenarios
        config_content = """
target_recipient_address: "recipient@example.com"
scenarios:
  - name: "Scenario_1"
    sheet_id: "SHEET_1"
    initial_delay_seconds: 0
  - name: "Scenario_2"
    sheet_id: "SHEET_2"
    initial_delay_seconds: 0
email_accounts:
  me:
    address: "me@example.com"
    password_env_var: "TEST_ME_PASS"
    smtp_server: "smtp.example.com"
    smtp_port: 587
timing:
  default_delay_seconds: 0
  batch_size: 10
  pause_after_batch_seconds: 0
google_sheets:
  use_oauth: false
  api_key: "test_key"
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(config_content)
            f.flush()
            config_file = f.name

        os.environ["TEST_ME_PASS"] = "password123"

        try:
            config = load_config(config_file)
            scheduler = ScenarioScheduler(config)

            step = EmailStep(sender_id="me", subject="Test", content="Content")

            with patch("src.email_dispatcher.send_email") as mock_send:
                mock_send.return_value = "<msg@example.com>"

                with patch.object(scheduler, "_get_conversation_sheets", return_value=["conv"]):
                    with patch.object(scheduler, "_process_conversation_sheet") as mock_process:
                        def process_side_effect(scenario, sheet_name):
                            scheduler._send_email_step(scenario, sheet_name, step, 1)

                        mock_process.side_effect = process_side_effect
                        scheduler.run()

            # Should send 2 emails (1 per scenario)
            assert mock_send.call_count == 2

        finally:
            os.unlink(config_file)
            os.environ.pop("TEST_ME_PASS", None)

    def test_batch_rate_limiting_integration(self, temp_config_file: str) -> None:
        """Test batch rate limiting across multiple emails."""
        os.environ["TEST_ME_PASS"] = "password123"
        os.environ["TEST_CLIENT1_PASS"] = "password456"

        try:
            config = load_config(temp_config_file)

            # Create 5 email steps (batch_size=2)
            steps = [
                EmailStep(sender_id="me", subject=f"Email {i}", content=f"Content {i}")
                for i in range(5)
            ]

            scheduler = ScenarioScheduler(config)

            with patch("src.email_dispatcher.send_email") as mock_send:
                mock_send.return_value = "<msg@example.com>"

                with patch.object(scheduler, "_get_conversation_sheets", return_value=["test_conv"]):
                    with patch.object(scheduler, "_process_conversation_sheet") as mock_process:
                        def process_side_effect(scenario, sheet_name):
                            for step in steps:
                                scheduler._send_email_step(scenario, sheet_name, step, 1)

                        mock_process.side_effect = process_side_effect

                        with patch("src.scheduler.time.sleep") as mock_sleep:
                            scheduler.run()

            # Verify all emails sent
            assert mock_send.call_count == 5

            # Verify batch pause was called (5 emails / batch_size 2 = 2 pauses)
            assert mock_sleep.call_count >= 2

        finally:
            os.environ.pop("TEST_ME_PASS", None)
            os.environ.pop("TEST_CLIENT1_PASS", None)

    def test_error_handling_missing_env_var(self, temp_config_file: str) -> None:
        """Test error handling when environment variable is missing."""
        config = load_config(temp_config_file)
        scheduler = ScenarioScheduler(config)

        with patch("src.sheets.get_sheets_service"):
            with patch(
                "src.sheets.get_conversation_sheets_list", return_value=["conv"]
            ):
                with patch(
                    "src.sheets.get_conversation_sheet",
                    return_value=ConversationSheet(
                        name="conv",
                        steps=[
                            EmailStep(
                                sender_id="me", subject="Test", content="Content"
                            )
                        ],
                    ),
                ):
                    with pytest.raises(ValueError, match="not set"):
                        scheduler.run()

    def test_error_handling_invalid_sender(self, temp_config_file: str) -> None:
        """Test error handling when sender account doesn't exist."""
        os.environ["TEST_ME_PASS"] = "password123"
        os.environ["TEST_CLIENT1_PASS"] = "password456"

        try:
            config = load_config(temp_config_file)
            scheduler = ScenarioScheduler(config)

            # Create step with invalid sender
            step = EmailStep(
                sender_id="invalid_sender",
                subject="Test",
                content="Content",
            )

            with patch.object(scheduler, "_get_conversation_sheets", return_value=["test_conv"]):
                with patch.object(scheduler, "_process_conversation_sheet") as mock_process:
                    def process_side_effect(scenario, sheet_name):
                        scheduler._send_email_step(scenario, sheet_name, step, 1)

                    mock_process.side_effect = process_side_effect

                    with pytest.raises(ValueError, match="SMTP connection"):
                        scheduler.run()

        finally:
            os.environ.pop("TEST_ME_PASS", None)
            os.environ.pop("TEST_CLIENT1_PASS", None)
