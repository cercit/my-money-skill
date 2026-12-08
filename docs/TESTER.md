# Trying My Money (for testers)

Thank you for trying this. It takes about 20 minutes. Please do it **on your own, without asking for help**. Where you get stuck or confused is exactly what I need to know, so say it out loud as you go.

## What you need

- A Windows or Mac laptop with **Claude Code**, **Codex** or **Antigravity**
- **Python 3.10 or newer** from python.org (Windows: tick "Add to PATH"; Mac: the built-in python3 is too old)
- **Git** (Mac: `xcode-select --install`) and the **GitHub CLI** (`gh`), signed in: run `gh auth login` once
- Access to the repo: accept the GitHub invite in your email first

## Steps

1. Install. **Windows** (PowerShell):
   ```
   gh repo clone cercit/my-money-skill "$HOME\my-money"; python "$HOME\my-money\scripts\setup.py"
   ```
   **Mac** (Terminal):
   ```
   gh repo clone cercit/my-money-skill ~/my-money && python3 ~/my-money/scripts/setup.py
   ```
   Setup adds the money skill to whichever of Claude Code, Codex and Antigravity you have, and tells you how to start in each.
2. Open your AI tool and start the demo (`/money demo` in Claude Code, `$money demo` in Codex, "show the money demo" in Antigravity). Look around the made-up person's app.
3. Start setup (`/money setup`, `$money setup`, or "set up my money app") and answer the questions. Say "skip" to anything you don't want to share.
4. Download one bank statement (CSV or Excel is easiest) and put it in the folder Claude tells you. Ask it to build your app, then open it.
5. Ask two questions from `HOW-TO-USE.md`, for example "Where did my money go this week?"

## Your data

Everything stays on your laptop. You are never asked for a password; if a statement is locked, you type its password into your own terminal. Nothing of yours is sent to me. To remove everything afterwards, delete the `my-money` folder in your home folder and the `money` skill folder(s) setup listed.

## Afterwards, tell me

1. Where did you get stuck, and for how long?
2. Was any question confusing or too personal?
3. Did the app show anything wrong about your money?
4. Would you use it every day? Why or why not?
5. Which laptop (Windows or Mac) and which AI tool did you use?
