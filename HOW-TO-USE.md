# How to use My Money

A money app that lives on your laptop and is shaped to what you want. Claude builds it, keeps it up to date, and answers your questions from your own bank data. Nothing leaves your laptop, and you are never asked for a password.

## First day

Works on Windows and Mac, with Claude Code, Codex or Antigravity. Below, commands are written the Claude Code way; in the other tools start them like this:

| Tool | To start setup | Other commands |
|---|---|---|
| Claude Code | `/money setup` | `/money demo`, `/money update`, `/money settings`, `/money open` |
| Codex | `$money setup` | `$money demo`, `$money update` ... |
| Antigravity | say "set up my money app" | "show the money demo", "update my money app" ... |

1. **Install.** **Windows** (PowerShell):
   ```
   gh repo clone cercit/my-money-skill "$HOME\my-money"; python "$HOME\my-money\scripts\setup.py"
   ```
   **Mac** (Terminal):
   ```
   gh repo clone cercit/my-money-skill ~/my-money && python3 ~/my-money/scripts/setup.py
   ```
   Setup adds the money skill to whichever of Claude Code, Codex and Antigravity you have, and tells you how to start in each.
   Want to look first? Type `/money demo` in Claude to see the app with a made-up person's money.
2. **Set it up.** Open Claude and type `/money setup`. Claude asks what you want, what you don't want and why, and a few facts. Say "skip" to anything.
3. **Add statements.** Download your bank and card statements and put them in the `statements` folder inside your `my-money` folder (in your home folder), named like `HDFC-Savings_2026-11.xlsx`. If a PDF is locked, Claude gives you a command to run in your own terminal, and you type the password there yourself.
4. **Open the app.** Type `/money open`.

## Every day

Nothing. If you turned on the daily update, it runs at 6 AM. Or type `/money update` whenever you like.

## Things to ask Claude

- Where did my money go this week?
- Why is my balance ₹2,000 lower than I thought?
- Can I afford ₹5,000 for a trip?
- Show my passbook for November.
- What did I spend on travel this month?
- Which card is due next?
- How much have I spent on food delivery since the 1st?
- Turn off streaks.

## Changing your mind

Type `/money settings`. Claude asks "What do you want to change?" and asks again only about that part. Everything else stays as it was. Turning something off removes it from the app; the passbook always stays.

## When the passbook says "Not on record"

Your bank balance and your alerts don't add up: some money moved without an alert. Tell Claude what it was ("that was rent paid in cash") or say "unknown". It won't ask again.

## When Claude asks about a payment

If a payment's reason isn't clear, Claude first looks for a matching receipt in your files. If there isn't one, it asks you one question, for example "On 3 Dec, ₹450 went to A KUMAR. What was it for?" Answer in a few words.

## Your data

- It is all in the `my-money` folder in your home folder: your profile, your statements, and the built app.
- To remove everything, delete that folder and the `money` skill folder(s) setup listed (for Claude Code also `.claude/agents/money-coach.md`).
