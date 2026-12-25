"""
backend/app/services/chat_adapters.py
Platform-Independent Chat Adapters (Point 17)

Normalizes incoming messages from any chat platform (Telegram, WhatsApp via
Meta Cloud API or Twilio, Discord, Mobile App, Web Chat) into the CareerFit
Universal Chat format, invokes the single AI Core (`handle_chat_query`), and
formats replies back into each platform's native schema.

Architecture:
  Telegram / WhatsApp / Discord / Web / Mobile
        -> Channel Adapter (this module)
        -> Universal Chat API (/api/chat/universal)
        -> CareerFit AI Core (chatbot_service.handle_chat_query)
"""

import json
import re
import urllib.request
import urllib.error
from html import escape
from typing import Any, Dict, List, Optional

from backend.app.core.config import settings
from backend.app.models.schemas import ChatMessageRequest, ChatMessageResponse
from backend.app.services.chatbot_service import handle_chat_query


def format_text_for_channel(text: str, channel: str) -> str:
    """
    Adapts Markdown styling from the AI Core into the target platform's syntax.
    """
    ch = (channel or "web").lower()

    if ch == "whatsapp":
        # WhatsApp uses single asterisks *bold* instead of **bold**
        text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)
        return text

    if ch == "telegram":
        # Telegram Markdown supports *bold* and _italic_
        text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)
        return text

    if ch == "plain":
        text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
        text = re.sub(r"\*(.+?)\*", r"\1", text)
        return text

    # web / discord keep standard Markdown
    return text


def process_universal_message(
    channel: str,
    user_id: str,
    message: str,
    context_skills: Optional[List[str]] = None,
    context_cgpa: Optional[float] = None,
    context_target_job: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Single universal entry point used by every chat channel adapter.
    Calls the CareerFit AI Core and returns both normalized and channel-formatted payloads.
    """
    ch = (channel or "web").lower().strip()
    req = ChatMessageRequest(
        message=message,
        context_skills=context_skills or [],
        context_cgpa=context_cgpa,
        context_target_job=context_target_job,
    )
    ai_response: ChatMessageResponse = handle_chat_query(req, user_id=user_id)
    formatted_reply = format_text_for_channel(ai_response.reply, ch)

    platform_payload: Dict[str, Any] = {}
    if ch == "telegram":
        platform_payload = build_telegram_send_payload(
            chat_id=user_id,
            text=formatted_reply,
            suggestions=ai_response.suggestions,
        )
    elif ch == "whatsapp":
        platform_payload = build_whatsapp_text_payload(
            to_number=user_id,
            text=formatted_reply,
            suggestions=ai_response.suggestions,
        )
    elif ch == "discord":
        platform_payload = {
            "content": formatted_reply,
            "allowed_mentions": {"parse": []},
        }

    return {
        "channel": ch,
        "user_id": str(user_id),
        "reply": ai_response.reply,
        "formatted_reply": formatted_reply,
        "suggestions": ai_response.suggestions,
        "platform_payload": platform_payload,
    }


# ---------------------------------------------------------------------------
# Telegram Bot API Adapter
# ---------------------------------------------------------------------------

def parse_telegram_update(update: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Extracts chat_id and text (or uploaded document info) from a Telegram Bot API Update object.
    Supports text messages, inline button callback queries, and PDF resume uploads.
    """
    if "callback_query" in update:
        cb = update["callback_query"]
        msg = cb.get("message") or {}
        chat_id = str((msg.get("chat") or {}).get("id", ""))
        text = str(cb.get("data", "")).strip()
        if chat_id and text:
            return {"chat_id": chat_id, "text": text, "kind": "callback_query"}

    msg = update.get("message") or update.get("edited_message")
    if msg:
        chat_id = str((msg.get("chat") or {}).get("id", ""))
        doc = msg.get("document")
        if chat_id and doc:
            return {
                "chat_id": chat_id,
                "kind": "document",
                "file_id": str(doc.get("file_id", "")),
                "file_name": str(doc.get("file_name", "resume.pdf")),
                "mime_type": str(doc.get("mime_type", "")),
                "caption": str(msg.get("caption", "")).strip(),
                "text": str(msg.get("caption", "")).strip(),
            }
        text = str(msg.get("text", "")).strip()
        if chat_id and text:
            return {"chat_id": chat_id, "text": text, "kind": "message"}

    return None


def build_telegram_send_payload(
    chat_id: str,
    text: str,
    suggestions: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Builds a Telegram Bot API `sendMessage` request body with inline suggestion buttons.
    """
    payload: Dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "Markdown",
    }
    if suggestions:
        keyboard = [
            [{"text": s, "callback_data": s[:60]}]
            for s in suggestions[:3]
        ]
        payload["reply_markup"] = {"inline_keyboard": keyboard}
    return payload


def download_telegram_file(file_id: str, token: Optional[str] = None) -> bytes:
    """
    Downloads an uploaded file (e.g., PDF resume) from Telegram Bot API servers.
    """
    bot_token = token or settings.TELEGRAM_BOT_TOKEN
    if not bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN not configured")

    meta_url = f"https://api.telegram.org/bot{bot_token}/getFile?file_id={file_id}"
    with urllib.request.urlopen(meta_url, timeout=15) as resp:
        meta = json.loads(resp.read().decode("utf-8"))
    if not meta.get("ok"):
        raise ValueError(f"Telegram getFile failed: {meta}")

    file_path = meta["result"]["file_path"]
    dl_url = f"https://api.telegram.org/file/bot{bot_token}/{file_path}"
    with urllib.request.urlopen(dl_url, timeout=30) as resp:
        return resp.read()


def send_telegram_message(payload: Dict[str, Any], token: Optional[str] = None) -> Dict[str, Any]:
    """
    Sends a formatted message payload using the Telegram Bot API if a token is configured.
    If Telegram rejects Markdown due to special characters, automatically retries as plain text.
    """
    bot_token = token or settings.TELEGRAM_BOT_TOKEN
    if not bot_token:
        return {"sent": False, "reason": "TELEGRAM_BOT_TOKEN not configured"}

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    safe_payload = dict(payload)
    # Telegram enforces a 4096-character limit per message
    if len(safe_payload.get("text", "")) > 4000:
        safe_payload["text"] = safe_payload["text"][:3990] + "\n..."

    def _post(body: Dict[str, Any]) -> Dict[str, Any]:
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return {"sent": True, "status": resp.status, "response": json.loads(resp.read().decode("utf-8"))}

    try:
        return _post(safe_payload)
    except urllib.error.HTTPError as exc:
        if exc.code == 400 and "parse_mode" in safe_payload:
            # Fallback without Markdown so a reply is never silently dropped
            plain_payload = {k: v for k, v in safe_payload.items() if k != "parse_mode"}
            try:
                return _post(plain_payload)
            except Exception as retry_exc:
                return {"sent": False, "reason": str(retry_exc)}
        return {"sent": False, "reason": str(exc)}
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {"sent": False, "reason": str(exc)}


# ---------------------------------------------------------------------------
# WhatsApp Adapter (Meta Cloud API + Twilio)
# ---------------------------------------------------------------------------

def parse_meta_whatsapp_webhook(body: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """
    Extracts sender phone number and text from a Meta WhatsApp Cloud API webhook JSON.
    """
    try:
        entries = body.get("entry") or []
        for entry in entries:
            for change in entry.get("changes") or []:
                value = change.get("value") or {}
                messages = value.get("messages") or []
                for msg in messages:
                    sender = str(msg.get("from", ""))
                    if msg.get("type") == "text":
                        text = str((msg.get("text") or {}).get("body", "")).strip()
                        if sender and text:
                            return {"from": sender, "text": text}
    except Exception:
        return None
    return None


def build_whatsapp_text_payload(
    to_number: str,
    text: str,
    suggestions: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Builds a Meta WhatsApp Cloud API text message payload.
    Appends quick-reply suggestions as numbered choices for easy mobile replies.
    """
    full_text = text
    if suggestions:
        hints = "\n".join([f"{i + 1}. {s}" for i, s in enumerate(suggestions[:3])])
        full_text = f"{text}\n\n_Quick questions you can ask:_\n{hints}"

    return {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text",
        "text": {"preview_url": False, "body": full_text},
    }


def build_twilio_twiml_reply(text: str, suggestions: Optional[List[str]] = None) -> str:
    """
    Builds a valid TwiML XML response for Twilio WhatsApp Sandbox webhooks.
    """
    full_text = text
    if suggestions:
        hints = "\n".join([f"• {s}" for s in suggestions[:3]])
        full_text = f"{text}\n\nTry asking:\n{hints}"

    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<Response><Message>{escape(full_text)}</Message></Response>"
    )


def send_meta_whatsapp_message(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Dispatches a reply via Meta WhatsApp Cloud API when credentials are configured.
    """
    if not settings.WHATSAPP_ACCESS_TOKEN or not settings.WHATSAPP_PHONE_NUMBER_ID:
        return {"sent": False, "reason": "WhatsApp Cloud API credentials not configured"}

    url = f"https://graph.facebook.com/v20.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return {"sent": True, "status": resp.status, "response": json.loads(resp.read().decode("utf-8"))}
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {"sent": False, "reason": str(exc)}
