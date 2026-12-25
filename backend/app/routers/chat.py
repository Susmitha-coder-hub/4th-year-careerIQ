"""
backend/app/routers/chat.py
Router for CareerFit AI Assistant Chatbot & Platform Adapters (Milestone 2 - Points 16 & 17)

Supports:
- POST /api/chat/message           -> Direct web chat endpoint
- POST /api/chat/universal         -> Platform-independent Universal Chat API
- GET  /api/chat/channels          -> List connected chat platforms & webhook status
- POST /api/chat/webhook/telegram  -> Telegram Bot API webhook
- GET  /api/chat/webhook/whatsapp  -> Meta WhatsApp Cloud API verification challenge
- POST /api/chat/webhook/whatsapp  -> WhatsApp webhook (auto-detects Meta JSON or Twilio form)
- POST /api/chat/webhook/discord   -> Discord / generic webhook
"""

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, Response

from backend.app.core.config import settings
from backend.app.models.schemas import (
    ChatMessageRequest,
    ChatMessageResponse,
    UniversalChatRequest,
    UniversalChatResponse,
)
from backend.app.services.chat_adapters import (
    build_twilio_twiml_reply,
    parse_meta_whatsapp_webhook,
    parse_telegram_update,
    process_universal_message,
    send_meta_whatsapp_message,
    send_telegram_message,
)
from backend.app.services.chatbot_service import handle_chat_query

router = APIRouter(prefix="/chat", tags=["AI Assistant"])


@router.post("/message", response_model=ChatMessageResponse)
def send_chat_message(req: ChatMessageRequest):
    """
    Direct Web Chat endpoint for interactive AI career guidance.
    """
    try:
        return handle_chat_query(req)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process message: {str(e)}")


@router.get("/channels")
def list_chat_channels():
    """
    Lists all supported chat platform adapters and their configuration status.
    """
    return {
        "architecture": "Platform -> Adapter -> /api/chat/universal -> CareerFit AI Core",
        "channels": [
            {
                "id": "web",
                "name": "Web Chat (CareerFit UI)",
                "endpoint": "/api/chat/message",
                "status": "active",
                "mode": "Built-in",
            },
            {
                "id": "telegram",
                "name": "Telegram Bot",
                "endpoint": "/api/chat/webhook/telegram",
                "status": "configured" if settings.TELEGRAM_BOT_TOKEN else "ready_for_token",
                "mode": "Webhook or Polling (backend/telegram_bot.py)",
                "env_var": "TELEGRAM_BOT_TOKEN",
            },
            {
                "id": "whatsapp",
                "name": "WhatsApp (Meta Cloud API / Twilio)",
                "endpoint": "/api/chat/webhook/whatsapp",
                "status": (
                    "configured"
                    if (settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)
                    else "ready_for_token"
                ),
                "mode": "Webhook (supports Meta JSON & Twilio TwiML)",
                "env_var": "WHATSAPP_ACCESS_TOKEN",
            },
            {
                "id": "discord",
                "name": "Discord / Slack / Mobile App",
                "endpoint": "/api/chat/webhook/discord",
                "status": "active",
                "mode": "Universal JSON Webhook",
            },
        ],
    }


@router.post("/universal", response_model=UniversalChatResponse)
def universal_chat_endpoint(req: UniversalChatRequest):
    """
    Platform-independent Universal Chat API.
    Any adapter (Telegram, WhatsApp, Discord, Mobile, CLI) can post a normalized message here.
    """
    try:
        return process_universal_message(
            channel=req.channel,
            user_id=req.user_id,
            message=req.message,
            context_skills=req.context_skills,
            context_cgpa=req.context_cgpa,
            context_target_job=req.context_target_job,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Universal chat error: {str(e)}")


@router.post("/webhook/telegram")
async def telegram_webhook(request: Request):
    """
    Telegram Bot API webhook endpoint.
    Accepts Telegram Update JSON, routes through the Universal Chat API,
    sends a real reply if TELEGRAM_BOT_TOKEN is set, and returns the formatted payload.
    """
    try:
        update = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload for Telegram webhook.")

    parsed = parse_telegram_update(update)
    if not parsed:
        return {"ok": True, "ignored": True, "reason": "No text message or callback query found."}

    result = process_universal_message(
        channel="telegram",
        user_id=parsed["chat_id"],
        message=parsed["text"],
    )
    delivery = send_telegram_message(result["platform_payload"])

    return {
        "ok": True,
        "delivery": delivery,
        "telegram_payload": result["platform_payload"],
        "reply": result["formatted_reply"],
    }


@router.get("/webhook/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
):
    """
    Meta WhatsApp Cloud API webhook verification handshake (GET).
    """
    if hub_mode == "subscribe" and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN:
        return PlainTextResponse(content=hub_challenge, status_code=200)
    raise HTTPException(status_code=403, detail="WhatsApp webhook verification failed.")


@router.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request):
    """
    Unified WhatsApp webhook endpoint.
    Automatically detects:
    1. Twilio WhatsApp Sandbox (`application/x-www-form-urlencoded`) -> returns TwiML XML
    2. Meta WhatsApp Cloud API (`application/json`) -> dispatches via Graph API if token set
    """
    content_type = request.headers.get("content-type", "").lower()

    # Case 1: Twilio WhatsApp Sandbox form webhook
    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        body_text = str(form.get("Body", "")).strip()
        sender = str(form.get("From", "whatsapp_user"))
        if not body_text:
            return Response(content=build_twilio_twiml_reply("Please send a text question."), media_type="application/xml")

        result = process_universal_message(
            channel="whatsapp",
            user_id=sender,
            message=body_text,
        )
        twiml = build_twilio_twiml_reply(result["formatted_reply"], result["suggestions"])
        return Response(content=twiml, media_type="application/xml")

    # Case 2: Meta WhatsApp Cloud API JSON webhook
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload for WhatsApp webhook.")

    parsed = parse_meta_whatsapp_webhook(body)
    if not parsed:
        return {"ok": True, "ignored": True, "reason": "No incoming text message found."}

    result = process_universal_message(
        channel="whatsapp",
        user_id=parsed["from"],
        message=parsed["text"],
    )
    delivery = send_meta_whatsapp_message(result["platform_payload"])

    return {
        "ok": True,
        "delivery": delivery,
        "whatsapp_payload": result["platform_payload"],
        "reply": result["formatted_reply"],
    }


@router.post("/webhook/discord")
async def discord_webhook(request: Request):
    """
    Discord / generic webhook adapter endpoint.
    Expects JSON with `content` or `message` and optional `author`/`user_id`.
    """
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload for Discord webhook.")

    message = str(body.get("content") or body.get("message") or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="Missing 'content' or 'message' field.")

    author = body.get("author") or {}
    user_id = str(
        body.get("user_id")
        or (author.get("id") if isinstance(author, dict) else author)
        or "discord_user"
    )

    result = process_universal_message(
        channel="discord",
        user_id=user_id,
        message=message,
    )
    return {
        "ok": True,
        "channel": "discord",
        "content": result["formatted_reply"],
        "suggestions": result["suggestions"],
        "platform_payload": result["platform_payload"],
    }
