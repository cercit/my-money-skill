# Trying My Money (for testers)

Thank you for trying this. It takes about 20 minutes. Please do it **on your own, without asking for help**. Where you get stuck or confused is exactly what I need to know, so say it out loud as you go.

## What you need

- A Windows laptop with **Claude Code** (desktop app or terminal) and a Claude account
- **Python 3.10 or newer** (python.org, tick "Add to PATH")
- **Git** and the **GitHub CLI** (`gh`), signed in: run `gh auth login` once
- Access to the repo: accept the GitHub invite in your email first

## Steps

1. Open PowerShell and run:
   ```
   gh repo clone cercit/my-money-skill "$HOME\.claude\skills\money"; python "$HOME\.claude\skills\money\scripts\setup.py"
   ```
2. Open Claude and type `/money demo`. Look around the made-up person's app.
3. Type `/money setup` and answer the questions. Say "skip" to anything you don't want to share.
4. Download one bank statement (CSV or Excel is easiest) and put it in the folder Claude tells you. Ask Claude to build your app, then `/money open`.
5. Ask Claude two questions from `HOW-TO-USE.md`, for example "Where did my money go this week?"

## Your data

Everything stays on your laptop. You are never asked for a password; if a statement is locked, you type its password into your own terminal. Nothing of yours is sent to me. To remove everything afterwards, delete `%USERPROFILE%\.claude\skills\money` and `%USERPROFILE%\.claude\agents\money-coach.md`.

## Afterwards, tell me

1. Where did you get stuck, and for how long?
2. Was any question confusing or too personal?
3. Did the app show anything wrong about your money?
4. Would you use it every day? Why or why not?
