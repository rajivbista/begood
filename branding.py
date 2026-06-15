from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import TypedDict


GYM_NAME = "Rajiv Bista Fitness"
GYM_TAGLINE = "Build strength, stay consistent, and train with confidence."
GYM_SUBTITLE = "Premium member management and branded fitness communication."
GYM_PROMO_ITEMS = (
    "Goal-focused training for fat loss, muscle gain, strength, yoga, and cardio.",
    "Supportive coaching environment for consistency and long-term progress.",
    "Flexible renewals and member care designed for daily gym operations."
)
GYM_CALL_TO_ACTION = "Ask the front desk about renewal offers, transformation plans, and personal guidance."
GYM_PROMO_NOTE = "Every session is one step closer to a stronger, healthier version of you."


class ConfirmationPackContent(TypedDict):
    title: str
    badge: str
    member_name: str
    goal: str
    expiry_date: str
    phone: str
    headline: str
    member_facts: list[tuple[str, str]]
    promo_items: tuple[str, ...]


@dataclass
class ConfirmationPack:
    title: str
    member_name: str
    action: str
    created_at: str

    def to_state(self) -> dict[str, str]:
        return asdict(self)


def _format_date(value: str) -> str:
    try:
        return datetime.fromisoformat(value).strftime("%d %b %Y")
    except ValueError:
        return value or "-"


def _slugify(value: str) -> str:
    import re

    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or "member"


def _build_pack_content(member: dict[str, str], *, action: str) -> ConfirmationPackContent:
    member_name = (member.get("PreferredName") or member.get("Name") or "Member").strip()
    title = "Welcome to Rajiv Bista Fitness" if action == "new" else "Membership Renewed"
    badge = "New Member Pack" if action == "new" else "Renewal Confirmation"
    goal = (member.get("Goal") or "General Fitness").strip()
    expiry_date = _format_date(member.get("ExpiryDate", ""))
    phone = (member.get("Phone") or "").strip()

    member_facts = [
        ("Member", member_name),
        ("Goal", goal),
        ("Active Until", expiry_date),
        ("Mobile", phone),
    ]

    headline = (
        f"{member_name}, your fitness journey starts now. Your membership is active and your training momentum begins here."
        if action == "new"
        else f"{member_name}, your plan has been renewed successfully. Keep showing up, keep training, and keep building results."
    )

    return {
        "title": title,
        "badge": badge,
        "member_name": member_name,
        "goal": goal,
        "expiry_date": expiry_date,
        "phone": phone,
        "headline": headline,
        "member_facts": member_facts,
        "promo_items": GYM_PROMO_ITEMS,
    }


def create_confirmation_pack(member: dict[str, str], *, action: str) -> ConfirmationPack:
    member_name = (member.get("PreferredName") or member.get("Name") or "Member").strip()
    content = _build_pack_content(member, action=action)
    return ConfirmationPack(
        title=content["title"],
        member_name=member_name,
        action=action,
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )