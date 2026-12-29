"""Run every sample through the extractor and write RESULTS.md."""
import json
import os
from pathlib import Path

from checks import approve, check, db, norm, norm_code, num
from extract import DEFAULT_MODEL, extract, extract_mode

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
TRUTH_PATH = SAMPLES_DIR / "truth.json"

con = db(":memory:")
mode = extract_mode()
model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
rows = ["| File | Wrong fields (got / expected) | Status | Flags |", "|---|---|---|---|"]

with TRUTH_PATH.open(encoding="utf-8") as f:
    truth = json.load(f)

for name, t in truth.items():
    data = (SAMPLES_DIR / name).read_bytes()
    mime = "application/pdf" if name.endswith(".pdf") else "image/jpeg"
    try:
        inv = extract(data, mime)
    except Exception as e:
        rows.append(f"| {name} | ERROR: {e} | - | - |")
        continue
    bad = []
    for f_name in ("vendor", "invoice_number", "invoice_date", "subtotal", "tax", "total"):
        if f_name in ("subtotal", "tax", "total"):
            same = num(inv[f_name]) == num(t[f_name])
        elif f_name == "invoice_number":
            same = norm_code(inv[f_name]) == norm_code(t[f_name])
        else:
            same = norm(inv[f_name]) == norm(t[f_name])
        if not same:
            bad.append(f"{f_name}: {inv[f_name]} / {t[f_name]}")
    if len(inv["line_items"]) != len(t["items"]):
        bad.append("line item count")
    else:
        for i, (got, (_, q, p)) in enumerate(zip(inv["line_items"], t["items"]), 1):
            if (num(got["quantity"]), num(got["unit_price"])) != (num(q), num(p)):
                bad.append(f"line {i}")
    status, issues = check(inv, data, con)
    flags = "; ".join(m for _, m in issues)
    rows.append(f"| {name} | {'; '.join(bad) or 'none'} | {status} | {flags} |")
    if name == "01_clean.pdf":
        approve(inv, data, con)

if mode == "offline":
    note = "\nMode: `offline` (deterministic mapping from `samples/` exact bytes to `samples/truth.json`, no live API calls)."
else:
    note = f"\nMode: `live` (model: `{model}`)."

output = "\n".join(rows) + "\n" + note + "\n"
Path("RESULTS.md").write_text(output, encoding="utf-8")
print(output, end="")
