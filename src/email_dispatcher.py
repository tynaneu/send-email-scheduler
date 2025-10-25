"""Email sending and threading logic."""

from dataclasses import dataclass, field
from typing import Optional

from src.auth import SMTPConnection, send_email
from src.config import Config
from src.sheets import EmailStep


@dataclass
class ThreadContext:
    """Manages Message-ID context for a single conversation thread."""

    conversation_name: str
    last_message_id: Optional[str] = None
    references_chain: list[str] = field(default_factory=list)

    def record_sent_email(self, message_id: str) -> None:
        """Record a sent email in the thread context.

        Args:
            message_id: Message-ID of the sent email.
        """
        self.references_chain.append(message_id)
        self.last_message_id = message_id

    def get_in_reply_to(self) -> Optional[str]:
        """Get In-Reply-To header value.

        Returns:
            Message-ID of the previous email, or None if first email.
        """
        return self.last_message_id

    def get_references(self) -> Optional[str]:
        """Get References header value.

        Returns:
            Space-separated chain of Message-IDs, or None if first email.
        """
        if not self.references_chain:
            return None
        return " ".join(self.references_chain)


class EmailDispatcher:
    """Manages email sending with threading support."""

    def __init__(self, config: Config):
        """Initialize dispatcher.

        Args:
            config: Main configuration.
        """
        self.config = config
        self.smtp_connections: dict[str, SMTPConnection] = {}
        self.thread_contexts: dict[str, ThreadContext] = {}

    def initialize_smtp_connections(self) -> None:
        """Initialize SMTP connections for all configured accounts.

        Raises:
            ValueError: If account password environment variable not set.
        """
        from src.auth import create_smtp_connection

        for account_id, account in self.config.email_accounts.items():
            self.smtp_connections[account_id] = create_smtp_connection(account)

    def send_conversation_step(
        self,
        conversation_name: str,
        step: EmailStep,
        sender_account_id: str,
    ) -> str:
        """Send a single email step in a conversation.

        Args:
            conversation_name: Name of the conversation/sheet.
            step: Email step to send.
            sender_account_id: ID of the sender account (key in email_accounts).

        Returns:
            Message-ID of the sent email.

        Raises:
            ValueError: If sender account not found or not initialized.
            smtplib.SMTPException: If email sending fails.
        """
        if sender_account_id not in self.smtp_connections:
            raise ValueError(f"SMTP connection not initialized for {sender_account_id}")

        # Get or create thread context
        if conversation_name not in self.thread_contexts:
            self.thread_contexts[conversation_name] = ThreadContext(
                conversation_name=conversation_name
            )

        thread_ctx = self.thread_contexts[conversation_name]

        # Get threading headers
        in_reply_to = thread_ctx.get_in_reply_to()
        references = thread_ctx.get_references()

        # Send email
        smtp_conn = self.smtp_connections[sender_account_id]
        message_id = send_email(
            smtp_conn=smtp_conn,
            to_address=self.config.target_recipient_address,
            subject=step.subject,
            body=step.content,
            in_reply_to=in_reply_to,
            references=references,
            attachments=step.attachments,
        )

        # Record in thread context
        thread_ctx.record_sent_email(message_id)

        return message_id

    def get_thread_context(self, conversation_name: str) -> Optional[ThreadContext]:
        """Get thread context for a conversation.

        Args:
            conversation_name: Name of the conversation.

        Returns:
            ThreadContext if exists, None otherwise.
        """
        return self.thread_contexts.get(conversation_name)
