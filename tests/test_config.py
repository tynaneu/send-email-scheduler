"""Tests for configuration loading."""

import os
import tempfile

import pytest

from src.config import EmailAccount, SMTPTransport, Scenario, load_config


class TestLoadConfig:
    """Tests for load_config function."""

    def test_load_valid_config(self) -> None:
        """Test loading a valid configuration."""
        config_content = """
target_recipient_address: "recipient@example.com"
scenarios:
  - name: "Scenario_A"
    sheet_id: "SHEET_ID_A"
    initial_delay_seconds: 60
email_accounts:
  me:
    address: "me@example.com"
    password_env_var: "ME_PASS"
    smtp_server: "smtp.example.com"
    smtp_port: 587
timing:
  default_delay_seconds: 5
  batch_size: 10
  pause_after_batch_seconds: 60
google_sheets:
  use_oauth: false
  api_key: "test_key"
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(config_content)
            f.flush()

            try:
                config = load_config(f.name)

                assert config.target_recipient_address == "recipient@example.com"
                assert len(config.scenarios) == 1
                assert config.scenarios[0].name == "Scenario_A"
                assert len(config.email_accounts) == 1
                assert "me" in config.email_accounts
                account = config.email_accounts["me"]
                assert account.transport == SMTPTransport.STARTTLS
                assert config.timing.batch_size == 10
            finally:
                os.unlink(f.name)

    def test_missing_target_recipient(self) -> None:
        """Test error when target_recipient_address is missing."""
        config_content = """
scenarios:
  - name: "Scenario_A"
    sheet_id: "SHEET_ID_A"
email_accounts:
  me:
    address: "me@example.com"
    password_env_var: "ME_PASS"
    smtp_server: "smtp.example.com"
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(config_content)
            f.flush()

            try:
                with pytest.raises(ValueError, match="target_recipient_address"):
                    load_config(f.name)
            finally:
                os.unlink(f.name)

    def test_missing_scenarios(self) -> None:
        """Test error when scenarios list is empty."""
        config_content = """
target_recipient_address: "recipient@example.com"
scenarios: []
email_accounts:
  me:
    address: "me@example.com"
    password_env_var: "ME_PASS"
    smtp_server: "smtp.example.com"
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(config_content)
            f.flush()

            try:
                with pytest.raises(ValueError, match="At least one scenario"):
                    load_config(f.name)
            finally:
                os.unlink(f.name)

    def test_missing_email_accounts(self) -> None:
        """Test error when email_accounts is empty."""
        config_content = """
target_recipient_address: "recipient@example.com"
scenarios:
  - name: "Scenario_A"
    sheet_id: "SHEET_ID_A"
email_accounts: {}
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(config_content)
            f.flush()

            try:
                with pytest.raises(ValueError, match="At least one email account"):
                    load_config(f.name)
            finally:
                os.unlink(f.name)

    def test_file_not_found(self) -> None:
        """Test error when config file does not exist."""
        with pytest.raises(FileNotFoundError):
            load_config("nonexistent.yaml")

    def test_scenario_default_delay(self) -> None:
        """Test that scenario initial_delay_seconds defaults to 0."""
        config_content = """
target_recipient_address: "recipient@example.com"
scenarios:
  - name: "Scenario_A"
    sheet_id: "SHEET_ID_A"
email_accounts:
  me:
    address: "me@example.com"
    password_env_var: "ME_PASS"
    smtp_server: "smtp.example.com"
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(config_content)
            f.flush()

            try:
                config = load_config(f.name)
                assert config.scenarios[0].initial_delay_seconds == 0
            finally:
                os.unlink(f.name)


class TestEmailAccount:
    """Tests for EmailAccount dataclass."""

    def test_email_account_frozen(self) -> None:
        """Test that EmailAccount is frozen (immutable)."""
        account = EmailAccount(
            address="test@example.com",
            password_env_var="TEST_PASS",
            smtp_server="smtp.example.com",
            smtp_port=587,
        )

        with pytest.raises(AttributeError):
            account.address = "new@example.com"


class TestScenario:
    """Tests for Scenario dataclass."""

    def test_scenario_frozen(self) -> None:
        """Test that Scenario is frozen (immutable)."""
        scenario = Scenario(
            name="Test", sheet_id="SHEET_ID", initial_delay_seconds=60
        )

        with pytest.raises(AttributeError):
            scenario.name = "New Name"
