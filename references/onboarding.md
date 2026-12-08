# The setup interview (`/money setup`)

An interview, not a form. Ask **one question at a time**, in plain words, and wait for the answer. Every question accepts "skip". Never ask for a password, PIN, OTP, date of birth or full card number, and never write one down if the user offers it.

Keep the answers in `setup_answers.json` next to `profile.json` (never inside the repo folder). The shape is in the docstring of `scripts/onboard.py`.

## 1. Privacy first

Say this, then ask if they are happy to go on:

> Your money data stays on this laptop. I won't ask for any passwords: statement passwords go in a file only you type into. Nothing is sent anywhere unless you turn on the phone app later. Shall we go on?

If they say no, stop. Write nothing. Otherwise `"privacy_ok": true`.

## 2. What do you want?

Ask it open: "What do you want this to do for you?" If they are stuck, offer these as examples, not a menu:

- stop overspending on food delivery
- clear my credit cards
- know where my salary goes
- save ₹50,000 for a bike
- catch payments I forgot

Save their own words in `wants`. From them pick a `goal`: `debt` (clearing loans or cards), `safety` (a cushion), `overspend` (spending less), or `save` (saving for something). If unclear, ask once; if still unclear, skip.

## 3. The feature menu

Go through the features one at a time. For each: want, don't want, or not sure. Suggest the answer their wants point to.

| Key | Say it as | Starts |
|---|---|---|
| passbook | A passbook: your balance, every payment in and out with its reason | always on |
| gaps | A missing-money check: when the bank balance and your alerts don't match | on |
| budget | A monthly budget | on |
| debt | A debt plan: loans, cards, which to pay off first | on |
| cards | Card due dates | on |
| habits | Daily habits and streaks | on |
| nudges | Spending nudges, and one kind of spend to pause | on |
| investments | Investments and credit score | off |
| phone | The app on your phone | off |
| daily_update | An automatic update every morning | off |

**For every "don't want", ask why in one line** ("What puts you off it?") and save their answer as `why`. They may say skip. The why matters: "streaks feel childish" turns habits off *and* makes all the wording plain. If they don't want the passbook, say it is the core of the app and stays, then move on.

"Not sure" keeps the starting value. Say they can change it later with `/money settings`.

## 4. Only the facts the chosen features need

Ask only for the facts below whose feature is on. One at a time; "skip" is always fine.

| Fact | Ask when on | Question |
|---|---|---|
| salary (amount, day, employer_words) | budget | How much reaches your bank each month, on which day, and what does the credit line say? |
| other_income | budget | Any other money coming in each month? |
| fixed (name, amount) | budget | Fixed bills each month: rent, school fees, subscriptions? |
| rent_monthly | budget | Rent you pay in cash, if any? |
| save_target | budget | How much would you like to save each month? |
| loans (name, emi, emi_day, ends, owed) | debt or budget | Any loans? For each: EMI, which day, when it ends, how much is left. |
| cards (name, limit, owed) | debt or cards | Which credit cards, their limit, and what's on them now? |
| main_card, card_cap | cards or habits | Which card do you use most, and how much a month is fine on it? |
| daily_limit | budget, habits or nudges | What is a normal day's spend for food, travel and shopping? |
| emergency_target | budget or habits | How big a cushion do you want for emergencies? |
| pause (label, payees) | nudges | One kind of spend you'd like to pause, and the names it shows as (Swiggy, Zomato...)? |
| own_words | always | Your name as it shows in transfers, and your other accounts, so moving your own money isn't counted as income. |

Amounts can be typed as they say them: "₹60,000", "60k" and "1.5 lakh" all work.

## 5. Your banks

"Which banks and cards should I read?" For each, an `id` (short, like `HDFC-Savings`), `kind` (bank or card), and a `reader`:

- HDFC savings Excel: `hdfc_xls`; HDFC card PDF: `hdfccc_pdf`; HSBC: `hsbc_pdf`; AMEX: `amex_pdf`; slice: `slice_pdf`; Axis card: `axis_pdf`
- any other bank: `csv_map` (they download the statement as CSV or Excel) or `generic_pdf`

For a card, the last 4 digits help match alerts (`last4`). Ask which bank account their salary goes into (`main_bank`); otherwise the first bank is used.

## 6. Starting balance

"What is your bank balance right now?" That becomes the passbook's starting point (`start_balance`, today's date). If they skip, the passbook starts from their first statement.

## 7. Play it back, then build

Run:

```
python scripts/onboard.py setup_answers.json --check
```

If it prints "Not saved: ...", ask that one question again. Otherwise read the play-back to them in your own words ("You want X and Y. You don't want Z because ..."). Ask "Anything wrong?" Fix, re-check, then:

```
python scripts/onboard.py setup_answers.json
```

Then delete `setup_answers.json` and build the app.

## Changing your mind (`/money settings`)

Ask "What do you want to change?", re-ask only that part, save just those answers, and run with `--update`. Everything not answered stays as it was.
