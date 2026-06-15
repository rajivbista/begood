from __future__ import annotations

import argparse
import time
from datetime import datetime, timedelta

from gym_management import daily_reminder_task


def run_job(days_before: int, send_messages: bool, sleep_seconds: int) -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] Running scheduled reminder job...")
    logs = daily_reminder_task(
        days_before=days_before,
        send_messages=send_messages,
        sleep_seconds=sleep_seconds,
    )
    for line in logs:
        print(line)
    print("-" * 60)


def parse_daily_time(value: str) -> tuple[int, int]:
    try:
        parsed = datetime.strptime(value, "%H:%M")
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "Time must use 24-hour HH:MM format, for example 09:00."
        ) from error
    return parsed.hour, parsed.minute


def compute_next_run(now: datetime, hour: int, minute: int) -> datetime:
    next_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if next_run <= now:
        next_run += timedelta(days=1)
    return next_run


def sleep_until(target: datetime) -> None:
    while True:
        remaining_seconds = (target - datetime.now()).total_seconds()
        if remaining_seconds <= 0:
            return
        time.sleep(min(30, max(1, int(remaining_seconds))))


def main() -> None:
    parser = argparse.ArgumentParser(description="Automatic daily reminder service.")
    parser.add_argument(
        "--time",
        default="09:00",
        type=parse_daily_time,
        metavar="HH:MM",
        help="24-hour time to run the reminder every day, fallback to 09:00.",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Run in preview mode without sending WhatsApp messages.",
    )
    args = parser.parse_args()

    from database import get_setting

    send_messages = not args.preview
    mode = "preview mode" if args.preview else "live sending mode"
    print(f"Automatic reminder service started in {mode}.")
    print("Looking up scheduling configuration in database...")
    print("Keep this terminal open while the service is running.")
    print("-" * 60)

    last_triggered_time = None

    try:
        while True:
            # 1. Dynamically read configurations from DB in every loop cycle
            db_execution_time = get_setting("execution_time", "08:00")
            db_scan_frequency = get_setting("scan_frequency", "Every 12 Hours")
            db_days_before = get_setting("gym_alert_days_threshold", "3")
            db_sleep_seconds = get_setting("whatsapp_post_send_delay", "3")

            try:
                days_before = int(db_days_before)
            except ValueError:
                days_before = 3

            try:
                sleep_seconds = int(db_sleep_seconds)
            except ValueError:
                sleep_seconds = 3

            # Parse execution time from DB, fall back to arg if DB lookup fails
            try:
                hour, minute = parse_daily_time(db_execution_time)
            except Exception:
                hour, minute = args.time

            now = datetime.now()
            todays_base_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            
            # Calculate offset based on scan frequency setting
            hours_offset = 24
            if "12 Hours" in db_scan_frequency:
                hours_offset = 12
            elif "6 Hours" in db_scan_frequency:
                hours_offset = 6
            elif "4 Hours" in db_scan_frequency:
                hours_offset = 4
                
            all_possible_runs = []
            for day_offset in [-1, 0, 1]:
                base = todays_base_run + timedelta(days=day_offset)
                for step in range(0, 24, hours_offset):
                    all_possible_runs.append(base + timedelta(hours=step))
                    
            all_possible_runs.sort()
            
            upcoming_runs = [r for r in all_possible_runs if r > now]
            next_run_target = upcoming_runs[0] if upcoming_runs else (now + timedelta(hours=1))
            
            past_runs = [r for r in all_possible_runs if r <= now]
            latest_past_run = past_runs[-1] if past_runs else None
            
            if latest_past_run and (last_triggered_time is None or last_triggered_time < latest_past_run):
                run_job(
                    days_before=days_before,
                    send_messages=send_messages,
                    sleep_seconds=sleep_seconds,
                )
                last_triggered_time = now
                print(f"Job completed. Waiting for next schedule...")
                print("-" * 60)
                
            state_key = (next_run_target, db_scan_frequency, days_before, sleep_seconds)
            if 'last_state_key' not in locals() or last_state_key != state_key:
                print(f"Schedule updated:")
                print(f" - Next run: {next_run_target:%Y-%m-%d %H:%M:%S}")
                print(f" - Frequency: {db_scan_frequency}")
                print(f" - Alert Threshold: {days_before} days")
                print(f" - WhatsApp delay: {sleep_seconds} seconds")
                print("-" * 60)
                last_state_key = state_key
                
            time.sleep(10)
            
    except KeyboardInterrupt:
        print("Automatic reminder service stopped.")


if __name__ == "__main__":
    main()
