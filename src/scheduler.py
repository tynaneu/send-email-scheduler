"""Scenario scheduling and rate limiting."""

import logging
import time
from dataclasses import dataclass
from typing import Any

from src.config import Config, Scenario
from src.email_dispatcher import EmailDispatcher
from src.sheets import get_conversation_sheet, get_sheets_service

logger = logging.getLogger(__name__)


@dataclass
class BatchCounter:
    """Tracks email sending for batch-based rate limiting."""

    count: int = 0
    batch_size: int = 10
    pause_duration: int = 60

    def increment(self) -> None:
        """Increment counter."""
        self.count += 1

    def should_pause(self) -> bool:
        """Check if batch limit reached.

        Returns:
            True if batch_size reached, False otherwise.
        """
        return self.count >= self.batch_size

    def reset(self) -> None:
        """Reset counter after pause."""
        self.count = 0


class ScenarioScheduler:
    """Manages scenario execution with scheduling and rate limiting."""

    def __init__(self, config: Config):
        """Initialize scheduler.

        Args:
            config: Main configuration.
        """
        self.config = config
        self.dispatcher = EmailDispatcher(config)
        self.batch_counter = BatchCounter(
            batch_size=config.timing.batch_size,
            pause_duration=config.timing.pause_after_batch_seconds,
        )
        self.sheets_service = None

    def initialize(self) -> None:
        """Initialize scheduler (SMTP connections, Google Sheets service)."""
        self.dispatcher.initialize_smtp_connections()
        self.sheets_service = get_sheets_service(self.config.google_sheets)
        logger.info("Scheduler initialized")

    def run(self) -> None:
        """Execute all scenarios with scheduling and rate limiting.

        Raises:
            Exception: If scenario execution fails.
        """
        try:
            self.initialize()

            for scenario in self.config.scenarios:
                self._run_scenario(scenario)

            logger.info("All scenarios completed successfully")
        except Exception as e:
            logger.error(f"Scheduler error: {e}", exc_info=True)
            raise

    def _run_scenario(self, scenario: Scenario) -> None:
        """Execute a single scenario.

        Args:
            scenario: Scenario to execute.
        """
        logger.info(f"Starting scenario: {scenario.name}")

        # Apply initial delay
        if scenario.initial_delay_seconds > 0:
            logger.info(
                f"Waiting {scenario.initial_delay_seconds}s before starting "
                f"{scenario.name}"
            )
            time.sleep(scenario.initial_delay_seconds)

        # Get conversation sheets list
        try:
            sheet_names = self._get_conversation_sheets(scenario.sheet_id)
        except Exception as e:
            logger.error(
                f"Failed to get conversation sheets for {scenario.name}: {e}"
            )
            raise

        # Process each conversation sheet
        for sheet_name in sheet_names:
            self._process_conversation_sheet(scenario, sheet_name)

        logger.info(f"Scenario completed: {scenario.name}")

    def _get_conversation_sheets(self, sheet_id: str) -> list[str]:
        """Get list of conversation sheet names.

        Args:
            sheet_id: Google Sheet ID.

        Returns:
            List of sheet names.

        Raises:
            Exception: If retrieval fails.
        """
        from src.sheets import get_conversation_sheets_list

        try:
            return get_conversation_sheets_list(self.sheets_service, sheet_id)
        except Exception as e:
            logger.error(f"Failed to retrieve conversation sheets from {sheet_id}: {e}")
            raise

    def _process_conversation_sheet(self, scenario: Scenario, sheet_name: str) -> None:
        """Process a single conversation sheet.

        Args:
            scenario: Scenario being executed.
            sheet_name: Name of the conversation sheet.
        """
        logger.info(f"Processing conversation: {sheet_name}")

        # Retrieve conversation steps
        try:
            conversation = get_conversation_sheet(
                self.sheets_service, scenario.sheet_id, sheet_name
            )
        except Exception as e:
            logger.error(f"Failed to retrieve conversation {sheet_name}: {e}")
            raise

        # Send each email step
        for step_index, step in enumerate(conversation.steps, 1):
            self._send_email_step(scenario, sheet_name, step, step_index)

        logger.info(f"Conversation completed: {sheet_name}")

    def _send_email_step(
        self, scenario: Scenario, sheet_name: str, step: Any, step_index: int
    ) -> None:
        """Send a single email step with rate limiting.

        Args:
            scenario: Scenario being executed.
            sheet_name: Name of the conversation sheet.
            step: EmailStep to send.
            step_index: Index of the step in the conversation.
        """
        logger.info(
            f"Sending email step {step_index} from {step.sender_id} "
            f"in {sheet_name}"
        )

        try:
            message_id = self.dispatcher.send_conversation_step(
                conversation_name=sheet_name,
                step=step,
                sender_account_id=step.sender_id,
            )
            logger.debug(f"Email sent with Message-ID: {message_id}")
        except Exception as e:
            logger.error(f"Failed to send email step {step_index}: {e}")
            raise

        # Update batch counter
        self.batch_counter.increment()

        # Check if batch limit reached
        if self.batch_counter.should_pause():
            logger.info(
                f"Batch limit reached ({self.batch_counter.batch_size} emails). "
                f"Pausing for {self.batch_counter.pause_duration}s"
            )
            time.sleep(self.batch_counter.pause_duration)
            self.batch_counter.reset()
        else:
            # Apply default delay between emails
            time.sleep(self.config.timing.default_delay_seconds)
