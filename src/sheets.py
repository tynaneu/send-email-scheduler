"""Google Sheets data retrieval."""

from dataclasses import dataclass
from typing import Any, Optional

from google.oauth2.service_account import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from src.config import GoogleSheetsConfig


@dataclass(frozen=True)
class EmailStep:
    """Single email step in a conversation."""

    sender_id: str
    subject: str
    content: str
    attachments: Optional[list[str]] = None


@dataclass(frozen=True)
class ConversationSheet:
    """Conversation sheet metadata."""

    name: str
    steps: list[EmailStep]


def get_sheets_service(config: GoogleSheetsConfig) -> Any:
    """Get Google Sheets API service.

    Args:
        config: Google Sheets configuration.

    Returns:
        Google Sheets API service.

    Raises:
        ValueError: If configuration is invalid.
    """
    if config.use_oauth:
        return _get_oauth_service()
    else:
        if not config.api_key:
            raise ValueError("API key is required when use_oauth is False")
        return build("sheets", "v4", developerKey=config.api_key)


def _get_oauth_service() -> Any:
    """Get Google Sheets service using OAuth.

    Returns:
        Google Sheets API service.
    """
    import os

    credentials_path = os.getenv("GOOGLE_SHEETS_CREDENTIALS_JSON")
    if not credentials_path:
        raise ValueError(
            "GOOGLE_SHEETS_CREDENTIALS_JSON environment variable not set"
        )

    SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]

    creds: Any = None
    if os.path.exists("token.json"):
        from google.auth.transport.requests import Request

        creds = Credentials.from_authorized_user_file("token.json", SCOPES)  # type: ignore[attr-defined]

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())  # type: ignore[no-untyped-call]
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                credentials_path, SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open("token.json", "w") as token:
            token.write(creds.to_json())

    return build("sheets", "v4", credentials=creds)


def get_conversation_sheet(
    service: Any, sheet_id: str, sheet_name: str
) -> ConversationSheet:
    """Retrieve conversation sheet data from Google Sheets.

    Args:
        service: Google Sheets API service.
        sheet_id: Google Sheet ID.
        sheet_name: Name of the sheet tab.

    Returns:
        ConversationSheet with all email steps.

    Raises:
        Exception: If API call fails.
    """
    range_name = f"'{sheet_name}'!A:F"

    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=sheet_id, range=range_name)
        .execute()
    )

    values = result.get("values", [])
    if not values:
        raise ValueError(f"No data found in sheet '{sheet_name}'")

    # Skip header row
    steps = []
    for row in values[1:]:
        if len(row) < 3:
            continue

        sender_id = row[0].strip()
        subject = row[1].strip()
        content = row[2].strip()
        # task_extractor_note = row[3] if len(row) > 3 else ""  # Excluded
        attachments_str = row[4].strip() if len(row) > 4 else ""

        attachments = (
            [f.strip() for f in attachments_str.split(",") if f.strip()]
            if attachments_str
            else None
        )

        steps.append(
            EmailStep(
                sender_id=sender_id,
                subject=subject,
                content=content,
                attachments=attachments,
            )
        )

    return ConversationSheet(name=sheet_name, steps=steps)


def get_conversation_sheets_list(service: Any, sheet_id: str) -> list[str]:
    """Get list of conversation sheet names from the 'Seznam' tab.

    Args:
        service: Google Sheets API service.
        sheet_id: Google Sheet ID.

    Returns:
        List of sheet names to process.

    Raises:
        Exception: If API call fails.
    """
    range_name = "Seznam!A:B"

    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=sheet_id, range=range_name)
        .execute()
    )

    values = result.get("values", [])
    if not values:
        raise ValueError("No data found in Conversations sheet")

    # Skip header row and extract non-empty sheet names
    sheet_names: list[str] = []
    for row in values[1:]:
        if not row:
            continue
        name = row[0].strip()
        if name:
            sheet_names.append(name)

    return sheet_names
