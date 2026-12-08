---
name: money
description: A private money app shaped to you, built on your own laptop from your bank statements. Use when the user types /money or $money (setup, update, settings, open, demo), says "set up my money app", or asks about their own spending, balance, passbook, budget, loans or card bills.
---

# /money

Builds and runs a money app that lives on the user's laptop: a passbook (one real balance, then every payment in and out with its reason), plus only the parts they asked for at setup. Everything personal is in `profile.json` and the data folders next to this file; none of it is ever sent anywhere.

`<skill>` below is the user's money folder, and `<python>` is the Python made for it at install. Always run scripts with that Python.

**Claude Code, Codex, Antigravity.** Where this guide says "hand the work to the `money-coach` agent": in Claude Code use that agent. In Codex or Antigravity there is no such agent, so read `<skill>/agents/money-coach.md` and follow its rules yourself, exactly. Commands like `/money setup` may also come as `$money setup` or in plain words ("set up my money app"): treat them the same.

## Hard rules

- Never ask for, read, print or store a password, PIN, OTP, date of birth or full card number. Locked statements are unlocked by the user typing in their own terminal.
- Never open `statement-passwords.env` or `passwords.env`.
- Never send the user's data anywhere: no uploads, no pasting it into web tools. The phone app (if they turned it on) uploads only a locked copy, by its own script.
- Gmail and other mail tools: read-only. Never send, draft, label or delete.
- Plain words, Indian rupee grouping (₹1,25,000). One question at a time.

## /money setup

First run, or "start over". Follow `references/onboarding.md` exactly: privacy first, what they want, the feature menu with a why for every "don't want", only the facts the chosen features need, their banks, today's balance, then play it back. `"<python>" "<skill>/scripts/onboard.py"` checks the answers and writes `profile.json` (wherever the guide says `python scripts/...`, use that Python and folder). Then:

1. Tell them where to put statements: `<skill>/statements/`, named `<account id>_YYYY-MM.<ext>` (for example `HDFC-Savings_2026-11.xlsx`).
2. If any statement is a locked PDF, give them this to run in their own terminal (they type the password; you never see it):
   ```
   "<python>" "<skill>/app/run.py"
   ```
   Otherwise run `"<python>" "<skill>/app/run.py" --no-unlock` yourself.
3. Open `<skill>/dashboard.html` for them.
4. If they turned on the daily automatic update, offer to make a scheduled task for 6 AM that runs the `money-coach` agent's daily update.

## /money update

Hand the work to the `money-coach` agent: it adds new alerts from `app/inbox/` with `ingest.py`, reads app notes with `notes.py`, and rebuilds with `auto_update.py`. Report back in two or three lines: what was added, anything rejected, anything that needs the user.

## /money settings

Ask "What do you want to change?" Re-ask only that part of `references/onboarding.md`, save just those answers, and run `"<python>" "<skill>/scripts/onboard.py" <answers> --update`. Rebuild with `"<python>" "<skill>/app/build_dashboard.py"`. "Turn off streaks" is a settings change: habits off, ask why in one line.

## /money open

Open `<skill>/dashboard.html` in their browser. If it is more than a day old, say so and offer `/money update`.

## /money demo

Show the app with a made-up person before they set up their own. Run `"<python>" "<skill>/scripts/make_demo.py" priya` and open the page it prints. Arjun (loans and four cards) and Meena (no salary, UPI and cash) are there too. Their data is invented; nothing of the user's is touched.

## Money questions

For "Where did my money go?", "Can I afford ...?", "Why is my balance lower than I thought?" and the like, use the `money-coach` agent. It answers from their own `output/transactions.csv`, passbook and profile, and never guesses a number it can't find.

## For the user

`HOW-TO-USE.md` is the guide with sample questions. Point them to it after setup.
