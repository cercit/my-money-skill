"""Read what you hold from the newest unlocked CDSL statement (statements\\unlocked\\CDSL-CAS_YYYY-MM.pdf)
and write output\\holdings.json {as_of, total, source, items:[{type, name, units, price, value, cost}]}.

The sum of the rows must match the statement's own "Total Portfolio Value", or nothing is written.
investments.collect() calls refresh() on every build, so the morning run keeps it current.
Run by hand:  python cas_holdings.py
"""
import json, re, sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
UNLOCKED = HERE.parent / "statements" / "unlocked"
OUT = HERE.parent / "output" / "holdings.json"

ROW = re.compile(r"(IN[A-Z0-9]{10})!*\s+(.+?)\s+([\d,]+\.\d+)\s+--\s+--\s+--\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)", re.S)
num = lambda s: float(s.replace(",", ""))


def _name(raw, isin):
    n = re.sub(r"\s*-\s*", "-", re.sub(r"\s+", " ", raw).strip())
    if isin.startswith("INF") and "#" in n:          # "ABSL AMC LTD#ABSL MF-ABSL FLEXI CAP FUND-DIRECT-GROWTH"
        n = n.split("#", 1)[1]
        n = re.sub(r"^[A-Z ]+MF-", "", n)
    n = re.sub(r"\s*#?\s*EQUITY SHARES$", "", n).replace("#", " ").strip()
    return re.sub(r"\s+", " ", n).title().replace("-Direct-Growth", " (Direct, Growth)")


def read(pdf_path):
    from pypdf import PdfReader
    text = "\n".join((p.extract_text() or "") for p in PdfReader(str(pdf_path)).pages)
    total = re.search(r"T\s?otal Portfolio Value\s+([\d,]+\.\d+)", text)
    as_of = re.search(r"HOLDING STATEMENT AS ON (\d{2}-\d{2}-\d{4})", text)
    if not total or not as_of:
        raise ValueError("total or date not found")
    items = []
    for part in text.split("HOLDING STATEMENT AS ON")[1:]:
        part = part.split("Portfolio Value")[0]
        for isin, name, bal, free, price, value in ROW.findall(part):
            name = re.sub(r"^.*Value \(.\)\s*", "", name, flags=re.S)   # drop the table header if it got caught
            items.append({"type": "Mutual funds" if isin.startswith("INF") else "Shares", "isin": isin,
                          "name": _name(name, isin), "units": num(bal), "price": num(price), "value": num(value), "cost": None})
    want = num(total.group(1))
    got = round(sum(i["value"] for i in items), 2)
    if abs(got - want) > 1:
        raise ValueError(f"rows add up to {got}, statement says {want}")
    items.sort(key=lambda i: (i["type"], -i["value"]))
    return {"as_of": datetime.strptime(as_of.group(1), "%d-%m-%Y").date().isoformat(), "total": want,
            "source": Path(pdf_path).name, "note": "Demat holdings from the CDSL statement. NPS is not in this statement.",
            "items": items}


def refresh():
    """Re-read only when a newer statement than the saved one exists. Returns the holdings or None."""
    pdfs = sorted(UNLOCKED.glob("CDSL-CAS_*.pdf"))
    if not pdfs:
        return None
    newest = pdfs[-1]
    if OUT.exists():
        try:
            cur = json.loads(OUT.read_text(encoding="utf-8"))
            if cur.get("source") == newest.name:
                return cur
        except ValueError:
            pass
    data = read(newest)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    d = refresh()
    if not d:
        print("No unlocked CDSL statement yet.")
    else:
        print(f"{d['source']}: as on {d['as_of']}, total {d['total']:,.2f}, {len(d['items'])} rows")
        for i in d["items"]:
            print(f"  {i['type']:<13} {i['name'][:48]:<48} {i['units']:>10} {i['value']:>12,.2f}")
