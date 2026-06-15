from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any


DB_PATH = Path(__file__).with_name("gym_database.db")


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_database() -> None:
    with closing(get_connection()) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS MEMBER (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                Name TEXT NOT NULL,
                Phone TEXT NOT NULL UNIQUE,
                Goal TEXT NOT NULL,
                JoinDate TEXT NOT NULL,
                ExpiryDate TEXT NOT NULL,
                ReminderSent TEXT NOT NULL DEFAULT 'No'
            )
            """
        )
        existing_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(MEMBER)").fetchall()
        }
        if "PreferredName" not in existing_columns:
            connection.execute("ALTER TABLE MEMBER ADD COLUMN PreferredName TEXT DEFAULT ''")
        if "FocusArea" not in existing_columns:
            connection.execute("ALTER TABLE MEMBER ADD COLUMN FocusArea TEXT DEFAULT ''")
        if "PersonalNote" not in existing_columns:
            connection.execute("ALTER TABLE MEMBER ADD COLUMN PersonalNote TEXT DEFAULT ''")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS APP_SETTINGS (
                SettingKey TEXT PRIMARY KEY,
                SettingValue TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS NOTIFICATION_LOG (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                MemberName TEXT NOT NULL,
                Phone TEXT NOT NULL,
                Goal TEXT NOT NULL,
                ExpiryDate TEXT NOT NULL,
                Message TEXT NOT NULL,
                Status TEXT NOT NULL,
                Timestamp TEXT NOT NULL
            )
            """
        )
        connection.commit()


def get_setting(key: str, default: str = "") -> str:
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT SettingValue FROM APP_SETTINGS WHERE SettingKey = ?",
            (key,),
        ).fetchone()

    return str(row[0]) if row else default


def set_setting(key: str, value: str) -> None:
    with closing(get_connection()) as connection:
        connection.execute(
            """
            INSERT INTO APP_SETTINGS (SettingKey, SettingValue)
            VALUES (?, ?)
            ON CONFLICT(SettingKey) DO UPDATE SET SettingValue = excluded.SettingValue
            """,
            (key, value),
        )
        connection.commit()


def delete_setting(key: str) -> None:
    with closing(get_connection()) as connection:
        connection.execute("DELETE FROM APP_SETTINGS WHERE SettingKey = ?", (key,))
        connection.commit()


def add_member(
    *,
    name: str,
    phone: str,
    goal: str,
    join_date: str,
    expiry_date: str,
    preferred_name: str = "",
    focus_area: str = "",
    personal_note: str = "",
) -> None:
    with closing(get_connection()) as connection:
        connection.execute(
            """
            INSERT INTO MEMBER (Name, Phone, Goal, JoinDate, ExpiryDate, PreferredName, FocusArea, PersonalNote)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name, phone, goal, join_date, expiry_date, preferred_name, focus_area, personal_note),
        )
        connection.commit()


def update_member(
    *,
    member_id: int,
    name: str,
    phone: str,
    goal: str,
    join_date: str,
    expiry_date: str,
    preferred_name: str = "",
    focus_area: str = "",
    personal_note: str = "",
) -> None:
    with closing(get_connection()) as connection:
        connection.execute(
            """
            UPDATE MEMBER
            SET Name = ?, Phone = ?, Goal = ?, JoinDate = ?, ExpiryDate = ?, PreferredName = ?, FocusArea = ?, PersonalNote = ?
            WHERE ID = ?
            """,
            (name, phone, goal, join_date, expiry_date, preferred_name, focus_area, personal_note, member_id),
        )
        connection.commit()


def fetch_members() -> list[dict[str, Any]]:
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """
            SELECT ID, Name, Phone, Goal, JoinDate, ExpiryDate, ReminderSent, PreferredName, FocusArea, PersonalNote
            FROM MEMBER
            ORDER BY date(ExpiryDate) ASC, Name ASC
            """
        ).fetchall()

    return [dict(row) for row in rows]


def fetch_member(member_id: int) -> dict[str, Any] | None:
    with closing(get_connection()) as connection:
        row = connection.execute(
            """
            SELECT ID, Name, Phone, Goal, JoinDate, ExpiryDate, ReminderSent, PreferredName, FocusArea, PersonalNote
            FROM MEMBER
            WHERE ID = ?
            """,
            (member_id,),
        ).fetchone()

    return dict(row) if row else None


def fetch_expiring_members(target_date: str) -> list[dict[str, Any]]:
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """
            SELECT ID, Name, Phone, Goal, JoinDate, ExpiryDate, ReminderSent, PreferredName, FocusArea, PersonalNote
            FROM MEMBER
            WHERE ExpiryDate = ? AND ReminderSent = 'No'
            ORDER BY Name ASC
            """,
            (target_date,),
        ).fetchall()

    return [dict(row) for row in rows]


def mark_reminder_sent(member_id: int) -> None:
    with closing(get_connection()) as connection:
        connection.execute(
            "UPDATE MEMBER SET ReminderSent = 'Yes' WHERE ID = ?",
            (member_id,),
        )
        connection.commit()


def reset_reminder_status(member_id: int) -> None:
    with closing(get_connection()) as connection:
        connection.execute(
            "UPDATE MEMBER SET ReminderSent = 'No' WHERE ID = ?",
            (member_id,),
        )
        connection.commit()


def renew_member(member_id: int, new_expiry_date: str) -> None:
    with closing(get_connection()) as connection:
        connection.execute(
            """
            UPDATE MEMBER
            SET ExpiryDate = ?, ReminderSent = 'No'
            WHERE ID = ?
            """,
            (new_expiry_date, member_id),
        )
        connection.commit()


def delete_member(member_id: int) -> None:
    with closing(get_connection()) as connection:
        connection.execute("DELETE FROM MEMBER WHERE ID = ?", (member_id,))
        connection.commit()


def add_notification_log(
    *,
    member_name: str,
    phone: str,
    goal: str,
    expiry_date: str,
    message: str,
    status: str,
) -> None:
    from datetime import datetime
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with closing(get_connection()) as connection:
        connection.execute(
            """
            INSERT INTO NOTIFICATION_LOG (MemberName, Phone, Goal, ExpiryDate, Message, Status, Timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (member_name, phone, goal, expiry_date, message, status, timestamp),
        )
        connection.commit()


def fetch_notification_logs() -> list[dict[str, Any]]:
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """
            SELECT ID, MemberName, Phone, Goal, ExpiryDate, Message, Status, Timestamp
            FROM NOTIFICATION_LOG
            ORDER BY ID DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]
