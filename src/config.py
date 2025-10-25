"""Configuration loading and validation."""

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import yaml


class SMTPTransport(str, Enum):
    """Supported SMTP transport modes."""

    STARTTLS = "starttls"
    SSL = "ssl"


@dataclass(frozen=True)
class EmailAccount:
    """Email account configuration."""

    address: str
    password_env_var: str
    smtp_server: str
    smtp_port: int
    transport: SMTPTransport = SMTPTransport.STARTTLS


@dataclass(frozen=True)
class Scenario:
    """Scenario configuration."""

    name: str
    sheet_id: str
    initial_delay_seconds: int


@dataclass(frozen=True)
class TimingConfig:
    """Timing and flow control settings."""

    default_delay_seconds: int
    batch_size: int
    pause_after_batch_seconds: int


@dataclass(frozen=True)
class GoogleSheetsConfig:
    """Google Sheets API configuration."""

    use_oauth: bool
    api_key: str | None = None


@dataclass(frozen=True)
class Config:
    """Main configuration."""

    target_recipient_address: str
    scenarios: list[Scenario]
    email_accounts: dict[str, EmailAccount]
    timing: TimingConfig
    google_sheets: GoogleSheetsConfig


def load_config(config_path: str | Path = "config.yaml") -> Config:
    """Load and validate configuration from YAML file.

    Args:
        config_path: Path to config.yaml file.

    Returns:
        Validated Config object.

    Raises:
        FileNotFoundError: If config file does not exist.
        ValueError: If configuration is invalid.
    """
    config_path = Path(config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(config_path) as f:
        data = yaml.safe_load(f)

    if not data:
        raise ValueError("Configuration file is empty")

    # Validate target recipient
    target_recipient = data.get("target_recipient_address")
    if not target_recipient:
        raise ValueError("target_recipient_address is required in config")

    # Load scenarios
    scenarios_data = data.get("scenarios", [])
    if not scenarios_data:
        raise ValueError("At least one scenario is required")

    scenarios = [
        Scenario(
            name=s["name"],
            sheet_id=s["sheet_id"],
            initial_delay_seconds=s.get("initial_delay_seconds", 0),
        )
        for s in scenarios_data
    ]

    # Load email accounts
    accounts_data = data.get("email_accounts", {})
    email_accounts: dict[str, EmailAccount] = {}
    for account_id, account in accounts_data.items():
        transport_value = account.get("transport", SMTPTransport.STARTTLS.value)
        try:
            transport = SMTPTransport(transport_value)
        except ValueError as exc:
            raise ValueError(
                f"Invalid SMTP transport '{transport_value}' for account '{account_id}'. "
                f"Supported values: {[mode.value for mode in SMTPTransport]}"
            ) from exc

        email_accounts[account_id] = EmailAccount(
            address=account["address"],
            password_env_var=account["password_env_var"],
            smtp_server=account["smtp_server"],
            smtp_port=account.get("smtp_port", 587),
            transport=transport,
        )

    if not email_accounts:
        raise ValueError("At least one email account is required")

    # Load timing config
    timing_data = data.get("timing", {})
    timing = TimingConfig(
        default_delay_seconds=timing_data.get("default_delay_seconds", 5),
        batch_size=timing_data.get("batch_size", 10),
        pause_after_batch_seconds=timing_data.get("pause_after_batch_seconds", 60),
    )

    # Load Google Sheets config
    gs_data = data.get("google_sheets", {})
    google_sheets = GoogleSheetsConfig(
        use_oauth=gs_data.get("use_oauth", False),
        api_key=gs_data.get("api_key"),
    )

    return Config(
        target_recipient_address=target_recipient,
        scenarios=scenarios,
        email_accounts=email_accounts,
        timing=timing,
        google_sheets=google_sheets,
    )


def get_account_password(account: EmailAccount) -> str:
    """Retrieve account password from environment variable.

    Args:
        account: EmailAccount configuration.

    Returns:
        Password from environment variable.

    Raises:
        ValueError: If environment variable is not set.
    """
    password = os.getenv(account.password_env_var)
    if not password:
        raise ValueError(
            f"Environment variable '{account.password_env_var}' is not set"
        )
    return password
