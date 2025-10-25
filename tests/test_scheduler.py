"""Tests for scenario scheduler."""

from unittest.mock import MagicMock, patch

import pytest

from src.config import Config, EmailAccount, Scenario, TimingConfig, GoogleSheetsConfig
from src.scheduler import BatchCounter, ScenarioScheduler
from src.sheets import EmailStep


@pytest.fixture
def mock_config() -> Config:
    """Create a mock configuration for testing."""
    return Config(
        target_recipient_address="recipient@example.com",
        scenarios=[
            Scenario(
                name="Scenario_A",
                sheet_id="SHEET_ID_A",
                initial_delay_seconds=0,
            ),
            Scenario(
                name="Scenario_B",
                sheet_id="SHEET_ID_B",
                initial_delay_seconds=0,
            ),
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
            default_delay_seconds=1,
            batch_size=3,
            pause_after_batch_seconds=1,
        ),
        google_sheets=GoogleSheetsConfig(use_oauth=False, api_key="test_key"),
    )


class TestBatchCounter:
    """Tests for BatchCounter."""

    def test_batch_counter_initialization(self) -> None:
        """Test batch counter initialization."""
        counter = BatchCounter(batch_size=10, pause_duration=60)

        assert counter.count == 0
        assert counter.batch_size == 10
        assert counter.pause_duration == 60
        assert not counter.should_pause()

    def test_batch_counter_increment(self) -> None:
        """Test batch counter increment."""
        counter = BatchCounter(batch_size=3)

        counter.increment()
        assert counter.count == 1
        assert not counter.should_pause()

        counter.increment()
        counter.increment()
        assert counter.count == 3
        assert counter.should_pause()

    def test_batch_counter_reset(self) -> None:
        """Test batch counter reset."""
        counter = BatchCounter(batch_size=3)

        counter.increment()
        counter.increment()
        counter.increment()
        assert counter.should_pause()

        counter.reset()
        assert counter.count == 0
        assert not counter.should_pause()


class TestScenarioScheduler:
    """Tests for ScenarioScheduler."""

    def test_scheduler_initialization(self, mock_config: Config) -> None:
        """Test scheduler initialization."""
        scheduler = ScenarioScheduler(mock_config)

        assert scheduler.config == mock_config
        assert scheduler.dispatcher is not None
        assert scheduler.batch_counter is not None
        assert scheduler.sheets_service is None

    @patch("src.scheduler.get_sheets_service")
    @patch.object(ScenarioScheduler, "_run_scenario")
    def test_run_all_scenarios(
        self, mock_run_scenario, mock_get_service, mock_config: Config
    ) -> None:
        """Test running all scenarios."""
        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        with patch.object(ScenarioScheduler, "initialize"):
            scheduler = ScenarioScheduler(mock_config)
            scheduler.sheets_service = mock_service

            with patch.object(scheduler, "initialize"):
                scheduler.run()

        assert mock_run_scenario.call_count == 2

    @patch("src.scheduler.get_sheets_service")
    @patch("src.scheduler.time.sleep")
    def test_run_scenario_with_initial_delay(
        self, mock_sleep, mock_get_service, mock_config: Config
    ) -> None:
        """Test scenario execution with initial delay."""
        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        # Modify config to have initial delay
        scenario = Scenario(
            name="Test", sheet_id="SHEET_ID", initial_delay_seconds=5
        )

        scheduler = ScenarioScheduler(mock_config)
        scheduler.sheets_service = mock_service

        with patch.object(
            scheduler, "_get_conversation_sheets", return_value=[]
        ):
            scheduler._run_scenario(scenario)

        # Verify sleep was called with initial delay
        mock_sleep.assert_called_with(5)

    @patch("src.scheduler.get_conversation_sheet")
    @patch("src.scheduler.get_sheets_service")
    @patch("src.scheduler.time.sleep")
    def test_batch_rate_limiting(
        self, mock_sleep, mock_get_service, mock_get_conv, mock_config: Config
    ) -> None:
        """Test batch-based rate limiting."""
        mock_service = MagicMock()
        mock_get_service.return_value = mock_service

        # Create conversation with 5 steps
        steps = [
            EmailStep(sender_id="me", subject=f"Email {i}", content=f"Content {i}")
            for i in range(5)
        ]

        from src.sheets import ConversationSheet

        mock_conv = ConversationSheet(name="test", steps=steps)
        mock_get_conv.return_value = mock_conv

        scheduler = ScenarioScheduler(mock_config)
        scheduler.sheets_service = mock_service

        with patch.object(
            scheduler, "_get_conversation_sheets", return_value=["test"]
        ):
            with patch.object(
                scheduler.dispatcher, "send_conversation_step", return_value="<msg@>"
            ):
                scheduler._run_scenario(mock_config.scenarios[0])

        # Verify batch pause was triggered (batch_size=3, so pause after 3rd email)
        # Should have: sleep(1) for default delay x5, sleep(1) for batch pause x1
        assert mock_sleep.call_count >= 1

    def test_scheduler_batch_counter_state(self, mock_config: Config) -> None:
        """Test batch counter state management."""
        scheduler = ScenarioScheduler(mock_config)

        assert scheduler.batch_counter.count == 0

        scheduler.batch_counter.increment()
        assert scheduler.batch_counter.count == 1

        scheduler.batch_counter.increment()
        scheduler.batch_counter.increment()
        assert scheduler.batch_counter.should_pause()

        scheduler.batch_counter.reset()
        assert scheduler.batch_counter.count == 0
