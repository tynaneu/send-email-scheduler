"""Main entry point for the email conversation simulator."""

import logging
import sys
from pathlib import Path

from src.config import load_config
from src.scheduler import ScenarioScheduler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> int:
    """Main entry point.

    Returns:
        Exit code (0 for success, 1 for failure).
    """
    try:
        # Load configuration
        config_path = Path("config.yaml")
        if not config_path.exists():
            logger.error(
                f"Configuration file not found: {config_path}. "
                "Please create config.yaml from config.yaml.example"
            )
            return 1

        logger.info("Loading configuration...")
        config = load_config(config_path)
        logger.info(f"Loaded {len(config.scenarios)} scenario(s)")

        # Create and run scheduler
        logger.info("Initializing scheduler...")
        scheduler = ScenarioScheduler(config)

        logger.info("Starting email simulation...")
        scheduler.run()

        logger.info("Email simulation completed successfully")
        return 0

    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
