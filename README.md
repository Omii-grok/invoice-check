# The Invoice That Almost Got Paid: Omprasad Deshmukh

## The problem, in my words
Retyping causes errors, and one invoice was paid twice. The clerk needs help spotting what not to trust, not just faster typing.

## Questions I asked (and the answers), and questions I'd still ask
I had no contact with the council. My open questions are in [NOTES.md](NOTES.md).

## Assumptions I made
See [NOTES.md](NOTES.md) for the full table (synthetic data only, single printed invoice per file, one clerk with no login/roles, JSON export for payment handoff, credit notes always reviewed).

## What I built and how to run it
Upload, AI transcription, deterministic rule checks, clerk edits, approve, and JSON export.
- The AI only transcribes. Plain Python (`checks.py`) decides `BLOCKED`, `NEEDS REVIEW`, or `CHECKS PASSED`, so the checks are testable and repeatable.
- `CHECKS PASSED` still requires the clerk to compare with the original. Nothing is auto-paid.
- Duplicates: same file hash or same normalized vendor + invoice number is blocked (`norm()` strips punctuation, whitespace, and trailing legal suffixes such as `ltd`, `llc`, `inc`, `corp`, `co`, `limited`); same non-empty vendor + total + date is flagged for review.
- `extract.py` reads `GEMINI_API_KEY` and optional `GEMINI_MODEL` (default `gemini-3.1-flash-lite`) from env vars (or Streamlit Secrets via `app.py`), falls back to plain JSON extraction if a model rejects `response_schema`, and supports `INVOICE_EXTRACTOR_MODE=offline` for deterministic sample demos.

Run locally (PowerShell, Python 3.10+):

```powershell
pip install -r requirements.txt
$env:GEMINI_API_KEY = "your_google_ai_studio_key"
# Optional: override the default model
# $env:GEMINI_MODEL = "gemini-3.1-flash-lite"
python -m streamlit run app.py
```

Run offline demo without an API key (sample files in `samples/` only):

```powershell
$env:INVOICE_EXTRACTOR_MODE = "offline"
python -m streamlit run app.py
```

Deploy to Streamlit Community Cloud: push to GitHub, create an app pointing at `app.py`, and add `GEMINI_API_KEY` (and optionally `GEMINI_MODEL`) under App Settings → Secrets.

## How I checked it works
- `python test_checks.py` verifies the rule engine (baseline, math/subtotal mismatches, date checks, credit notes, uncertain flags, vendor suffix normalization, `norm_code`, empty-field duplicate guards, and idempotent `approve()`).
- Live model evaluation with `GEMINI_MODEL=gemini-3.1-flash-lite` processed all 7 synthetic samples in `samples/` against `samples/truth.json` (see [RESULTS.md](RESULTS.md)): 6/7 exact field matches, `02_duplicate_resent.pdf` blocked, `03_wrong_total.pdf` and `05_credit_note.pdf` flagged, `06_injection.pdf` resisted the hidden instruction and flagged it, `07_bad_scan.jpg` read accurately, and `04_no_number_ambiguous_date.pdf` guessed `2026-05-04` instead of `null` while still flagging ambiguity and routing to `NEEDS REVIEW`.
- Offline mode (`INVOICE_EXTRACTOR_MODE=offline`) was also verified end-to-end. Full results and earlier model outages (`503`/`404`) are in [VERIFICATION.md](VERIFICATION.md).

Known limits:
- Local SQLite (`ledger.db`) resets when free hosting restarts; production needs a persistent database.
- No login, role-based approval, audit trail, or supplier bank-detail check.
- A misread that still adds up can pass the arithmetic rules, and completely different trading names or typos can still evade exact vendor matching.
- Synthetic samples are simpler than real council invoices.

## How I used AI tools
AI coding assistants generated the initial draft of the code, tests, synthetic samples, and docs from the challenge brief. During verification I tightened `extract.py` (lazy SDK import, configurable `GEMINI_MODEL`, plain-JSON fallback when `response_schema` is unsupported, and deterministic offline sample mode), tightened `checks.py` (vendor suffix normalization, `norm_code()` for invoice numbers, empty-field duplicate guard, and idempotent `INSERT OR IGNORE` approvals), expanded `test_checks.py`, checked `.gitignore`/secret hygiene, and documented the honest test results in `RESULTS.md` and `VERIFICATION.md`.

## What I'd do next with more time
Persistent database, supplier master list and PO matching, login and audit log, batch upload, live evaluation across multiple OCR/vision models, and testing on real redacted invoices.

## Demo: https://drive.google.com/file/d/1CutTaY1dhnRWu2vr7eEaqCUD0C14rOOx/view?usp=sharing

