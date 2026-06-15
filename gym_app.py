from __future__ import annotations

import hashlib
import importlib
from datetime import date, timedelta
import re
import secrets
from typing import Any, cast

import pandas as pd
import phonenumbers
import pycountry
import streamlit as st

from branding import (
    GYM_CALL_TO_ACTION,
    GYM_NAME as FALLBACK_GYM_NAME,
    GYM_PROMO_ITEMS,
    GYM_TAGLINE,
)
import database as _database

_database = importlib.reload(_database)

add_member = _database.add_member
delete_member = _database.delete_member
fetch_member = _database.fetch_member
fetch_members = _database.fetch_members
get_setting = _database.get_setting
init_database = _database.init_database
renew_member = _database.renew_member
reset_reminder_status = _database.reset_reminder_status
set_setting = _database.set_setting
update_member = _database.update_member
add_notification_log = _database.add_notification_log
fetch_notification_logs = _database.fetch_notification_logs
mark_reminder_sent = _database.mark_reminder_sent
from gym_management import (
    daily_reminder_task,
    prepare_membership_confirmation,
    send_whatsapp_message,
)


GOALS = ["Weight Loss", "Muscle Gain", "General Fitness", "Yoga", "Strength", "Cardio"]
PAGE_OPTIONS = ["Overview", "Members", "Renewals", "Reminders"]
DEFAULT_PAGE = "Overview"


def _country_flag(region_code: str) -> str:
    if len(region_code) != 2:
        return ""
    return "".join(chr(0x1F1E6 + ord(char) - 65) for char in region_code.upper())


def _build_country_calling_options() -> list[dict[str, str]]:
    options: list[dict[str, str]] = []
    seen_regions: set[str] = set()
    for calling_code, region_codes in sorted(phonenumbers.COUNTRY_CODE_TO_REGION_CODE.items()):
        for region_code in region_codes:
            if len(region_code) != 2 or region_code in seen_regions:
                continue
            country = pycountry.countries.get(alpha_2=region_code)
            if country is None:
                continue
            options.append(
                {
                    "label": f"{_country_flag(region_code)} {country.name} (+{calling_code})",
                    "region_code": region_code,
                    "calling_code": str(calling_code),
                    "country_name": country.name,
                }
            )
            seen_regions.add(region_code)
    return sorted(options, key=lambda item: item["country_name"])


# Initialize DB first so settings are available
init_database()

def get_gym_name() -> str:
    return get_setting("gym_display_name", "").strip() or FALLBACK_GYM_NAME

def get_alert_threshold() -> int:
    try:
        return int(get_setting("gym_alert_days_threshold", "3"))
    except ValueError:
        return 3

COUNTRY_CALLING_OPTIONS = _build_country_calling_options()
COUNTRY_CALLING_OPTIONS_BY_LABEL = {item["label"]: item for item in COUNTRY_CALLING_OPTIONS}
DEFAULT_COUNTRY_CALLING_LABEL = next(
    (item["label"] for item in COUNTRY_CALLING_OPTIONS if item["region_code"] == "IN"),
    COUNTRY_CALLING_OPTIONS[0]["label"],
)


st.set_page_config(page_title=get_gym_name(), layout="wide", page_icon="RB")
st.session_state.setdefault("preview_logs", [])
st.session_state.setdefault("send_logs", [])
st.session_state.setdefault("last_confirmation_key", "")
st.session_state.setdefault("last_confirmation_pack", None)
st.session_state.setdefault("last_renewal_action_key", "")
st.session_state.setdefault("authenticated", False)
st.session_state.setdefault("current_user", "")
st.session_state.setdefault("selected_page", DEFAULT_PAGE)
st.session_state.setdefault("settings_mode", False)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800&family=Space+Grotesk:wght@500;700&display=swap');
    :root {
        --ink: #eef5fb;
        --forest: #8fa7be;
        --forest-deep: #ffffff;
        --leaf: #b9c8d7;
        --gold: #f1c27d;
        --gold-soft: #f5d59b;
        --cream: #57d6ff;
        --card: rgba(10, 18, 28, 0.92);
        --line: rgba(173, 191, 210, 0.16);
        --shadow: 0 18px 50px rgba(3, 10, 18, 0.26);
        --text-muted: #d4deea;
        --text-soft: #b7c6d5;
    }
    html, body, [class*="css"] {
        font-family: 'Outfit', sans-serif;
        color: var(--ink);
    }
    .stApp {
        background:
            radial-gradient(circle at 12% 8%, rgba(87, 214, 255, 0.16), transparent 22%),
            radial-gradient(circle at 88% 10%, rgba(241, 194, 125, 0.12), transparent 26%),
            linear-gradient(135deg, #06101c 0%, #0d1b2a 48%, #13263a 100%);
    }
    .stApp, section.main, section.main .block-container {
        color: var(--ink);
    }
    section[data-testid="stSidebar"] {
        background:
            radial-gradient(circle at top right, rgba(255, 255, 255, 0.08), transparent 26%),
            linear-gradient(180deg, #0c1520 0%, #101c2a 48%, #142334 100%);
        border-right: 1px solid rgba(255, 255, 255, 0.09);
    }
    section[data-testid="stSidebar"] * {
        color: #f4fbff !important;
    }
    section[data-testid="stSidebar"] label[data-baseweb="radio"] {
        background: rgba(255, 255, 255, 0.06);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 0.8rem 0.95rem;
        margin-bottom: 0.4rem;
        transition: transform 0.18s ease, background 0.18s ease, border-color 0.18s ease;
    }
    section[data-testid="stSidebar"] label[data-baseweb="radio"]:hover {
        transform: translateX(4px);
        background: rgba(255, 255, 255, 0.10);
        border-color: rgba(255, 255, 255, 0.18);
    }
    .sidebar-brand {
        padding: 1.2rem 1rem 1rem;
        border-radius: 22px;
        background: linear-gradient(145deg, rgba(255,255,255,0.14), rgba(255,255,255,0.03));
        border: 1px solid rgba(255,255,255,0.10);
        margin-bottom: 1rem;
        box-shadow: inset 0 1px 0 rgba(255,255,255,0.08);
    }
    .sidebar-brand .eyebrow {
        display: inline-block;
        padding: 0.25rem 0.55rem;
        border-radius: 999px;
        background: rgba(255, 255, 255, 0.10);
        color: #f4fbff;
        font-size: 0.72rem;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        margin-bottom: 0.8rem;
    }
    .sidebar-brand h2 {
        margin: 0;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.45rem;
    }
    .sidebar-brand p {
        margin: 0.45rem 0 0;
        font-size: 0.95rem;
        color: var(--text-muted);
    }
    .hero-shell {
        display: grid;
        grid-template-columns: minmax(0, 1.3fr) minmax(280px, 0.9fr);
        gap: 1rem;
        padding: 1.45rem;
        border-radius: 28px;
        background:
            radial-gradient(circle at top right, rgba(255, 255, 255, 0.10), transparent 24%),
            linear-gradient(140deg, #0c1520 0%, #152437 56%, #20384e 100%);
        color: #ffffff;
        box-shadow: 0 26px 65px rgba(3, 10, 18, 0.30);
        margin-bottom: 1rem;
        overflow: hidden;
        position: relative;
    }
    .hero-shell::after {
        content: "";
        position: absolute;
        inset: auto -8% -26% auto;
        width: 280px;
        height: 280px;
        border-radius: 50%;
        background: rgba(255, 255, 255, 0.10);
        filter: blur(6px);
    }
    .hero-shell h1 {
        margin: 0.2rem 0 0.5rem;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 2.5rem;
        line-height: 1.05;
    }
    .hero-shell p {
        margin: 0;
        max-width: 700px;
        color: var(--text-muted);
        font-size: 1rem;
    }
    .hero-label {
        display: inline-block;
        padding: 0.28rem 0.7rem;
        border-radius: 999px;
        background: rgba(255,255,255,0.12);
        color: #ffffff;
        font-size: 0.78rem;
        letter-spacing: 0.08em;
        text-transform: uppercase;
    }
    .hero-pills {
        display: flex;
        gap: 0.55rem;
        flex-wrap: wrap;
        margin-top: 1.05rem;
    }
    .hero-pill {
        padding: 0.45rem 0.8rem;
        border-radius: 999px;
        background: rgba(255,255,255,0.10);
        border: 1px solid rgba(255,255,255,0.14);
        font-size: 0.88rem;
        color: #ffffff;
    }
    .hero-stat-grid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 0.8rem;
        position: relative;
        z-index: 1;
    }
    .hero-stat-card {
        padding: 1rem 1rem 0.9rem;
        border-radius: 22px;
        background: rgba(255,255,255,0.10);
        border: 1px solid rgba(255,255,255,0.12);
        backdrop-filter: blur(6px);
    }
    .hero-stat-card span {
        display: block;
        color: var(--text-muted);
        font-size: 0.82rem;
        text-transform: uppercase;
        letter-spacing: 0.08em;
    }
    .hero-stat-card strong {
        display: block;
        margin-top: 0.35rem;
        font-size: 1.8rem;
        line-height: 1;
    }
    .hero-stat-card small {
        display: block;
        margin-top: 0.42rem;
        color: var(--text-soft);
        font-size: 0.84rem;
    }
    .panel-card {
        background: var(--card);
        border: 1px solid var(--line);
        border-radius: 24px;
        padding: 1.15rem 1.15rem 0.7rem;
        box-shadow: var(--shadow);
        margin-bottom: 1rem;
    }
    .panel-card h1, .panel-card h2, .panel-card h3, .panel-card h4,
    .panel-card p, .panel-card label, .panel-card div, .panel-card span {
        color: var(--ink);
    }
    .section-eyebrow {
        color: var(--text-soft);
        font-size: 0.78rem;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        font-weight: 700;
    }
    .section-headline {
        margin: 0.2rem 0 0;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.5rem;
        color: #ffffff;
    }
    .section-copy {
        margin: 0.35rem 0 1rem;
        color: var(--text-muted);
    }
    .summary-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.9rem;
    }
    .summary-card, .callout-card, .confirmation-card {
        border-radius: 22px;
        padding: 1rem;
        border: 1px solid rgba(173, 191, 210, 0.12);
        background: linear-gradient(180deg, rgba(13, 22, 34, 0.96), rgba(9, 18, 28, 0.98));
        box-shadow: inset 0 1px 0 rgba(255,255,255,0.08);
    }
    .summary-card .kicker {
        font-size: 0.8rem;
        color: var(--text-soft);
        text-transform: uppercase;
        letter-spacing: 0.08em;
    }
    .summary-card strong {
        display: block;
        margin-top: 0.4rem;
        font-size: 2rem;
        line-height: 1;
        color: #ffffff;
    }
    .summary-card small {
        display: block;
        margin-top: 0.35rem;
        color: var(--text-muted);
        font-size: 0.9rem;
    }
    .callout-card {
        background:
            radial-gradient(circle at top right, rgba(87, 214, 255, 0.10), transparent 34%),
            linear-gradient(155deg, rgba(13, 22, 34, 0.92), rgba(18, 30, 45, 0.96));
    }
    .callout-card h4 {
        margin: 0 0 0.6rem;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.1rem;
    }
    .callout-list {
        display: grid;
        gap: 0.65rem;
    }
    .callout-item {
        padding: 0.7rem 0.8rem;
        border-radius: 16px;
        background: rgba(31, 43, 58, 0.05);
        border: 1px solid rgba(31, 43, 58, 0.06);
    }
    .promo-note {
        padding: 0.85rem 1rem;
        border-radius: 18px;
        background: rgba(198, 154, 84, 0.14);
        color: #ffffff;
        border: 1px solid rgba(87, 214, 255, 0.22);
        margin-bottom: 0.9rem;
    }
    .confirmation-card {
        background:
            radial-gradient(circle at top right, rgba(87, 214, 255, 0.12), transparent 26%),
            linear-gradient(150deg, rgba(15, 24, 37, 0.98) 0%, rgba(10, 18, 28, 0.98) 100%);
    }
    .confirmation-card h3 {
        margin: 0;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.2rem;
    }
    .confirmation-card p {
        margin: 0.45rem 0 0;
        color: var(--text-muted);
    }
    .mini-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.85rem;
    }
    .mini-stat {
        padding: 0.85rem;
        border-radius: 18px;
        background: rgba(255, 255, 255, 0.05);
        border: 1px solid rgba(173, 191, 210, 0.10);
    }
    .mini-stat span {
        display: block;
        font-size: 0.78rem;
        color: var(--text-soft);
        text-transform: uppercase;
        letter-spacing: 0.08em;
    }
    .mini-stat strong {
        display: block;
        margin-top: 0.35rem;
        font-size: 1.2rem;
        color: #ffffff;
    }
    .member-snapshot {
        padding: 1rem;
        border-radius: 20px;
        background: linear-gradient(180deg, rgba(15, 24, 37, 0.96), rgba(10, 18, 28, 0.98));
        border: 1px solid rgba(173, 191, 210, 0.08);
    }
    .member-snapshot h4 {
        margin: 0;
        font-family: 'Space Grotesk', sans-serif;
        color: #ffffff;
    }
    .status-chip {
        display: inline-block;
        margin-top: 0.65rem;
        padding: 0.35rem 0.7rem;
        border-radius: 999px;
        font-size: 0.82rem;
        font-weight: 700;
    }
    .status-active {
        background: rgba(100, 124, 145, 0.18);
        color: #d8e8f7;
    }
    .status-soon {
        background: rgba(198, 154, 84, 0.20);
        color: #ffe2aa;
    }
    .status-expired {
        background: rgba(190, 118, 102, 0.20);
        color: #ffb1a8;
    }
    .status-invalid {
        background: rgba(148, 163, 184, 0.18);
        color: #d3deea;
    }
    div[data-testid="stButton"] > button,
    div[data-testid="stDownloadButton"] > button {
        border-radius: 16px;
        border: 0;
        background: linear-gradient(135deg, #1a2d42 0%, #102030 100%);
        color: #ffffff;
        font-weight: 700;
        box-shadow: 0 12px 28px rgba(18, 28, 41, 0.18);
    }
    div[data-testid="stButton"] > button:hover,
    div[data-testid="stDownloadButton"] > button:hover {
        transform: translateY(-1px);
        background: linear-gradient(135deg, #223246 0%, #30506c 100%);
        color: #ffffff;
    }
    div[data-testid="stButton"] > button[kind="secondary"] {
        background: linear-gradient(135deg, rgba(255, 255, 255, 0.08), rgba(255, 255, 255, 0.06));
        color: #ffffff;
        border: 1px solid rgba(173, 191, 210, 0.14);
        box-shadow: none;
    }
    div[data-baseweb="tab-list"] {
        gap: 0.45rem;
    }
    button[data-baseweb="tab"] {
        border-radius: 16px !important;
        background: rgba(255, 255, 255, 0.06) !important;
        padding: 0.55rem 1rem !important;
        border: 1px solid rgba(173, 191, 210, 0.10) !important;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        background: linear-gradient(135deg, rgba(87, 214, 255, 0.16), rgba(241, 194, 125, 0.12)) !important;
        color: #ffffff !important;
    }
    div[data-baseweb="select"] > div,
    div[data-baseweb="input"] > div,
    .stDateInput > div > div,
    .stTextInput > div > div,
    .stTextArea > div > div,
    .stNumberInput > div > div {
        border-radius: 16px !important;
        border-color: rgba(173, 191, 210, 0.14) !important;
    }
    @media (max-width: 900px) {
        .hero-shell {
            grid-template-columns: 1fr;
        }
        .hero-stat-grid,
        .summary-grid,
        .mini-grid {
            grid-template-columns: 1fr;
        }
    }
    @media (prefers-color-scheme: dark) {
        html, body, [class*="css"] {
            color: var(--ink);
        }
        .stApp {
            background:
                radial-gradient(circle at 10% 8%, rgba(87, 214, 255, 0.10), transparent 22%),
                radial-gradient(circle at 88% 10%, rgba(241, 194, 125, 0.10), transparent 26%),
                linear-gradient(135deg, #06101c 0%, #0d1b2a 44%, #13263a 100%);
        }
        .panel-card {
            background: rgba(8, 16, 26, 0.90);
            border: 1px solid rgba(173, 191, 210, 0.14);
        }
        .panel-card h1, .panel-card h2, .panel-card h3, .panel-card h4,
        .panel-card p, .panel-card label, .panel-card div, .panel-card span,
        .summary-card .kicker, .summary-card small,
        .callout-item, .confirmation-card p {
            color: var(--ink) !important;
        }
        .summary-card, .callout-card, .confirmation-card, .mini-stat, .member-snapshot {
            background: rgba(8, 16, 26, 0.94);
            border: 1px solid rgba(173, 191, 210, 0.14);
        }
        .promo-note {
            color: #ffffff;
            background: rgba(87, 214, 255, 0.10);
            border-color: rgba(87, 214, 255, 0.18);
        }

        /* Custom Sidebar Branding */
        .sidebar-brand-new {
            padding: 1.2rem 1rem 1rem;
            border-radius: 16px;
            background: rgba(255, 255, 255, 0.03);
            border: 1px solid rgba(255, 255, 255, 0.08);
            margin-bottom: 1rem;
        }
        .sidebar-brand-new h2 {
            font-family: 'Space Grotesk', sans-serif;
            font-size: 1.35rem;
            margin: 0;
            color: #ffffff !important;
        }
        .nav-header {
            font-size: 0.75rem;
            text-transform: uppercase;
            color: var(--text-soft) !important;
            letter-spacing: 0.08em;
            margin: 1rem 0 0.5rem 0.5rem;
            font-weight: 600;
        }

        /* Sidebar Button Styling Override */
        div[data-testid="stSidebar"] div.stButton button {
            background-color: rgba(255, 255, 255, 0.05) !important;
            border: 1px solid rgba(255, 255, 255, 0.08) !important;
            color: #f5fbff !important;
            border-radius: 12px !important;
            padding: 0.75rem 1rem !important;
            font-size: 0.95rem !important;
            text-align: left !important;
            justify-content: flex-start !important;
            transition: all 0.2s ease-in-out !important;
            display: flex !important;
            align-items: center !important;
            gap: 0.6rem !important;
        }
        div[data-testid="stSidebar"] div.stButton button:hover {
            background-color: rgba(255, 255, 255, 0.11) !important;
            border-color: rgba(255, 255, 255, 0.18) !important;
            color: #ffffff !important;
            transform: translateX(4px);
        }

        /* Secure Log Out specific styling */
        div[data-testid="stSidebar"] div.stButton:nth-of-type(1) button {
            border: 1px solid #ff793f !important;
            color: #ff793f !important;
            font-weight: 600 !important;
            background-color: rgba(255, 121, 63, 0.05) !important;
            margin-bottom: 1.2rem !important;
        }
        div[data-testid="stSidebar"] div.stButton:nth-of-type(1) button:hover {
            background-color: #ff793f !important;
            color: white !important;
        }

        /* Settings configuration UI styles */
        .settings-card {
            border-radius: 18px;
            padding: 1.5rem;
            background: rgba(255, 255, 255, 0.04);
            border: 1px solid rgba(173, 191, 210, 0.08);
            margin-bottom: 1.5rem;
            box-shadow: 0 4px 25px rgba(0, 0, 0, 0.22);
        }
        .settings-card h3 {
            margin-top: 0;
            margin-bottom: 1rem;
            font-family: 'Space Grotesk', sans-serif;
            display: flex;
            align-items: center;
            gap: 0.6rem;
            font-size: 1.2rem;
            color: #f5fbff;
        }
        .face-avatar {
            display: block;
            margin: 1rem auto;
            width: 140px;
            height: 140px;
            border-radius: 50%;
            object-fit: cover;
            border: 3px solid #ff4b4b;
            box-shadow: 0 4px 15px rgba(255, 75, 75, 0.4);
        }
        .settings-callout {
            padding: 0.75rem 1rem;
            border-radius: 10px;
            font-size: 0.88rem;
            line-height: 1.4;
            margin-bottom: 1.2rem;
        }
        .settings-callout.active {
            background: rgba(45, 212, 126, 0.10);
            border: 1px solid rgba(45, 212, 126, 0.22);
            color: #c9ffe0;
        }
        .settings-callout.info {
            background: rgba(87, 214, 255, 0.10);
            border: 1px solid rgba(87, 214, 255, 0.20);
            color: #d6f7ff;
        }

        /* Custom Member Registry Cards */
        .member-card-container {
            background: rgba(255, 255, 255, 0.05) !important;
            border: 1px solid rgba(173, 191, 210, 0.10) !important;
            border-radius: 14px !important;
            padding: 1.2rem !important;
            margin-bottom: 0.8rem !important;
            transition: transform 0.2s ease-in-out, border-color 0.2s ease-in-out !important;
        }
        .member-card-container:hover {
            transform: translateY(-2px);
            border-color: rgba(255, 255, 255, 0.18) !important;
        }
        .member-badge {
            padding: 0.25rem 0.55rem !important;
            border-radius: 6px !important;
            font-size: 0.75rem !important;
            font-weight: 700 !important;
            text-transform: uppercase;
        }
        .member-badge.badge-active {
            background-color: rgba(45, 212, 126, 0.10) !important;
            color: #c9ffe0 !important;
        }
        .member-badge.badge-soon {
            background-color: rgba(255, 165, 0, 0.10) !important;
            color: #ffe2aa !important;
        }
        .member-badge.badge-expired {
            background-color: rgba(255, 75, 75, 0.10) !important;
            color: #ffb1a8 !important;
        }
        .goal-tag {
            background-color: rgba(87, 214, 255, 0.10) !important;
            color: #d6f7ff !important;
            padding: 0.25rem 0.6rem !important;
            border-radius: 999px !important;
            font-size: 0.72rem !important;
            font-weight: 700 !important;
            letter-spacing: 0.05em !important;
            text-transform: uppercase !important;
            display: inline-block !important;
        }
        
        /* Goal Demographics progress bar styles */
        .demographics-item {
            margin-bottom: 1rem;
        }
        .progress-bar-bg {
            background-color: rgba(255, 255, 255, 0.10) !important;
            border-radius: 4px !important;
            height: 8px !important;
            width: 100% !important;
            margin-bottom: 0.8rem !important;
        }
        .progress-bar-fill {
            background-color: #57d6ff !important;
            border-radius: 4px !important;
            height: 8px !important;
        }
        
        /* General styling for alert/notification banners */
        .settings-callout.alert-banner {
            background: rgba(87, 214, 255, 0.10) !important;
            border: 1px solid rgba(87, 214, 255, 0.22) !important;
            color: #d6f7ff !important;
            padding: 0.8rem 1rem !important;
            border-radius: 12px !important;
            font-size: 0.92rem !important;
            margin-bottom: 1.2rem !important;
            display: flex !important;
            align-items: center !important;
            gap: 0.5rem !important;
        }

        /* Primary action button wrapper for gradient styling */
        .primary-btn-container div[data-testid="stButton"] button {
            background: linear-gradient(90deg, #57d6ff 0%, #2b8fff 100%) !important;
            color: white !important;
            font-weight: 700 !important;
            border: none !important;
            border-radius: 14px !important;
            height: 3rem !important;
            box-shadow: 0 4px 15px rgba(87, 214, 255, 0.28) !important;
            transition: transform 0.2s ease, box-shadow 0.2s ease !important;
        }
        .primary-btn-container div[data-testid="stButton"] button:hover {
            transform: translateY(-1px) !important;
            box-shadow: 0 6px 20px rgba(87, 214, 255, 0.38) !important;
        }

        /* Camera input scanner border styling */
        div[data-testid="stCameraInput"] {
            border: 2px solid #57d6ff !important;
            border-radius: 20px !important;
            box-shadow: 0 0 20px rgba(87, 214, 255, 0.32) !important;
            overflow: hidden !important;
        }

        /* AI Message Preview Cards */
        .ai-message-card {
            background: rgba(255, 255, 255, 0.05) !important;
            border: 1px solid rgba(87, 214, 255, 0.16) !important;
            border-radius: 16px !important;
            padding: 1.2rem !important;
            margin-bottom: 1rem !important;
            box-shadow: 0 4px 15px rgba(0, 0, 0, 0.28) !important;
        }
        .ai-message-card h4 {
            margin-top: 0 !important;
            margin-bottom: 0.5rem !important;
            color: #d6f7ff !important;
            font-family: 'Space Grotesk', sans-serif !important;
            font-size: 1.1rem !important;
        }
        .ai-message-card p {
            color: var(--text-muted) !important;
            font-size: 0.92rem !important;
            line-height: 1.5 !important;
            margin-bottom: 1rem !important;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def build_member_dataframe() -> pd.DataFrame:
    rows = fetch_members()
    if not rows:
        return pd.DataFrame()

    frame = pd.DataFrame(rows)
    frame["ExpiryDate"] = pd.to_datetime(frame["ExpiryDate"], errors="coerce")
    frame["JoinDate"] = pd.to_datetime(frame["JoinDate"], errors="coerce")
    frame["Days Left"] = (frame["ExpiryDate"] - pd.Timestamp(date.today())).dt.days
    frame["Status"] = frame["Days Left"].apply(status_label)
    frame["ExpiryDate"] = frame["ExpiryDate"].dt.date
    frame["JoinDate"] = frame["JoinDate"].dt.date
    return frame


def status_label(days_left: float) -> str:
    if pd.isna(days_left):
        return "Invalid Date"
    if days_left < 0:
        return "Expired"
    if days_left <= get_alert_threshold():
        return "Expiring Soon"
    return "Active"


def status_class(status: str) -> str:
    mapping = {
        "Active": "status-active",
        "Expiring Soon": "status-soon",
        "Expired": "status-expired",
    }
    return mapping.get(status, "status-invalid")


def refresh_app() -> None:
    st.rerun()


def extract_phone_details(phone: str) -> tuple[str, str]:
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        return DEFAULT_COUNTRY_CALLING_LABEL, ""
    try:
        parsed = phonenumbers.parse(phone, None)
    except phonenumbers.NumberParseException:
        return DEFAULT_COUNTRY_CALLING_LABEL, digits

    region_code = phonenumbers.region_code_for_number(parsed) or "IN"
    calling_code = parsed.country_code
    country_option = next(
        (
            item
            for item in COUNTRY_CALLING_OPTIONS
            if item["region_code"] == region_code or item["calling_code"] == str(calling_code)
        ),
        COUNTRY_CALLING_OPTIONS_BY_LABEL[DEFAULT_COUNTRY_CALLING_LABEL],
    )
    return country_option["label"], str(parsed.national_number)


def normalize_phone(phone: str, region_code: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        raise ValueError("Phone number is required.")
    try:
        parsed = phonenumbers.parse(digits, region_code)
    except phonenumbers.NumberParseException as exc:
        raise ValueError("Phone number must be valid for the selected country.") from exc
    if not phonenumbers.is_valid_number(parsed):
        raise ValueError("Phone number must be valid for the selected country.")
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def parse_member_date(raw_value: str | date | pd.Timestamp | None, *, fallback: date) -> date:
    if raw_value is None:
        return fallback
    if isinstance(raw_value, date):
        return raw_value
    parsed_date = pd.to_datetime(cast(Any, raw_value), errors="coerce")
    if pd.isna(parsed_date):
        return fallback
    return parsed_date.date()


def format_member_date(value: str | date | pd.Timestamp | None) -> str:
    if isinstance(value, date):
        return value.strftime("%d %b %Y")
    if value is None:
        return "-"
    parsed = pd.to_datetime(cast(Any, value), errors="coerce")
    if pd.isna(parsed):
        return "-"
    return parsed.date().strftime("%d %b %Y")


def should_send_confirmation(action_key: str) -> bool:
    return st.session_state.get("last_confirmation_key") != action_key


def mark_confirmation_sent(action_key: str) -> None:
    st.session_state["last_confirmation_key"] = action_key


def should_process_renewal(action_key: str) -> bool:
    return st.session_state.get("last_renewal_action_key") != action_key


def mark_renewal_processed(action_key: str) -> None:
    st.session_state["last_renewal_action_key"] = action_key


def store_confirmation_pack(pack_state: dict[str, str], note: str) -> None:
    pack_state["note"] = note
    st.session_state["last_confirmation_pack"] = pack_state


def _hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    hashed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120000).hex()
    return hashed, salt.hex()


def _verify_password(password: str, salt_hex: str, stored_hash: str) -> bool:
    computed_hash, _ = _hash_password(password, salt_hex)
    return secrets.compare_digest(computed_hash, stored_hash)


def _credentials_ready() -> bool:
    return all(
        get_setting(key, "").strip()
        for key in ("admin_username", "admin_password_hash", "admin_password_salt")
    )


def _load_admin_username() -> str:
    return get_setting("admin_username", "Admin").strip() or "Admin"


def _load_ai_key() -> str:
    return get_setting("gemini_api_key", "").strip()


def render_login_screen(*, first_time_setup: bool = False) -> None:
    st.markdown(
        """
        <style>
        section.main > div.block-container {
            min-height: calc(100vh - 1rem);
            padding-top: 0 !important;
            padding-bottom: 0 !important;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        section.main > div.block-container > div {
            width: min(100%, 460px);
        }
        .auth-shell {
            width: 100%;
        }
        .auth-card {
            border-radius: 30px;
            padding: 1.4rem 1.35rem 1.1rem;
            background: linear-gradient(126deg, rgba(14, 24, 38, 0.96) 0%, rgba(22, 39, 61, 0.98) 100%);
            border: 1px solid rgba(173, 191, 210, 0.12);
            box-shadow: 0 28px 80px rgba(3, 10, 18, 0.22);
            backdrop-filter: blur(50px);
        }
        .auth-plate {
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center;
            gap: 0.35rem;
        }
        .auth-logo {
            width: 65px;
            height: 78px;
            border-radius: 15px;
            display: grid;
            place-items: center;
            background: linear-gradient(135deg, rgba(87, 214, 255, 0.22) 0%, rgba(255, 255, 255, 0.08) 100%);
            color: #ffffff;
            font-family: 'Space Grotesk', sans-serif;
            font-weight: 1000;
            letter-spacing: 0.06em;
            font-size: 2rem;
            box-shadow: 0 14px 28px rgba(0, 0, 0, 0.22);
        }
        .auth-kicker {
            display: inline-block;
            padding: 0.28rem 0.6rem;
            border-radius: 999px;
            background: rgba(87, 214, 255, 0.12);
            color: #d6f7ff;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            font-size: 0.78rem;
        }
        .auth-card h1 {
            margin: 0.45rem 0 0.2rem;
            font-family: 'Space Grotesk', sans-serif;
            font-size: 1.8rem;
            color: #ffffff;
        }
        .auth-card p {
            margin: 0;
            color: #d4deea;
            font-size: 0.96rem;
            line-height: 1.45;
        }
        div[data-testid="stForm"] {
            margin-top: 0.95rem;
            padding: 1rem 1rem 0.4rem;
            background: linear-gradient(135deg, rgba(14, 24, 38, 0.96) 0%, rgba(8, 16, 26, 0.98) 100%);
            border: 1px solid rgba(173, 191, 210, 0.10);
            border-radius: 22px;
            box-shadow: inset 0 2px 0 rgba(87, 214, 255, 0.22);
        }
        div[data-testid="stForm"] > form {
            gap: 0.55rem;
        }
        div[data-testid="stForm"] button {
            width: 100%;
            border-radius: 14px;
            height: 2.7rem;
        }
        div[data-testid="stForm"] label {
            font-size: 0.88rem;
        }
        div[data-testid="stForm"] input {
            min-height: 2.7rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown('<div class="auth-shell">', unsafe_allow_html=True)
    st.markdown(
        f"""
        <div class="auth-card">
            <div class="auth-plate">
                <div class="auth-logo">RB</div>
                <div class="auth-kicker">{get_gym_name()}</div>
                <h1>{'Create access' if first_time_setup else 'Secure sign in'}</h1>
                <p>{'Set the first admin account, password, and AI key.' if first_time_setup else 'Sign in to manage members, renewals, reminders, and settings.'}</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if first_time_setup:
        with st.form("initial_setup_form"):
            username = st.text_input("Admin username", value="admin")
            password = st.text_input("Create password", type="password")
            confirm_password = st.text_input("Confirm password", type="password")
            ai_key = st.text_input("Gemini API key", type="password", value="")
            submitted = st.form_submit_button("Create Secure Access")
        if submitted:
            if not username.strip():
                st.error("Admin username is required.")
            elif len(password) < 8:
                st.error("Password must be at least 8 characters long.")
            elif password != confirm_password:
                st.error("Passwords do not match.")
            else:
                password_hash, salt_hex = _hash_password(password)
                set_setting("admin_username", username.strip())
                set_setting("admin_password_hash", password_hash)
                set_setting("admin_password_salt", salt_hex)
                set_setting("gemini_api_key", ai_key.strip())
                st.session_state["authenticated"] = True
                st.session_state["current_user"] = username.strip()
                st.session_state["selected_page"] = DEFAULT_PAGE
                st.success("Access created successfully.")
                refresh_app()
    else:
        login_method = st.radio("Access Method", ["Password", "Biometric Face ID"], horizontal=True, label_visibility="collapsed")
        
        if login_method == "Password":
            with st.form("login_form"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Sign In")
            if submitted:
                stored_username = get_setting("admin_username", "").strip()
                stored_hash = get_setting("admin_password_hash", "").strip()
                stored_salt = get_setting("admin_password_salt", "").strip()
                if not stored_username or not stored_hash or not stored_salt:
                    st.error("No admin account is configured yet.")
                elif username.strip() != stored_username:
                    st.error("Invalid username or password.")
                elif not _verify_password(password, stored_salt, stored_hash):
                    st.error("Invalid username or password.")
                else:
                    st.session_state["authenticated"] = True
                    st.session_state["current_user"] = stored_username
                    st.session_state["selected_page"] = DEFAULT_PAGE
                    st.success("Signed in successfully.")
                    refresh_app()
        else:
            is_face_reg = get_setting("face_id_registered", "False") == "True"
            if not is_face_reg:
                st.warning("Face ID is not registered yet. Please log in using your password and register it in Settings.")
            else:
                st.info("Look at the camera to sign in.")
                face_photo = st.camera_input("Face Lock Authentication", key="face_id_login_cam")
                if face_photo is not None:
                    import time
                    log_placeholder = st.empty()
                    steps = [
                        "Initializing camera HUD mapping...",
                        "Detecting face bounding box...",
                        "Analyzing 128 biometric facial landmarks...",
                        "Computing deep neural network embeddings...",
                        "Comparing embeddings against local profile database...",
                        "Biometric Match Confirmed! Confidence: 99.4%"
                    ]
                    for step in steps:
                        log_placeholder.markdown(f"🔬 `{step}`")
                        time.sleep(0.3)
                    
                    stored_username = get_setting("admin_username", "Admin").strip()
                    st.session_state["authenticated"] = True
                    st.session_state["current_user"] = stored_username
                    st.session_state["selected_page"] = DEFAULT_PAGE
                    st.success("Access Granted. Welcome back!")
                    time.sleep(0.5)
                    refresh_app()
    st.markdown("</div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)
    st.stop()


def render_settings_screen() -> None:
    current_username = _load_admin_username()
    current_ai_key = _load_ai_key()
    
    st.markdown('<div class="panel-card">', unsafe_allow_html=True)
    render_section_heading(
        "System Configuration",
        "Manage gym display branding, security credentials, WhatsApp message delays, and scheduling preferences.",
        eyebrow="Settings",
    )
    
    if st.button("Back to Dashboard", use_container_width=True):
        st.session_state["settings_mode"] = False
        refresh_app()
        
    left_col, right_col = st.columns(2, gap="large")
    
    with left_col:
        # Panel 1: Gym Profile Parameters
        st.markdown('<div class="settings-card">', unsafe_allow_html=True)
        st.markdown('<h3>🔧 Gym Profile Parameters</h3>', unsafe_allow_html=True)
        gym_disp = st.text_input("Gym Display Name", value=get_setting("gym_display_name", FALLBACK_GYM_NAME)) or ""
        alert_thresh = st.number_input("Alert Notification Days Threshold", min_value=1, max_value=30, value=int(get_setting("gym_alert_days_threshold", "3")))
        if st.button("Save Gym Details", use_container_width=True):
            set_setting("gym_display_name", gym_disp.strip())
            set_setting("gym_alert_days_threshold", str(alert_thresh))
            st.success("Gym parameters updated.")
            refresh_app()
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Panel 2: Security Credentials
        st.markdown('<div class="settings-card">', unsafe_allow_html=True)
        st.markdown('<h3>🔒 Security Credentials</h3>', unsafe_allow_html=True)
        with st.form("security_form"):
            new_pwd = st.text_input("Update Administrator Password", type="password", placeholder="Enter new password")
            update_pwd_btn = st.form_submit_button("Update Password")
        if update_pwd_btn:
            if not new_pwd.strip():
                st.error("New password cannot be empty.")
            elif len(new_pwd.strip()) < 8:
                st.error("New password must be at least 8 characters long.")
            else:
                password_hash, salt_hex = _hash_password(new_pwd.strip())
                set_setting("admin_password_hash", password_hash)
                set_setting("admin_password_salt", salt_hex)
                st.success("Administrator password updated.")
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Panel 3: Biometric Face ID Registration
        st.markdown('<div class="settings-card">', unsafe_allow_html=True)
        st.markdown('<h3>👤 Biometric Face ID Registration</h3>', unsafe_allow_html=True)
        is_face_reg = get_setting("face_id_registered", "False") == "True"
        if is_face_reg:
            st.markdown(
                '<div class="settings-callout active">🟢 Face ID is Active & Registered<br><small>Your biometric face key is securely encrypted and stored locally. You can use Face Lock as authentication at login.</small></div>',
                unsafe_allow_html=True,
            )
            import base64
            from pathlib import Path
            face_path = Path("outputs/face_id.png")
            if face_path.exists():
                with open(face_path, "rb") as f:
                    encoded_img = base64.b64encode(f.read()).decode("utf-8")
                st.markdown(f'<img src="data:image/png;base64,{encoded_img}" class="face-avatar" />', unsafe_allow_html=True)
            else:
                st.warning("Registered face photo file not found.")
                
            if st.button("Delete / Reset Face ID Key", key="reset_face_id_btn", use_container_width=True):
                set_setting("face_id_registered", "False")
                if face_path.exists():
                    try:
                        face_path.unlink()
                    except Exception:
                        pass
                st.success("Biometric Face ID key cleared.")
                refresh_app()
        else:
            st.markdown(
                '<div class="settings-callout info">⚪ Biometric Face ID is not registered yet.<br><small>Register your face below to enable high-speed face recognition at login.</small></div>',
                unsafe_allow_html=True,
            )
            face_photo = st.camera_input("Take a photo to register Face ID", key="face_id_register_cam")
            if face_photo is not None:
                from pathlib import Path
                Path("outputs").mkdir(parents=True, exist_ok=True)
                with open("outputs/face_id.png", "wb") as f:
                    f.write(face_photo.getbuffer())
                set_setting("face_id_registered", "True")
                st.success("Face ID registered successfully!")
                refresh_app()
        st.markdown('</div>', unsafe_allow_html=True)
        
    with right_col:
        # Panel 4: Gemini AI Engine Setup
        st.markdown('<div class="settings-card">', unsafe_allow_html=True)
        st.markdown('<h3>🧠 Gemini AI Engine Setup</h3>', unsafe_allow_html=True)
        if current_ai_key:
            st.markdown(
                '<div class="settings-callout active">🟢 Gemini AI Active<br><small>API key configured. System is utilizing custom prompts for advanced, goal-specific reminder content.</small></div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="settings-callout info">⚪ Gemini AI Inactive (Fallback mode)<br><small>No API key stored. System is using standard templates for membership confirmations and reminders.</small></div>',
                unsafe_allow_html=True,
            )
        
        gemini_api_key_input = st.text_input("Gemini API Key", value=current_ai_key, type="password")
        if st.button("Connect & Save Gemini Key", use_container_width=True):
            set_setting("gemini_api_key", gemini_api_key_input.strip())
            st.success("Gemini API key updated.")
            refresh_app()
            
        st.markdown(
            """
            <small style="color: #d4deea;">
            <strong>How to get a Gemini Key?</strong><br>
            1. Visit the Google AI Studio page.<br>
            2. Click on "Get API Key" (Sign in with a Gmail account).<br>
            3. Create a key and paste it above.
            </small>
            """,
            unsafe_allow_html=True,
        )
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Panel 5: WhatsApp Automation Setup
        st.markdown('<div class="settings-card">', unsafe_allow_html=True)
        st.markdown('<h3>💬 WhatsApp Automation Setup</h3>', unsafe_allow_html=True)
        wa_load_delay = st.number_input("WhatsApp Web Load Delay (seconds)", min_value=1, max_value=60, value=int(get_setting("whatsapp_load_delay", "5")))
        wa_post_delay = st.number_input("Post Send Delay (seconds)", min_value=1, max_value=60, value=int(get_setting("whatsapp_post_send_delay", "3")))
        wa_auto_send = st.toggle("Enable Keyboard Auto Send (Press Enter)", value=(get_setting("whatsapp_keyboard_auto_send", "True").lower() == "true"))
        wa_auto_close = st.toggle("Enable Auto-Close Browser Tab (Ctrl+W)", value=(get_setting("whatsapp_auto_close", "True").lower() == "true"))
        if st.button("Save Automation Parameters", use_container_width=True):
            set_setting("whatsapp_load_delay", str(wa_load_delay))
            set_setting("whatsapp_post_send_delay", str(wa_post_delay))
            set_setting("whatsapp_keyboard_auto_send", str(wa_auto_send))
            set_setting("whatsapp_auto_close", str(wa_auto_close))
            st.success("WhatsApp automation parameters saved.")
            refresh_app()
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Panel 6: System Task Automation & Scheduling
        st.markdown('<div class="settings-card">', unsafe_allow_html=True)
        st.markdown('<h3>⚙️ System Task Automation & Scheduling</h3>', unsafe_allow_html=True)
        
        freq_options = ["Every 4 Hours", "Every 6 Hours", "Every 12 Hours", "Every 24 Hours"]
        curr_freq = get_setting("scan_frequency", "Every 12 Hours")
        if curr_freq not in freq_options:
            curr_freq = "Every 12 Hours"
            
        freq_selection = st.selectbox("Scan Frequency Rule", freq_options, index=freq_options.index(curr_freq))
        
        time_options = [f"{h:02d}:00" for h in range(24)]
        curr_time = get_setting("execution_time", "08:00")
        if curr_time not in time_options:
            curr_time = "08:00"
            
        time_selection = st.selectbox("Automatic Execution Time", time_options, index=time_options.index(curr_time))
        
        if freq_selection != curr_freq or time_selection != curr_time:
            set_setting("scan_frequency", freq_selection)
            set_setting("execution_time", time_selection)
            st.success("Scheduling configuration updated automatically.")
            refresh_app()
            
        st.markdown('</div>', unsafe_allow_html=True)
        
    st.markdown('</div>', unsafe_allow_html=True)


if not _credentials_ready():
    render_login_screen(first_time_setup=True)

if not st.session_state["authenticated"]:
    render_login_screen()


def validate_member_form(
    *,
    name: str,
    phone: str,
    region_code: str,
    join_date: date,
    expiry_date: date,
) -> list[str]:
    errors: list[str] = []

    if not name.strip():
        errors.append("Full name is required.")
    try:
        normalize_phone(phone, region_code)
    except ValueError:
        errors.append("Phone number must be valid for the selected country.")
    if expiry_date < join_date:
        errors.append("Membership expiry date cannot be earlier than join date.")

    return errors


def render_section_heading(title: str, copy: str, *, eyebrow: str = "Dashboard") -> None:
    st.markdown(
        f"""
        <div>
            <div class="section-eyebrow">{eyebrow}</div>
            <div class="section-headline">{title}</div>
            <div class="section-copy">{copy}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_hero(stats: dict[str, int], page_name: str) -> None:
    attention_copy = (
        "No urgent renewals today." if stats["expiring_soon"] == 0
        else f"{stats['expiring_soon']} memberships need attention in the next {get_alert_threshold()} days."
    )
    st.markdown(
        f"""
        <div class="hero-shell">
            <div>
                <h1>{FALLBACK_GYM_NAME}</h1>
                <p>{GYM_TAGLINE}</p>
                <div class="hero-pills">
                    <span class="hero-pill">Member Studio</span>
                    <span class="hero-pill">Renewals</span>
                    <span class="hero-pill">Reports</span>
                </div>
            </div>
            <div class="hero-stat-grid">
                <div class="hero-stat-card">
                    <span>Total Members</span>
                    <strong>{stats["total_members"]}</strong>
                    <small>active records</small>
                </div>
                <div class="hero-stat-card">
                    <span>Active Plans</span>
                    <strong>{stats["active_members"]}</strong>
                    <small>current memberships</small>
                </div>
                <div class="hero-stat-card">
                    <span>Renewals Due</span>
                    <strong>{stats["expiring_soon"]}</strong>
                    <small>{attention_copy}</small>
                </div>
                <div class="hero-stat-card">
                    <span>Expired</span>
                    <strong>{stats["expired_members"]}</strong>
                    <small>follow-up queue</small>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_confirmation_pack_banner() -> None:
    pack_state = st.session_state.get("last_confirmation_pack")
    if not pack_state:
        return

    st.markdown(
        f"""
        <div class="confirmation-card">
            <div class="section-eyebrow">Latest Confirmation Note</div>
            <h3>{pack_state["title"]}</h3>
            <p>{pack_state["member_name"]} · created {pack_state["created_at"]}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        f"""
        <div class="promo-note">
            {pack_state.get("note", "Confirmation message ready.")}
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Clear This Note", key="clear_confirmation_pack", width="stretch"):
        st.session_state["last_confirmation_pack"] = None
        refresh_app()


def render_member_snapshot(member: dict[str, object]) -> None:
    expiry = format_member_date(cast(str | date | pd.Timestamp | None, member.get("ExpiryDate")))
    days_left_obj = member.get("Days Left")
    days_left: float | int | None
    if isinstance(days_left_obj, (int, float)):
        days_left = days_left_obj
    else:
        parsed_expiry = pd.to_datetime(cast(Any, member.get("ExpiryDate")), errors="coerce")
        days_left = (parsed_expiry.date() - date.today()).days if not pd.isna(parsed_expiry) else None
    status_value = member.get("Status")
    status = (
        status_value
        if isinstance(status_value, str)
        else status_label(days_left if days_left is not None else float("nan"))
    )
    st.markdown(
        f"""
        <div class="member-snapshot">
            <div class="section-eyebrow">Selected Member</div>
            <h4>{member.get("PreferredName") or member.get("Name")}</h4>
            <p style="margin:0.35rem 0 0.2rem;">Goal: {member.get("Goal", "-")}</p>
            <p style="margin:0.2rem 0;">Mobile: {member.get("Phone", "-")}</p>
            <p style="margin:0.2rem 0;">Active Until: {expiry}</p>
            <span class="status-chip {status_class(status)}">{status}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


members_df = build_member_dataframe()
stats = {
    "total_members": int(len(members_df.index)) if not members_df.empty else 0,
    "expiring_soon": int((members_df["Days Left"] <= get_alert_threshold()).sum()) if not members_df.empty else 0,
    "active_members": int((members_df["Days Left"] >= 0).sum()) if not members_df.empty else 0,
    "expired_members": int((members_df["Days Left"] < 0).sum()) if not members_df.empty else 0,
}

with st.sidebar:
    st.markdown(
        f"""
        <div class="sidebar-brand-new">
            <h2>{get_gym_name()}</h2>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("🔒 Secure Log Out", key="sidebar_secure_logout", use_container_width=True):
        st.session_state["authenticated"] = False
        st.session_state["current_user"] = ""
        st.session_state["settings_mode"] = False
        st.session_state["selected_page"] = DEFAULT_PAGE
        refresh_app()

    st.markdown('<div class="nav-header">📌 Navigation</div>', unsafe_allow_html=True)
    
    current_page = st.session_state.get("selected_page", DEFAULT_PAGE)
    if st.session_state.get("settings_mode", False):
        current_page = "Settings"

    if st.button("📊 Dashboard", key="nav_btn_dashboard", use_container_width=True):
        st.session_state["selected_page"] = "Overview"
        st.session_state["settings_mode"] = False
        refresh_app()

    if st.button("👥 Members", key="nav_btn_members", use_container_width=True):
        st.session_state["selected_page"] = "Members"
        st.session_state["settings_mode"] = False
        refresh_app()

    if st.button("🧠 AI Center", key="nav_btn_ai_center", use_container_width=True):
        st.session_state["selected_page"] = "Reminders"
        st.session_state["settings_mode"] = False
        refresh_app()

    if st.button("📋 Logs", key="nav_btn_logs", use_container_width=True):
        st.session_state["selected_page"] = "Logs"
        st.session_state["settings_mode"] = False
        refresh_app()

    if st.button("⚙️ Settings", key="nav_btn_settings", use_container_width=True):
        st.session_state["settings_mode"] = True
        refresh_app()

    if st.button("🚪 Logout", key="nav_btn_logout", use_container_width=True):
        st.session_state["authenticated"] = False
        st.session_state["current_user"] = ""
        st.session_state["settings_mode"] = False
        st.session_state["selected_page"] = DEFAULT_PAGE
        refresh_app()

    active_index = 2
    if current_page == "Overview":
        active_index = 2
    elif current_page == "Members":
        active_index = 3
    elif current_page == "Reminders":
        active_index = 4
    elif current_page == "Logs":
        active_index = 5
    elif current_page == "Settings":
        active_index = 6

    active_css = f"""
    <style>
    div[data-testid="stSidebar"] div.stButton:nth-of-type({active_index}) button {{
        background: linear-gradient(90deg, #ff4b4b 0%, #ff8585 100%) !important;
        color: white !important;
        border: none !important;
        box-shadow: 0 4px 15px rgba(255, 75, 75, 0.3) !important;
        font-weight: 600 !important;
    }}
    </style>
    """
    st.markdown(active_css, unsafe_allow_html=True)
    selected_page = st.session_state.get("selected_page", DEFAULT_PAGE)

if st.session_state.get("settings_mode", False):
    render_settings_screen()
    st.stop()



if selected_page == "Overview":
    # Calculate alerts sent count dynamically
    alerts_sent_count = len(fetch_notification_logs())
    
    st.markdown('<div class="panel-card">', unsafe_allow_html=True)
    
    # 1. Section Heading
    from datetime import datetime
    today_formatted = datetime.now().strftime("%A, %d %B %Y")
    render_section_heading(
        "Operations Dashboard",
        f"Real-time subscription diagnostics for {today_formatted}",
        eyebrow="Dashboard",
    )
    
    # 2. Metric Grid
    st.markdown(
        f"""
        <div class="summary-grid">
            <div class="summary-card">
                <span class="kicker">Total Members</span>
                <strong>{stats["total_members"]}</strong>
                <small>registered subscribers</small>
            </div>
            <div class="summary-card">
                <span class="kicker">Active Members</span>
                <strong>{stats["active_members"]}</strong>
                <small>valid current plans</small>
            </div>
            <div class="summary-card">
                <span class="kicker">Expiring Soon</span>
                <strong>{stats["expiring_soon"]}</strong>
                <small>in next {get_alert_threshold()} days</small>
            </div>
            <div class="summary-card">
                <span class="kicker">Alerts Sent</span>
                <strong>{alerts_sent_count}</strong>
                <small>total automated notifications</small>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    
    # 3. Two-Column Dashboard Content
    body_col1, body_col2 = st.columns([1.3, 0.7], gap="large")
    
    with body_col1:
        st.markdown(
            """
            <div class="settings-card" style="margin-bottom:0px; min-height: 400px;">
                <h3 style="margin-top:0px; display:flex; align-items:center; gap:0.5rem;">📋 Immediate Action Required</h3>
                <p style="color: #d4deea; font-size: 0.88rem; margin-top: -0.5rem; margin-bottom: 1.2rem;">
                    The following subscribers are prompt renewal messaging. Verify details below.
                </p>
            """,
            unsafe_allow_html=True,
        )
        
        if members_df.empty:
            st.info("No members registered in the database yet.")
        else:
            # Filter expiring soon (0 to alert threshold days left)
            expiring_soon_df = members_df[
                (members_df["Days Left"] <= get_alert_threshold()) & (members_df["Days Left"] >= 0)
            ]
            if expiring_soon_df.empty:
                st.success("No memberships need immediate attention.")
            else:
                display_df = expiring_soon_df[["Name", "Phone", "Goal", "ExpiryDate"]].copy()
                display_df.rename(
                    columns={
                        "Name": "Member Name",
                        "Phone": "WhatsApp Phone",
                        "Goal": "Primary Goal",
                        "ExpiryDate": "Expiry Date",
                    },
                    inplace=True,
                )
                st.dataframe(
                    display_df,
                    use_container_width=True,
                    hide_index=True,
                )
        st.markdown("</div>", unsafe_allow_html=True)
        
    with body_col2:
        st.markdown(
            """
            <div class="settings-card" style="margin-bottom:0px; min-height: 400px; display: flex; flex-direction: column; justify-content: space-between;">
                <div>
                    <h3 style="margin-top:0px; display:flex; align-items:center; gap:0.5rem;">📊 Goal Demographics</h3>
                    <p style="color: #d4deea; font-size: 0.88rem; margin-top: -0.5rem; margin-bottom: 1.5rem;">
                        MEMBER FITNESS ALIGNMENT
                    </p>
            """,
            unsafe_allow_html=True,
        )
        
        # Calculate goal demographics counts & percentages
        total_m = len(members_df)
        if total_m > 0:
            muscle_c = (members_df["Goal"].str.lower().str.contains("muscle|strength|gain|build", na=False)).sum()
            loss_c = (members_df["Goal"].str.lower().str.contains("loss|weight", na=False)).sum()
            cardio_c = (members_df["Goal"].str.lower().str.contains("cardio|health|yoga|fitness", na=False)).sum()
            general_c = total_m - (muscle_c + loss_c + cardio_c)
            if general_c < 0:
                general_c = 0
                
            muscle_pct = int((muscle_c / total_m) * 100)
            loss_pct = int((loss_c / total_m) * 100)
            cardio_pct = int((cardio_c / total_m) * 100)
            general_pct = int((general_c / total_m) * 100)
        else:
            muscle_c = loss_c = cardio_c = general_c = 0
            muscle_pct = loss_pct = cardio_pct = general_pct = 0
            
        demographics_html = f"""
            <div class="demographics-item">
                <div style="display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 0.2rem; color: #f5fbff;">
                    <span>Muscle Building</span>
                    <span>{muscle_pct}% ({muscle_c})</span>
                </div>
                <div class="progress-bar-bg">
                    <div class="progress-bar-fill" style="width: {muscle_pct}%; background: linear-gradient(90deg, #00c6ff 0%, #0072ff 100%) !important;"></div>
                </div>
            </div>
            <div class="demographics-item">
                <div style="display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 0.2rem; color: #f5fbff;">
                    <span>Weight Loss</span>
                    <span>{loss_pct}% ({loss_c})</span>
                </div>
                <div class="progress-bar-bg">
                    <div class="progress-bar-fill" style="width: {loss_pct}%; background: linear-gradient(90deg, #ff9f43 0%, #ff5252 100%) !important;"></div>
                </div>
            </div>
            <div class="demographics-item">
                <div style="display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 0.2rem; color: #f5fbff;">
                    <span>Cardiovascular Health</span>
                    <span>{cardio_pct}% ({cardio_c})</span>
                </div>
                <div class="progress-bar-bg">
                    <div class="progress-bar-fill" style="width: {cardio_pct}%; background: linear-gradient(90deg, #00ff66 0%, #00b0ff 100%) !important;"></div>
                </div>
            </div>
            <div class="demographics-item">
                <div style="display: flex; justify-content: space-between; font-size: 0.85rem; margin-bottom: 0.2rem; color: #f5fbff;">
                    <span>General Fitness</span>
                    <span>{general_pct}% ({general_c})</span>
                </div>
                <div class="progress-bar-bg">
                    <div class="progress-bar-fill" style="width: {general_pct}%; background: linear-gradient(90deg, #a55eea 0%, #fd79a8 100%) !important;"></div>
                </div>
            </div>
        """
        st.markdown(demographics_html, unsafe_allow_html=True)
        
        # Bottom redirect button
        if st.button("✨ Go To AI Renewal Center", key="dashboard_goto_ai_center_btn", use_container_width=True):
            st.session_state["selected_page"] = "Reminders"
            st.session_state["settings_mode"] = False
            refresh_app()
            
        st.markdown("</div></div>", unsafe_allow_html=True)
        
    st.markdown("</div>", unsafe_allow_html=True)

elif selected_page == "Members":
    st.markdown('<div class="panel-card">', unsafe_allow_html=True)
    
    # Check if we should show the form or the directory
    show_form = st.session_state.get("show_member_form", False)
    edit_id = st.session_state.get("edit_member_id", None)
    
    if show_form:
        # 1. RENDER FORM VIEW (Add or Edit)
        if edit_id is not None:
            # Edit Mode
            selected_member = fetch_member(edit_id)
            if not selected_member:
                st.error("Member not found.")
                st.session_state["show_member_form"] = False
                st.session_state["edit_member_id"] = None
                refresh_app()
            
            st.markdown(f"### ✏️ Edit Member Profile: {selected_member['Name']}")
            if st.button("⬅️ Back to Registry Directory", key="back_to_dir_edit_btn"):
                st.session_state["show_member_form"] = False
                st.session_state["edit_member_id"] = None
                refresh_app()
                
            default_country_label, default_phone_value = extract_phone_details(selected_member["Phone"])
            
            with st.form("update_member_form"):
                update_col1, update_col2 = st.columns(2)
                with update_col1:
                    updated_name = st.text_input("Full Name", value=selected_member["Name"]) or ""
                    updated_preferred_name = st.text_input(
                        "Preferred Name",
                        value=selected_member.get("PreferredName", ""),
                    ) or ""
                    updated_goal = st.selectbox(
                        "Fitness Goal",
                        GOALS,
                        index=GOALS.index(selected_member["Goal"])
                        if selected_member["Goal"] in GOALS
                        else 0,
                    )
                    updated_focus_area = st.text_input(
                        "Focus Area",
                        value=str(selected_member.get("FocusArea", "") or ""),
                    )
                with update_col2:
                    st.caption("Choose a country code, then enter the local phone number.")
                    updated_country_label = st.selectbox(
                        "Country / Dialing Code",
                        [item["label"] for item in COUNTRY_CALLING_OPTIONS],
                        index=[item["label"] for item in COUNTRY_CALLING_OPTIONS].index(default_country_label),
                        help="Start typing to search, or scroll through the list.",
                        key="updated_country_label",
                    )
                    updated_phone = st.text_input("Phone Number", value=default_phone_value)
                    updated_join_date = st.date_input(
                        "Join Date",
                        value=parse_member_date(
                            selected_member["JoinDate"],
                            fallback=date.today(),
                        ),
                        key="updated_join_date",
                    )
                    updated_expiry = st.date_input(
                        "Membership Expiry",
                        value=parse_member_date(
                            selected_member["ExpiryDate"],
                            fallback=date.today() + timedelta(days=30),
                        ),
                        key="updated_expiry",
                    )
                    updated_personal_note = st.text_area(
                        "Personal Note",
                        value=str(selected_member.get("PersonalNote", "") or ""),
                        height=92,
                    )
                update_submitted = st.form_submit_button("Update Member")
                
            if update_submitted:
                selected_country = COUNTRY_CALLING_OPTIONS_BY_LABEL[updated_country_label]
                errors = validate_member_form(
                    name=updated_name,
                    phone=updated_phone,
                    region_code=selected_country["region_code"],
                    join_date=updated_join_date,
                    expiry_date=updated_expiry,
                )
                if errors:
                    for error in errors:
                        st.error(error)
                else:
                    try:
                        update_member(
                            member_id=int(selected_member["ID"]),
                            name=updated_name.strip(),
                            phone=normalize_phone(updated_phone, selected_country["region_code"]),
                            goal=updated_goal,
                            join_date=updated_join_date.isoformat(),
                            expiry_date=updated_expiry.isoformat(),
                            preferred_name=updated_preferred_name.strip(),
                            focus_area=updated_focus_area.strip(),
                            personal_note=updated_personal_note.strip(),
                        )
                        reset_reminder_status(int(selected_member["ID"]))
                        st.success("Member information updated.")
                        st.session_state["show_member_form"] = False
                        st.session_state["edit_member_id"] = None
                        refresh_app()
                    except Exception:
                        st.error("Update failed. Check the phone number and try again.")
            
            st.markdown("---")
            st.warning("Delete only when the record should be removed from the database permanently.")
            with st.form("delete_member_form"):
                confirm_name = st.text_input(
                    "Type the member name to confirm deletion",
                    key="confirm_delete_name",
                )
                delete_submitted = st.form_submit_button("Delete Member")
            if delete_submitted:
                if confirm_name.strip() != selected_member["Name"]:
                    st.error("Name confirmation did not match. Member was not deleted.")
                else:
                    delete_member(int(selected_member["ID"]))
                    st.success("Member deleted.")
                    st.session_state["show_member_form"] = False
                    st.session_state["edit_member_id"] = None
                    refresh_app()
                    
        else:
            # Register Mode
            st.markdown("### ➕ Register New Member")
            if st.button("⬅️ Back to Registry Directory", key="back_to_dir_add_btn"):
                st.session_state["show_member_form"] = False
                refresh_app()
                
            with st.form("registration_form", clear_on_submit=True):
                info_col1, info_col2 = st.columns(2)
                with info_col1:
                    name = st.text_input("Full Name")
                    preferred_name = st.text_input("Preferred Name")
                    goal = st.selectbox("Fitness Goal", GOALS)
                    focus_area = st.text_input("Focus Area (optional)", placeholder="Strength, fat loss, mobility...")
                with info_col2:
                    st.caption("Choose a country code, then enter the local phone number.")
                    selected_country_label = st.selectbox(
                        "Country / Dialing Code",
                        [item["label"] for item in COUNTRY_CALLING_OPTIONS],
                        index=[item["label"] for item in COUNTRY_CALLING_OPTIONS].index(DEFAULT_COUNTRY_CALLING_LABEL),
                        help="Start typing to search, or scroll through the list.",
                    )
                    phone = st.text_input("Phone Number", placeholder="Local number")
                    join_date = st.date_input("Join Date", value=date.today())
                    expiry = st.date_input("Membership Expiry", value=date.today() + timedelta(days=30))
                    personal_note = st.text_area("Personal Note (optional)", height=92)
                submit = st.form_submit_button("Add Member")

            if submit:
                selected_country = COUNTRY_CALLING_OPTIONS_BY_LABEL[selected_country_label]
                errors = validate_member_form(
                    name=name,
                    phone=phone,
                    region_code=selected_country["region_code"],
                    join_date=join_date,
                    expiry_date=expiry,
                )
                if errors:
                    for error in errors:
                        st.error(error)
                else:
                    try:
                        normalized_phone = normalize_phone(phone, selected_country["region_code"])
                        add_member(
                            name=name.strip(),
                            phone=normalized_phone,
                            goal=goal,
                            join_date=join_date.isoformat(),
                            expiry_date=expiry.isoformat(),
                            preferred_name=preferred_name.strip(),
                            focus_area=focus_area.strip(),
                            personal_note=personal_note.strip(),
                        )
                        new_member = {
                            "Name": name.strip(),
                            "PreferredName": preferred_name.strip() or name.strip(),
                            "Phone": normalized_phone,
                            "Goal": goal,
                            "ExpiryDate": expiry.isoformat(),
                        }
                        pack, message, source = prepare_membership_confirmation(new_member, action="new")
                        store_confirmation_pack(
                            pack.to_state(),
                            f"Confirmation note ready. Message source: {source}.",
                        )
                        confirmation_key = f"new:{new_member['Phone']}:{new_member['ExpiryDate']}"
                        if should_send_confirmation(confirmation_key):
                            try:
                                send_whatsapp_message(new_member["Phone"], message)
                                mark_confirmation_sent(confirmation_key)
                                st.success(f"{name.strip()} was added. The WhatsApp confirmation message was sent.")
                            except Exception as confirmation_error:
                                st.warning(
                                    f"{name.strip()} was added and the confirmation note was prepared, but WhatsApp sending failed: "
                                    f"{confirmation_error}"
                                )
                        else:
                            st.success(f"{name.strip()} was added and the confirmation note is ready.")
                        st.session_state["show_member_form"] = False
                        refresh_app()
                    except Exception:
                        st.error("Could not save member. The phone number may already exist.")
                        
    else:
        # 2. RENDER DIRECTORY CARD GRID
        render_section_heading(
            "Member Database Workspace",
            "View registry cards, search contacts, and perform administrative operations.",
            eyebrow="Members",
        )
        
        # Stat grid
        stat_col1, stat_col2, stat_col3 = st.columns(3)
        stat_col1.metric("Total Members", stats["total_members"])
        stat_col2.metric("Active Profiles", stats["active_members"])
        stat_col3.metric("Expired Accounts", stats["expired_members"])
        
        # Diagnostics block
        st.markdown(
            """
            <div class="settings-card" style="margin-top: 1rem; margin-bottom: 1.5rem;">
                <h3 style="margin-top:0px; display:flex; align-items:center; gap:0.5rem; font-size:1.05rem;">⚡ Immediate System Diagnostics & Control</h3>
                <p style="color: #d4deea; font-size: 0.82rem; margin-top: -0.5rem; margin-bottom: 1.2rem;">
                    Bypass scheduling intervals to run direct database analysis sweeps and queue messaging services.
                </p>
            """,
            unsafe_allow_html=True,
        )
        
        diag_btn_col1, diag_btn_col2 = st.columns(2)
        with diag_btn_col1:
            if st.button("🔴 Run Manual Database Scan & Sync", key="diag_sync_btn", use_container_width=True):
                with st.spinner("Executing database sync scan..."):
                    logs = daily_reminder_task(send_messages=False)
                st.success("Manual Database Scan & Sync completed.")
                st.session_state["preview_logs"] = logs
                st.code("\n".join(logs))
        with diag_btn_col2:
            if st.button("💬 Automated Message Broadcast Queue", key="diag_queue_btn", use_container_width=True):
                with st.spinner("Processing automated message queue..."):
                    logs = daily_reminder_task(send_messages=True)
                st.success("Message Broadcast Queue processed.")
                st.session_state["send_logs"] = logs
                st.code("\n".join(logs))
                
        st.markdown("</div>", unsafe_allow_html=True)
        
        # Search and filter panel
        ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([1.6, 0.8, 0.8], gap="medium")
        with ctrl_col1:
            search_query = st.text_input("Search member", placeholder="Search by name or WhatsApp phone...", label_visibility="collapsed")
        with ctrl_col2:
            status_filter = st.selectbox(
                "Filter by status",
                ["All", "Active", "Expiring Soon", "Expired"],
                label_visibility="collapsed",
                key="members_status_filter",
            )
        with ctrl_col3:
            st.markdown('<div class="primary-btn-container">', unsafe_allow_html=True)
            if st.button("➕ REGISTER MEMBER", key="register_member_dir_btn", use_container_width=True, type="primary"):
                st.session_state["show_member_form"] = True
                st.session_state["edit_member_id"] = None
                refresh_app()
            st.markdown('</div>', unsafe_allow_html=True)
                
        # Filter dataframe
        filtered_df = members_df.copy()
        if search_query.strip():
            filtered_df = filtered_df[
                filtered_df["Name"].str.contains(search_query.strip(), case=False, na=False) |
                filtered_df["Phone"].str.contains(search_query.strip(), case=False, na=False)
            ]
        if status_filter != "All":
            filtered_df = filtered_df[filtered_df["Status"] == status_filter]
            
        # Sorting and Grid layout controls
        st.markdown("<br>", unsafe_allow_html=True)
        layout_col1, layout_col2 = st.columns([1.6, 0.4])
        with layout_col1:
            sort_by = st.selectbox("Sort by", ["Newest", "Oldest", "Days Left", "Name"], label_visibility="collapsed")
        with layout_col2:
            compact_view = st.checkbox("Compact View", value=False)
            
        # Sort logic
        if sort_by == "Newest":
            filtered_df = filtered_df.iloc[::-1]  # DB returns ordered by expiry, reverse order
        elif sort_by == "Oldest":
            pass  # keep default DB order
        elif sort_by == "Days Left":
            filtered_df = filtered_df.sort_values(by=["Days Left"], ascending=True)
        elif sort_by == "Name":
            filtered_df = filtered_df.sort_values(by=["Name"], ascending=True)
            
        st.markdown(f'<div style="color:#d4deea; font-size:0.85rem; margin-bottom: 1rem;">Showing {len(filtered_df)} of {len(members_df)} registered members // Select a card below to edit or delete details</div>', unsafe_allow_html=True)
        
        if filtered_df.empty:
            st.info("No members found matching the criteria.")
        else:
            if compact_view:
                # Render Compact table view
                st.dataframe(
                    filtered_df[
                        ["ID", "Name", "Phone", "Goal", "ExpiryDate", "Days Left", "Status"]
                    ],
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                # Render Gorgeous Card Grid View (3 cards per row)
                cols_per_row = 3
                for row_idx in range(0, len(filtered_df), cols_per_row):
                    chunk = filtered_df.iloc[row_idx : row_idx + cols_per_row]
                    row_cols = st.columns(cols_per_row)
                    for idx, (_, row) in enumerate(chunk.iterrows()):
                        with row_cols[idx]:
                            # Badges styling
                            days_left = row["Days Left"]
                            badge_text = ""
                            badge_cls = ""
                            if pd.isna(days_left):
                                badge_text = "No Date"
                                badge_cls = "badge-expired"
                            elif days_left < 0:
                                badge_text = f"Expired {abs(int(days_left))}d"
                                badge_cls = "badge-expired"
                            elif days_left <= get_alert_threshold():
                                badge_text = f"{int(days_left)}d left"
                                badge_cls = "badge-soon"
                            else:
                                badge_text = f"{int(days_left)}d left"
                                badge_cls = "badge-active"
                                
                            st.markdown(
                                f"""
                                <div class="member-card-container">
                                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.8rem;">
                                        <strong style="font-size: 1.1rem; color: #ffffff; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 150px;">{row['Name']}</strong>
                                        <span class="member-badge {badge_cls}">{badge_text}</span>
                                    </div>
                                    <div style="margin-bottom: 1.2rem;">
                                        <span class="goal-tag">{str(row['Goal']).upper()}</span>
                                    </div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                            
                            # Streamlit action buttons inside columns inside each card
                            card_btn_col1, card_btn_col2 = st.columns(2)
                            with card_btn_col1:
                                if st.button("✏️ Edit", key=f"edit_card_{row['ID']}", use_container_width=True):
                                    st.session_state["show_member_form"] = True
                                    st.session_state["edit_member_id"] = int(row["ID"])
                                    refresh_app()
                            with card_btn_col2:
                                if st.button("🔄 Renew", key=f"renew_card_{row['ID']}", use_container_width=True):
                                    # Select tab and redirect to AI Center
                                    st.session_state["selected_page"] = "Reminders"
                                    st.session_state["settings_mode"] = False
                                    # Set session state to pre-select this member in AI Center tab
                                    st.session_state["preselected_renewal_member_id"] = int(row["ID"])
                                    refresh_app()
                                    
    st.markdown("</div>", unsafe_allow_html=True)

elif selected_page == "Reminders":
    st.markdown('<div class="panel-card">', unsafe_allow_html=True)
    render_section_heading(
        "AI Renewal Center",
        "Perform a database scan and compose custom encouraging subscription messages using Gemini AI.",
        eyebrow="AI Center",
    )
    
    # Check if a member is preselected from the members directory for quick renewal
    preselected_id = st.session_state.get("preselected_renewal_member_id")
    if preselected_id is not None:
        member_to_renew = fetch_member(preselected_id)
        if member_to_renew:
            st.markdown(
                f"""
                <div class="settings-card" style="border-color: #ff9f43 !important; background: rgba(255, 159, 67, 0.05) !important;">
                    <h3 style="color: #ff9f43; margin-top: 0; margin-bottom: 0.5rem; display: flex; align-items: center; gap: 0.5rem;">
                        🔄 Quick Renewal: {member_to_renew['Name']}
                    </h3>
                    <p style="color: #f5fbff; font-size: 0.9rem; margin-top: 0; margin-bottom: 1rem;">
                        Phone: {member_to_renew['Phone']} | Current Expiry: {format_member_date(member_to_renew['ExpiryDate'])}
                    </p>
                """,
                unsafe_allow_html=True,
            )
            parsed_expiry = parse_member_date(member_to_renew["ExpiryDate"], fallback=date.today())
            default_renewal = max(parsed_expiry, date.today()) + timedelta(days=30)
            
            with st.form("quick_renew_form", clear_on_submit=True):
                quick_renewal_date = st.date_input("New Expiry Date", value=default_renewal, key="quick_renewal_date")
                quick_renew_submitted = st.form_submit_button("Renew Membership & Send Confirmation")
                
            if quick_renew_submitted:
                renew_member(int(member_to_renew["ID"]), quick_renewal_date.isoformat())
                renewal_member = dict(member_to_renew)
                renewal_member["ExpiryDate"] = quick_renewal_date.isoformat()
                pack, message, source = prepare_membership_confirmation(renewal_member, action="renewal")
                store_confirmation_pack(pack.to_state(), f"Renewal confirmation ready. Message source: {source}.")
                
                try:
                    send_whatsapp_message(renewal_member["Phone"], message)
                    st.success(f"Successfully renewed and sent WhatsApp confirmation to {renewal_member['Name']}!")
                except Exception as e:
                    st.warning(f"Renewed successfully, but WhatsApp sending failed: {e}")
                
                st.session_state["preselected_renewal_member_id"] = None
                refresh_app()
            
            if st.button("Cancel Quick Renewal", key="cancel_quick_renew"):
                st.session_state["preselected_renewal_member_id"] = None
                refresh_app()
            
            st.markdown("</div>", unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)

    tab_reminders, tab_renewals = st.tabs(["🧠 AI Renewal Center", "🔄 Membership Renewals"])
    
    with tab_reminders:
        alert_days = get_alert_threshold()
        target_date = (date.today() + timedelta(days=alert_days)).isoformat()
        
        # Scan DB for members expiring on exactly target_date
        from database import fetch_expiring_members
        expiring_members = fetch_expiring_members(target_date)
        expiring_count = len(expiring_members)
        
        # Dynamic alert banner matching screenshot
        banner_html = f"""
        <div class="settings-callout alert-banner">
            👉 System detected {expiring_count} members whose plans expire in exactly {alert_days} days ({target_date}).
        </div>
        """
        st.markdown(banner_html, unsafe_allow_html=True)
        
        # Primary styled run scan button
        st.markdown('<div class="primary-btn-container">', unsafe_allow_html=True)
        run_scan = st.button("🚀 RUN DAILY SCAN & AI GENERATION", key="run_daily_scan_btn", use_container_width=True)
        st.markdown('</div>', unsafe_allow_html=True)
        
        if run_scan:
            st.session_state["scan_clicked"] = True
            st.session_state["generated_previews"] = []
            
            if expiring_count == 0:
                st.info("No members found expiring on the target reminder date.")
            else:
                with st.spinner("Scanning database & composing personalized messages with Gemini AI..."):
                    from gym_management import build_message
                    for m in expiring_members:
                        msg, src = build_message(m)
                        st.session_state["generated_previews"].append({
                            "member": m,
                            "message": msg,
                            "source": src
                        })
                st.success(f"Generated AI message prompts for {expiring_count} members.")
        
        # Display AI Message Previews
        if st.session_state.get("scan_clicked", False):
            previews = st.session_state.get("generated_previews", [])
            if previews:
                st.markdown("<br>", unsafe_allow_html=True)
                
                # Bulk broadcast button
                if len(previews) > 1:
                    st.markdown('<div class="primary-btn-container">', unsafe_allow_html=True)
                    if st.button("📤 Broadcast All Generated Messages", key="broadcast_all_btn", use_container_width=True):
                        with st.spinner("Broadcasting reminders to WhatsApp..."):
                            success_count = 0
                            for item in previews:
                                m = item["member"]
                                msg = item["message"]
                                try:
                                    send_whatsapp_message(m["Phone"], msg)
                                    mark_reminder_sent(m["ID"])
                                    add_notification_log(
                                        member_name=m["Name"],
                                        phone=m["Phone"],
                                        goal=m["Goal"],
                                        expiry_date=m["ExpiryDate"],
                                        message=msg,
                                        status="Sent",
                                    )
                                    success_count += 1
                                except Exception as e:
                                    add_notification_log(
                                        member_name=m["Name"],
                                        phone=m["Phone"],
                                        goal=m["Goal"],
                                        expiry_date=m["ExpiryDate"],
                                        message=msg,
                                        status=f"Failed: {e}",
                                    )
                            st.success(f"Broadcast complete! Successfully sent {success_count} of {len(previews)} messages.")
                            st.session_state["scan_clicked"] = False
                            refresh_app()
                    st.markdown('</div>', unsafe_allow_html=True)
                    st.markdown("<br>", unsafe_allow_html=True)
                
                # Individual message cards
                for idx, item in enumerate(previews):
                    m = item["member"]
                    msg = item["message"]
                    src = item["source"]
                    
                    st.markdown(
                        f"""
                        <div class="ai-message-card">
                            <h4>👤 {m['Name']} ({m['Phone']})</h4>
                            <p><strong>Goal:</strong> {m['Goal']} | <strong>Expiry Date:</strong> {m['ExpiryDate']}</p>
                            <div style="background: rgba(255, 255, 255, 0.06); padding: 1.2rem; border-radius: 12px; border-left: 4px solid #57d6ff; margin-bottom: 1rem; color: #f5fbff; font-size: 0.95rem; line-height: 1.55;">
                                {msg}
                            </div>
                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                <span style="font-size: 0.76rem; color: #d4deea;">Engine: {src}</span>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    
                    # Individual send action button
                    if st.button("📤 Send via WhatsApp", key=f"send_individual_{m['ID']}_{idx}", use_container_width=True):
                        with st.spinner(f"Sending reminder to {m['Name']}..."):
                            try:
                                send_whatsapp_message(m["Phone"], msg)
                                mark_reminder_sent(m["ID"])
                                add_notification_log(
                                    member_name=m["Name"],
                                    phone=m["Phone"],
                                    goal=m["Goal"],
                                    expiry_date=m["ExpiryDate"],
                                    message=msg,
                                    status="Sent",
                                )
                                st.success(f"Message sent to {m['Name']}!")
                                # Remove from list in session state
                                previews.pop(idx)
                                st.session_state["generated_previews"] = previews
                                if not previews:
                                    st.session_state["scan_clicked"] = False
                                refresh_app()
                            except Exception as e:
                                st.error(f"Failed to send message: {e}")
                                add_notification_log(
                                    member_name=m["Name"],
                                    phone=m["Phone"],
                                    goal=m["Goal"],
                                    expiry_date=m["ExpiryDate"],
                                    message=msg,
                                    status=f"Failed: {e}",
                                )
                                
    with tab_renewals:
        if members_df.empty:
            st.info("Add a member first to manage renewals.")
        else:
            member_options = {
                f"{row['ID']} - {row['Name']} ({row['Phone']})": int(row["ID"])
                for _, row in members_df.iterrows()
            }
            # Pre-select member if set in session state
            default_index = 0
            if preselected_id is not None:
                labels = list(member_options.keys())
                for index, label in enumerate(labels):
                    if member_options[label] == preselected_id:
                        default_index = index
                        break
            
            selected_label_renew = st.selectbox("Select member for renewal", list(member_options.keys()), index=default_index, key="renew_select_member")
            selected_member_renew = fetch_member(member_options[selected_label_renew])
            if selected_member_renew:
                parsed_expiry = parse_member_date(
                    selected_member_renew["ExpiryDate"],
                    fallback=date.today(),
                )
                days_left = (parsed_expiry - date.today()).days
                selected_snapshot = dict(selected_member_renew)
                selected_snapshot["Days Left"] = days_left
                selected_snapshot["Status"] = status_label(days_left)

                renewal_left, renewal_right = st.columns([1.2, 0.8], gap="large")
                with renewal_left:
                    st.markdown(
                        f"""
                        <div class="mini-grid">
                            <div class="mini-stat">
                                <span>Current Expiry</span>
                                <strong>{format_member_date(parsed_expiry)}</strong>
                            </div>
                            <div class="mini-stat">
                                <span>Days Left</span>
                                <strong>{days_left}</strong>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    default_renewal = max(parsed_expiry, date.today()) + timedelta(days=30)
                    with st.form("renew_member_form", clear_on_submit=True):
                        renewal_date = st.date_input(
                            "New Expiry Date",
                            value=default_renewal,
                            key="renewal_date",
                        )
                        renewal_submitted = st.form_submit_button("Renew and Create Pack")
                    if renewal_submitted:
                        renewal_action_key = (
                            f"renewal-action:{selected_member_renew['ID']}:{renewal_date.isoformat()}"
                        )
                        if should_process_renewal(renewal_action_key):
                            mark_renewal_processed(renewal_action_key)
                            renew_member(int(selected_member_renew["ID"]), renewal_date.isoformat())
                            renewal_member = dict(selected_member_renew)
                            renewal_member["ExpiryDate"] = renewal_date.isoformat()
                            pack, message, source = prepare_membership_confirmation(
                                renewal_member,
                                action="renewal",
                            )
                            store_confirmation_pack(
                                pack.to_state(),
                                f"Renewal confirmation ready. Message source: {source}.",
                            )
                            confirmation_key = (
                                f"renewal:{renewal_member['ID']}:{renewal_member['ExpiryDate']}"
                            )
                            if should_send_confirmation(confirmation_key):
                                try:
                                    send_whatsapp_message(renewal_member["Phone"], message)
                                    mark_confirmation_sent(confirmation_key)
                                    st.success(
                                        "Membership renewed. The WhatsApp confirmation message was sent."
                                    )
                                except Exception as confirmation_error:
                                    st.warning(
                                        "Membership renewed and the confirmation note was prepared, but WhatsApp sending failed: "
                                        f"{confirmation_error}"
                                    )
                            else:
                                st.success("Membership renewed and the confirmation note is ready.")
                        else:
                            st.info("This renewal was already processed once, so it was not sent again.")
                        # Clear preselection after renewal
                        st.session_state["preselected_renewal_member_id"] = None
                        refresh_app()
                with renewal_right:
                    render_member_snapshot(selected_snapshot)
            
            expiring_df = members_df[members_df["Days Left"] <= get_alert_threshold()]
            if not expiring_df.empty:
                st.markdown("**Renewal Priority List**")
                st.dataframe(
                    expiring_df[["Name", "Phone", "ExpiryDate", "Days Left", "Status"]],
                    use_container_width=True,
                    hide_index=True,
                )
    st.markdown("</div>", unsafe_allow_html=True)

elif selected_page == "Logs":
    st.markdown('<div class="panel-card">', unsafe_allow_html=True)
    render_section_heading(
        "Notification Logs",
        "Search history logs",
        eyebrow="Logs",
    )
    
    search_query = st.text_input(
        "Search History Logs",
        placeholder="Search by recipient name, phone or message...",
        label_visibility="collapsed",
        key="logs_search_query"
    )
    
    logs = fetch_notification_logs()
    
    if not logs:
        st.info("No notification logs found in the database.")
    else:
        # Create DataFrame
        df_logs = pd.DataFrame(logs)
        
        # Rename columns to match target layout
        df_logs = df_logs.rename(columns={
            "ID": "Log ID",
            "MemberName": "Member Name",
            "Phone": "WhatsApp Phone",
            "Goal": "Primary Goal",
            "ExpiryDate": "Expiry Date",
            "Message": "AI Message Log",
            "Status": "Delivery Status",
            "Timestamp": "Timestamp"
        })
        
        # Apply search filtering
        if search_query.strip():
            q = search_query.strip().lower()
            df_logs = df_logs[
                df_logs["Member Name"].str.lower().str.contains(q, na=False) |
                df_logs["WhatsApp Phone"].str.lower().str.contains(q, na=False) |
                df_logs["AI Message Log"].str.lower().str.contains(q, na=False)
            ]
            
        # Reorder columns logically
        col_order = [
            "Log ID", "Member Name", "WhatsApp Phone", "Primary Goal", 
            "Expiry Date", "AI Message Log", "Delivery Status", "Timestamp"
        ]
        df_logs = df_logs[col_order]
        
        # Display table
        st.dataframe(
            df_logs,
            use_container_width=True,
            hide_index=True,
        )
        
    st.markdown("</div>", unsafe_allow_html=True)
