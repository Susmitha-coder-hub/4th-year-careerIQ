"""
backend/telegram_bot.py
Standalone Zero-Dependency Telegram Polling Runner for CareerFit AI Assistant.

Runs ALL CareerFit modules directly inside Telegram:
  - PDF Resume Upload & ATS Score Breakdown
  - Resume Edit & Improvement (/improve)
  - Job Matching (/match <JD>)
  - Skill Gaps & Course Recommendations (/courses)
  - Placement Readiness Prediction (/readiness)
  - Opportunity Intelligence & Eligibility (/opportunities)
  - 48-Hour Interview Prep Pack (/prep <company>)
  - Recruiter Multi-Resume Ranking (/rank)
  - SQLite Analysis History (/history)

How to run (PowerShell):
    $env:TELEGRAM_BOT_TOKEN="YOUR_BOTFATHER_TOKEN"
    python -u backend/telegram_bot.py
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

# Ensure project root is on sys.path when executed directly
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backend.app.core.database import init_db
from backend.app.services.chat_adapters import (
    build_telegram_send_payload,
    download_telegram_file,
    parse_telegram_update,
    process_universal_message,
    send_telegram_message,
)
from backend.app.services.chatbot_service import save_user_resume
from backend.app.services.pdf_parser import parse_pdf_resume
from backend.app.services.skill_extractor import categorize_skills, extract_skills_from_text


def telegram_api_call(token: str, method: str, params: dict = None) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = json.dumps(params or {}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=35) as resp:
        return json.loads(resp.read().decode("utf-8"))


def handle_pdf_upload(token: str, parsed: dict) -> None:
    chat_id = parsed["chat_id"]
    file_name = parsed["file_name"]
    mime_type = parsed["mime_type"]

    if not file_name.lower().endswith(".pdf") and mime_type != "application/pdf":
        payload = build_telegram_send_payload(
            chat_id=chat_id,
            text="Please upload your resume as a *PDF file* (.pdf) with selectable text.",
            suggestions=["Improve my resume", "Placement readiness", "Suggest courses"],
        )
        send_telegram_message(payload, token=token)
        return

    try:
        file_bytes = download_telegram_file(parsed["file_id"], token=token)
        res = parse_pdf_resume(file_bytes, filename=file_name)
        skills = extract_skills_from_text(res["text"])
        cats = categorize_skills(skills)
        ats = save_user_resume(
            user_id=chat_id,
            filename=file_name,
            text=res["text"],
            skills=skills,
            contact_info=res["contact_info"],
            word_count=res["word_count"],
        )

        contact = res["contact_info"]
        cat_summary = "\n".join([f"• *{k}*: {', '.join(v)}" for k, v in list(cats.items())[:5]]) or "• None detected"
        reply = (
            f"*Resume Analyzed Successfully!*\n"
            f"File: {file_name} ({res['page_count']} page(s), {res['word_count']} words)\n\n"
            f"*ATS-Style Breakdown:*\n"
            f"• Overall ATS Score: *{ats['total_ats']}/100*\n"
            f"• Technical Skills: {ats['skill_score']}/100\n"
            f"• Resume Quality: {ats['quality_score']}/100\n"
            f"• Quantified Impact: {ats['impact_score']}/100\n\n"
            f"*Contact Found:* Email: {'Yes' if contact.get('email') else 'Missing'} | "
            f"GitHub: {'Yes' if contact.get('github') else 'Missing'} | "
            f"LinkedIn: {'Yes' if contact.get('linkedin') else 'Missing'}\n\n"
            f"*Detected Skills ({len(skills)}):*\n{cat_summary}\n\n"
            "Your resume is now loaded! Tap a button below or send `/match <job description>`."
        )
        payload = build_telegram_send_payload(
            chat_id=chat_id,
            text=reply,
            suggestions=["Improve my resume", "Placement readiness", "Suggest courses"],
        )
        send_telegram_message(payload, token=token)
        print(f"[Telegram] Parsed PDF '{file_name}' for chat_id={chat_id} ({len(skills)} skills, ATS {ats['total_ats']})")
    except Exception as exc:
        payload = build_telegram_send_payload(
            chat_id=chat_id,
            text=f"Could not process *{file_name}*: {exc}",
            suggestions=["ATS tips", "Improve my resume"],
        )
        send_telegram_message(payload, token=token)


def run_polling():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("ERROR: TELEGRAM_BOT_TOKEN environment variable is not set.")
        print("In PowerShell, run:")
        print('  $env:TELEGRAM_BOT_TOKEN="123456:ABC-your-token-from-BotFather"')
        print("  python -u backend/telegram_bot.py")
        sys.exit(1)

    init_db()
    print("CareerFit Telegram Bot is live with ALL modules (long-polling mode)...", flush=True)
    offset = 0

    while True:
        try:
            updates_resp = telegram_api_call(
                token,
                "getUpdates",
                {"offset": offset, "timeout": 25},
            )
            for update in updates_resp.get("result", []):
                offset = update["update_id"] + 1
                parsed = parse_telegram_update(update)
                if not parsed:
                    continue

                if parsed["kind"] == "document":
                    handle_pdf_upload(token, parsed)
                    continue

                if parsed["kind"] == "callback_query":
                    cb_id = update["callback_query"].get("id")
                    if cb_id:
                        try:
                            telegram_api_call(token, "answerCallbackQuery", {"callback_query_id": cb_id})
                        except Exception:
                            pass

                result = process_universal_message(
                    channel="telegram",
                    user_id=parsed["chat_id"],
                    message=parsed["text"],
                )
                send_telegram_message(result["platform_payload"], token=token)
                print(f"[Telegram] Replied to chat_id={parsed['chat_id']} | query='{parsed['text'][:40]}'", flush=True)

        except KeyboardInterrupt:
            print("\nStopping CareerFit Telegram Bot.", flush=True)
            break
        except (urllib.error.URLError, TimeoutError) as exc:
            print(f"[Warning] Network issue: {exc}. Retrying in 3s...", flush=True)
            time.sleep(3)
        except Exception as exc:
            print(f"[Error] Unexpected error: {exc}. Retrying in 3s...", flush=True)
            time.sleep(3)


if __name__ == "__main__":
    run_polling()
