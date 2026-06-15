# Gym Manager Pro

A gym management app built with Python, Streamlit, and SQLite.

## Features

- Register gym members
- Track expiry dates and active memberships
- Generate branded confirmation PDFs and matching promo cards
- Highlight members whose plans are expiring soon
- Preview renewal reminder messages
- Optionally generate reminder text with Gemini AI
- Optionally send WhatsApp reminders from the CLI
- Run automatic daily reminder scheduling without an extra scheduler package

## Project Files

- `gym_app.py` - Streamlit dashboard
- `gym_management.py` - reminder automation script
- `auto_reminder_service.py` - automatic daily reminder scheduler
- `database.py` - database setup and queries
- `gym_database.db` - SQLite database

## Install

```bash
pip install -r requirements.txt
```

## Run the Dashboard

```bash
streamlit run gym_app.py
```

New-member and renewal actions now create:

- a branded confirmation PDF
- a matching promo card image for sharing

## Run Reminder Preview

```bash
python gym_management.py
```

## Send Real WhatsApp Reminders

```bash
python gym_management.py --send
```

## Run Automatic Daily Sending

```bash
python auto_reminder_service.py --time 09:00
```

## Run Automatic Daily Preview Only

```bash
python auto_reminder_service.py --time 09:00 --preview
```

## Optional AI Setup

Set your Gemini API key before running reminders:

```bash
set GEMINI_API_KEY=your_api_key_here
```

If no API key is configured, the project falls back to a built-in reminder template.

## Notes About Sending

- Enter member phone numbers as valid Indian mobile numbers. The app stores them with `+91` automatically.
- If WhatsApp Web sending is unavailable, the app now shows a clearer error instead of failing silently.
- Confirmation packs are saved in `outputs/confirmation_packs/`.

## Important

For automatic sending to work, the computer must stay on, the terminal must stay open, and WhatsApp Web/browser automation must be allowed by `pywhatkit`.
