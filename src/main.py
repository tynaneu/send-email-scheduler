"""Main entry point for the email conversation simulator."""

import logging
import os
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


def _load_env_file(base_dir: Path) -> None:
    """Load environment variables from a .env file if present."""
    env_path = (base_dir.parent / ".env").resolve()
    if not env_path.exists():
        logger.debug("No .env file found at %s", env_path)
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            logger.warning("Skipping malformed .env line: %s", stripped)
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            logger.warning("Skipping .env entry with empty key: %s", stripped)
            continue
        if key not in os.environ:
            os.environ[key] = value
        else:
            logger.debug("Environment variable %s already set; keeping existing value", key)


def _resolve_config_path(base_dir: Path) -> Path:
    """Return the absolute path to the config.yaml located at project root."""
    return (base_dir.parent / "config.yaml").resolve()


def main() -> int:
    """Main entry point.

    Returns:
        Exit code (0 for success, 1 for failure).
    """
    try:
        # Load configuration relative to this file for stability
        module_dir = Path(__file__).resolve().parent
        _load_env_file(module_dir)
        config_path = _resolve_config_path(module_dir)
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
