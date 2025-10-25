# Email Conversation Simulator (Scheduled)

A robust Python script to automate the simulation of email conversations targeted at a single recipient. The script reads multi-step conversation flows from scheduled Google Sheets, authenticates dynamically using environment variables, and ensures proper email threading and rate control.

## Features

- **Multi-Scenario Support**: Process multiple conversation scenarios from different Google Sheets
- **Email Threading**: Proper Message-ID and In-Reply-To header management for email threading
- **Rate Limiting**: Batch-based throttling to prevent SMTP rate limits
- **Scenario Scheduling**: Initial delays before each scenario starts
- **Secure Configuration**: Environment variable-based authentication
- **State Management**: Per-conversation Message-ID tracking

## Project Structure

```
send-emails-scheduler/
├── src/
│   ├── __init__.py
│   ├── config.py           # Configuration loading and validation
│   ├── auth.py             # Authentication and SMTP setup
│   ├── sheets.py           # Google Sheets data retrieval
│   ├── email_dispatcher.py # Email sending and threading logic
│   ├── scheduler.py        # Scenario scheduling and rate limiting
│   └── main.py             # Main entry point
├── tests/
│   ├── __init__.py
│   ├── test_config.py
│   ├── test_auth.py
│   ├── test_email_dispatcher.py
│   └── test_scheduler.py
├── config.yaml             # Configuration template
├── .env.example            # Environment variables template
├── requirements.txt        # Python dependencies
└── README.md              # This file
```

## Installation

1. Clone the repository
2. Create a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Configure environment variables:
   ```bash
   cp .env.example .env
   # Edit .env with your credentials
   ```
5. Configure scenarios:
   ```bash
   cp config.yaml.example config.yaml
   # Edit config.yaml with your Google Sheets IDs and settings
   ```

## Usage

```bash
python -m src.main
```

## Configuration

See `config.yaml` for detailed configuration options including:
- Target recipient email address
- Scenario definitions with Google Sheets IDs and initial delays
- Email account credentials (via environment variables)
- Timing and flow control settings

## Development

Run tests:
```bash
pytest -q
```

Run with coverage:
```bash
pytest --cov=src --cov-report=term-missing
```

Check code quality:
```bash
ruff check src tests
mypy src
```
