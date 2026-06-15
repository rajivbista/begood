from __future__ import annotations

import argparse
import os
import time
from datetime import date, timedelta
from typing import Callable

from branding import ConfirmationPack, GYM_NAME, create_confirmation_pack
from database import (
    fetch_expiring_members,
    get_setting,
    init_database,
    mark_reminder_sent,
    add_notification_log,
)


def generate_ai_message(prompt: str) -> tuple[str, str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip() or get_setting("gemini_api_key", "").strip()
    if not api_key:
        return "", "Gemini API key not found"

    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")
        response = model.generate_content(prompt)
        text = getattr(response, "text", "").strip()
        if text:
            return text, "Gemini AI"
        return "", "Gemini returned empty text"
    except Exception as error:
        return "", f"Gemini error: {error}"

    return "", "Gemini unavailable"


def build_message(member: dict[str, str]) -> tuple[str, str]:
    preferred_name = member.get("PreferredName") or member["Name"]

    ai_message, source = generate_ai_message(
        "Write one short, motivating WhatsApp reminder for a gym member. "
        f"Name: {preferred_name}. Goal: {member['Goal']}. "
        f"Membership expiry date: {member['ExpiryDate']}. "
        "Keep it professional, warm, personal, and encouraging. "
        "Do not use hashtags. Keep it to 2 short sentences."
    )
    if ai_message:
        return ai_message, source

    return (
        f"Hi {preferred_name}, just a quick reminder that your gym membership "
        f"expires on {member['ExpiryDate']}. "
        f"Let's keep you moving toward your {member['Goal'].lower()} goal. "
        "Reply if you'd like to renew."
    ), f"Template fallback ({source})"


def send_whatsapp_message(phone: str, message: str) -> None:
    try:
        import pywhatkit as kit
    except Exception as error:
        raise RuntimeError(
            "WhatsApp sending is unavailable. Make sure the project dependencies are installed "
            "and the machine has internet access before sending messages."
        ) from error

    # Load dynamic values from DB
    load_delay_str = get_setting("whatsapp_load_delay", "5").strip()
    post_send_delay_str = get_setting("whatsapp_post_send_delay", "3").strip()
    auto_close_str = get_setting("whatsapp_auto_close", "True").strip()

    try:
        load_delay = int(load_delay_str)
    except ValueError:
        load_delay = 5

    try:
        post_send_delay = int(post_send_delay_str)
    except ValueError:
        post_send_delay = 3

    auto_close = auto_close_str.lower() == "true"

    try:
        kit.sendwhatmsg_instantly(
            phone,
            message,
            wait_time=load_delay,
            tab_close=auto_close,
            close_time=post_send_delay,
        )
    except Exception as error:
        raise RuntimeError(f"WhatsApp Web could not send the message: {error}") from error


def build_membership_confirmation_message(
    member: dict[str, str],
    *,
    action: str,
) -> tuple[str, str]:
    preferred_name = member.get("PreferredName") or member["Name"]
    gym_name = get_setting("gym_display_name", "").strip() or GYM_NAME

    if action == "new":
        ai_message, source = generate_ai_message(
            "Write a short, motivating WhatsApp welcome message for a new gym member. "
            f"Gym name: {gym_name}. Member name: {preferred_name}. "
            f"Goal: {member['Goal']}. Membership expiry date: {member['ExpiryDate']}. "
            "Make it warm, motivating, and professional. Keep it to 2 short sentences."
        )
        if ai_message:
            return ai_message, source

        return (
            f"Hi {preferred_name}, welcome to {gym_name}. "
            f"Your membership is active until {member['ExpiryDate']}. "
            f"We're excited to support your {member['Goal'].lower()} goal. "
            "See you at the gym."
        ), f"Template fallback ({source})"

    ai_message, source = generate_ai_message(
        "Write a short, motivating WhatsApp renewal confirmation for a gym member. "
        f"Gym name: {gym_name}. Member name: {preferred_name}. "
        f"Goal: {member['Goal']}. Renewed until: {member['ExpiryDate']}. "
        "Make it warm, motivating, and professional. Keep it to 2 short sentences."
    )
    if ai_message:
        return ai_message, source

    return (
        f"Hi {preferred_name}, your membership at {gym_name} has been renewed successfully "
        f"until {member['ExpiryDate']}. "
        f"Let's keep progressing toward your {member['Goal'].lower()} goal. "
        "See you in your next session."
    ), f"Template fallback ({source})"


def prepare_membership_confirmation(
    member: dict[str, str],
    *,
    action: str,
) -> tuple[ConfirmationPack, str, str]:
    pack = create_confirmation_pack(member, action=action)
    message, source = build_membership_confirmation_message(member, action=action)
    return pack, message, source


def send_membership_confirmation(
    member: dict[str, str],
    *,
    action: str,
    sender: Callable[[str, str], None] = send_whatsapp_message,
) -> tuple[ConfirmationPack, str]:
    pack, message, source = prepare_membership_confirmation(member, action=action)
    try:
        sender(member["Phone"], message)
        add_notification_log(
            member_name=member["Name"],
            phone=member["Phone"],
            goal=member["Goal"],
            expiry_date=member["ExpiryDate"],
            message=message,
            status="Sent",
        )
    except Exception as e:
        add_notification_log(
            member_name=member["Name"],
            phone=member["Phone"],
            goal=member["Goal"],
            expiry_date=member["ExpiryDate"],
            message=message,
            status=f"Failed: {e}",
        )
        raise e
    return pack, source


def daily_reminder_task(
    *,
    days_before: int | None = None,
    send_messages: bool = False,
    sleep_seconds: int | None = None,
    sender: Callable[[str, str], None] = send_whatsapp_message,
) -> list[str]:
    init_database()
    
    if days_before is None:
        db_days = get_setting("gym_alert_days_threshold", "3").strip()
        try:
            days_before = int(db_days)
        except ValueError:
            days_before = 3

    if sleep_seconds is None:
        db_sleep = get_setting("whatsapp_post_send_delay", "3").strip()
        try:
            sleep_seconds = int(db_sleep)
        except ValueError:
            sleep_seconds = 3

    target_date = (date.today() + timedelta(days=days_before)).isoformat()
    expiring_members = fetch_expiring_members(target_date)

    logs = [f"Scanning for members expiring on {target_date}..."]

    if not expiring_members:
        logs.append("No members found for this reminder window.")
        return logs

    for member in expiring_members:
        message, source = build_message(member)
        logs.append(f"Prepared reminder for {member['Name']} ({member['Phone']}) using {source}.")

        if send_messages:
            try:
                sender(member["Phone"], message)
                mark_reminder_sent(member["ID"])
                add_notification_log(
                    member_name=member["Name"],
                    phone=member["Phone"],
                    goal=member["Goal"],
                    expiry_date=member["ExpiryDate"],
                    message=message,
                    status="Sent",
                )
                logs.append(f"Sent WhatsApp reminder to {member['Name']}.")
                time.sleep(sleep_seconds)
            except Exception as error:
                add_notification_log(
                    member_name=member["Name"],
                    phone=member["Phone"],
                    goal=member["Goal"],
                    expiry_date=member["ExpiryDate"],
                    message=message,
                    status=f"Failed: {error}",
                )
                logs.append(f"Failed to send reminder to {member['Name']}: {error}")
        else:
            logs.append(f"Preview: {message}")

    return logs


def main() -> None:
    parser = argparse.ArgumentParser(description="Run gym membership reminders.")
    parser.add_argument(
        "--send",
        action="store_true",
        help="Actually send WhatsApp messages instead of showing previews.",
    )
    parser.add_argument(
        "--days-before",
        type=int,
        default=3,
        help="How many days before expiry to target.",
    )
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=5,
        help="Delay between WhatsApp sends when sending real messages.",
    )
    args = parser.parse_args()

    for line in daily_reminder_task(
        days_before=args.days_before,
        send_messages=args.send,
        sleep_seconds=args.interval_seconds,
    ):
        print(line)


if __name__ == "__main__":
    main()
