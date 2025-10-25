"""Authentication and SMTP setup."""

import smtplib
import ssl
from dataclasses import dataclass
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formatdate
from typing import Optional

from src.config import EmailAccount, SMTPTransport, get_account_password


@dataclass(frozen=True)
class SMTPConnection:
    """SMTP connection configuration."""

    server: str
    port: int
    address: str
    password: str
    transport: SMTPTransport


def create_smtp_connection(account: EmailAccount) -> SMTPConnection:
    """Create SMTP connection configuration from account.

    Args:
        account: EmailAccount configuration.

    Returns:
        SMTPConnection with credentials.

    Raises:
        ValueError: If password environment variable is not set.
    """
    password = get_account_password(account)
    return SMTPConnection(
        server=account.smtp_server,
        port=account.smtp_port,
        address=account.address,
        password=password,
        transport=account.transport,
    )


def send_email(
    smtp_conn: SMTPConnection,
    to_address: str,
    subject: str,
    body: str,
    in_reply_to: Optional[str] = None,
    references: Optional[str] = None,
    attachments: Optional[list[str]] = None,
) -> str:
    """Send email and return Message-ID.

    Args:
        smtp_conn: SMTP connection configuration.
        to_address: Recipient email address.
        subject: Email subject.
        body: Email body (plain text).
        in_reply_to: Message-ID of the email being replied to.
        references: References header chain.
        attachments: List of file paths to attach.

    Returns:
        Message-ID of the sent email.

    Raises:
        smtplib.SMTPException: If email sending fails.
        FileNotFoundError: If attachment file not found.
    """
    msg = MIMEMultipart("alternative")
    msg["From"] = smtp_conn.address
    msg["To"] = to_address
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)

    # Add threading headers
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = references

    # Generate Message-ID if not present
    import socket
    import time

    message_id = f"<{int(time.time())}.{id(msg)}@{socket.getfqdn()}>"
    msg["Message-ID"] = message_id

    # Attach body
    msg.attach(MIMEText(body, "plain"))

    # Attach files if provided
    if attachments:
        for file_path in attachments:
            _attach_file(msg, file_path)

    context = ssl.create_default_context()

    if smtp_conn.transport == SMTPTransport.SSL:
        with smtplib.SMTP_SSL(
            smtp_conn.server, smtp_conn.port, context=context
        ) as server:
            server.login(smtp_conn.address, smtp_conn.password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_conn.server, smtp_conn.port) as server:
            server.starttls(context=context)
            server.login(smtp_conn.address, smtp_conn.password)
            server.send_message(msg)

    return message_id


def _attach_file(msg: MIMEMultipart, file_path: str) -> None:
    """Attach file to email message.

    Args:
        msg: Email message.
        file_path: Path to file to attach.

    Raises:
        FileNotFoundError: If file not found.
    """
    from pathlib import Path

    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Attachment file not found: {file_path}")

    with open(path, "rb") as attachment:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(attachment.read())

    from email import encoders

    encoders.encode_base64(part)
    part.add_header("Content-Disposition", f"attachment; filename= {path.name}")
    msg.attach(part)
