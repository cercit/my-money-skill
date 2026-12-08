# My Money

A skill (plus an agent for Claude Code) that builds a private money app on your own laptop, shaped to what you want. Works on Windows and Mac, with Claude Code, Codex or Antigravity.

Start setup (`/money setup` in Claude Code) and the AI interviews you: what you want, what you don't want and why. It then builds only those parts from your own bank statements. At its core is a **passbook**: one real balance, then every payment in and out with its reason.

## What it can do

- **Passbook**, always on, plus a missing-money check when your balance and alerts don't add up
- Monthly budget, debt plan, card due dates
- Daily habits and streaks, spending nudges, one kind of spending to pause
- Investments and credit score (off unless you turn them on)
- A daily update at 6 AM, and answers to questions like "Where did my money go this week?"

## Levels

1. **Laptop only.** The app is a page on your laptop. This is the default, and the only level testers try for now.
2. **Phone.** A locked copy of the app on your phone. *Setup steps not written yet.*
3. **Phone + sync.** Habit ticks and notes sync between phone and laptop. *Setup steps not written yet.*

## Privacy

- Your data stays on your laptop. Nothing is sent anywhere unless you turn on the phone app, and that sends only a locked copy.
- You are never asked for a password. Locked statements are opened by you typing the password into your own terminal.
- Mail access, if you use it, is read-only.

It tracks and nudges. It is **not investment or financial advice**.

## Start

- [HOW-TO-USE.md](HOW-TO-USE.md): install, first day, sample questions
- [docs/TESTER.md](docs/TESTER.md): for testers

## For contributors

`python -m pytest` must pass, and `python scripts/leak_scan.py --terms <terms file outside this repo>` must print 0 hits before every push. The pre-push hook in `.githooks/` runs both.

MIT licence.
