"""Daily 6 AM update (run by the scheduled Claude task after it has added new alert emails to alerts.csv).

1. Rebuild transactions + Excel + dashboard from statements already unlocked (never touches passwords).
2. Lock the dashboard for the phone with the key in the system password store.
3. Upload to Vercel (only once publish-phone.bat has been run by hand the first time).
Each run adds one line to auto-update.log.
"""
import os, subprocess, sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LOG = HERE / "auto-update.log"
sys.path.insert(0, str(HERE))
from money_profile import load_profile, feature_on  # noqa: E402
PROFILE = load_profile()


def step(name, cmd, cwd):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")   # child output is UTF-8 (emoji in push.py crashed the cp1252 reader, 14 Nov)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, shell=isinstance(cmd, str))
    out = ((r.stdout or "") + (r.stderr or "")).strip()
    print(f"--- {name}: {'ok' if r.returncode == 0 else 'FAILED'}\n{out[-1500:]}")
    return r.returncode == 0, out


def main():
    sys.stdout.reconfigure(encoding="utf-8")   # so the 6 AM task can run it with no env prefix (security fix 2)
    results = []
    phone = feature_on(PROFILE, "phone")                                # re-tags and auto ticks live in the phone sync store
    if phone:
        ov_ok, _ = step("retags", [sys.executable, "overrides.py"], HERE); results.append(("retags", ov_ok))   # app re-tags -> json
    ok, _ = step("rebuild", [sys.executable, "run.py", "--no-unlock"], HERE); results.append(("rebuild", ok))
    if ok:
        if phone:
            tick_ok, _ = step("autotick", [sys.executable, "autotick.py"], HERE)   # fill missed habits from data
            results.append(("autotick", tick_ok))                                   # a failure here doesn't stop the upload
        if not phone:                            # phone app off: the laptop page is all there is
            results.append(("phone", "off"))
            ok = False
        else:
            ok, _ = step("lock", [sys.executable, "build_mobile.py", "--auto"], HERE); results.append(("lock", ok))
    if ok:
        if (ROOT / "my-money" / ".vercel" / "project.json").exists():
            ok, out = step("upload", "npx --yes vercel@latest deploy --prod --yes", ROOT / "my-money")
            results.append(("upload", ok))
            if ok:
                pok, _ = step("push", [sys.executable, "push.py", "--morning"], HERE)   # phone notification (skipped if none subscribed)
                results.append(("push", pok))
        else:
            results.append(("upload", "skipped: run publish-phone.bat once first"))
    line = f"{datetime.now():%Y-%m-%d %H:%M}  " + "  ".join(f"{n}={'ok' if v is True else 'FAILED' if v is False else v}" for n, v in results)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line)
    sys.exit(0 if all(v is not False for _, v in results) else 1)


if __name__ == "__main__":
    main()
