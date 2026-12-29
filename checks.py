"""Deterministic checks. The AI reads; this code decides what is safe."""
import hashlib
import re
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation

TOL = Decimal("0.02")
LEGAL_SUFFIXES = {"ltd", "llc", "inc", "corp", "co", "limited"}


def num(v):
    if v is None or v == "" or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v).replace(",", "").strip())
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def day(v):
    try:
        return date.fromisoformat(str(v).strip())
    except (ValueError, TypeError):
        return None


def norm(s):
    """Normalize text by stripping punctuation, whitespace, and trailing legal suffixes."""
    tokens = re.findall(r"[a-z0-9]+", str(s or "").lower())
    while len(tokens) > 1 and tokens[-1] in LEGAL_SUFFIXES:
        tokens.pop()
    return "".join(tokens)


def norm_code(s):
    """Normalize identifiers like invoice numbers without removing word suffixes."""
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def db(path="ledger.db"):
    con = sqlite3.connect(path)
    con.execute(
        "CREATE TABLE IF NOT EXISTS approved("
        "vendor, number, total, inv_date, file_hash UNIQUE, UNIQUE(vendor, number))"
    )
    return con


def key(inv, data: bytes):
    total = num(inv.get("total"))
    return (
        norm(inv.get("vendor")),
        norm_code(inv.get("invoice_number")),
        str(total.quantize(Decimal("0.01"))) if total is not None else "",
        str(inv.get("invoice_date") or "").strip(),
        hashlib.sha256(data).hexdigest(),
    )


def check(inv, data, con, today=None):
    """Return (status, [(level, message)]). Levels: block, review."""
    today, out = today or date.today(), []
    add = lambda level, msg: out.append((level, msg))
    if not inv.get("is_invoice", True):
        add("block", "Document does not look like an invoice")
    for f in ("vendor", "invoice_number", "invoice_date", "total"):
        if inv.get(f) in (None, ""):
            add("review", f"Missing {f}")
    v, n, total, d, h = key(inv, data)
    if con.execute("SELECT 1 FROM approved WHERE file_hash=?", (h,)).fetchone():
        add("block", "This exact file was already approved")
    if v and n and con.execute("SELECT 1 FROM approved WHERE vendor=? AND number=?", (v, n)).fetchone():
        add("block", "Duplicate: vendor and invoice number already approved")
    elif v and total and d and con.execute(
        "SELECT 1 FROM approved WHERE vendor=? AND total=? AND inv_date=?", (v, total, d)
    ).fetchone():
        add("review", "Possible duplicate: same vendor, total and date")

    for f in ("invoice_date", "due_date"):
        if inv.get(f) and not day(inv[f]):
            add("review", f"{f} is not a valid YYYY-MM-DD date")
    issued, due = day(inv.get("invoice_date")), day(inv.get("due_date"))
    if issued and issued > today:
        add("review", "Invoice date is in the future")
    if issued and due and due < issued:
        add("review", "Due date is before invoice date")

    items, amounts = inv.get("line_items") or [], []
    if not items:
        add("review", "No line items found")
    for i, it in enumerate(items, 1):
        q, p, a = (num(it.get(k)) for k in ("quantity", "unit_price", "amount"))
        amounts.append(a)
        if a is None:
            add("review", f"Line {i}: amount missing")
        elif q is not None and p is not None and abs(q * p - a) > TOL:
            add("review", f"Line {i}: {q} x {p} is not {a}")
    sub, tax, tot = (num(inv.get(k)) for k in ("subtotal", "tax", "total"))
    if sub is None or tax is None:
        add("review", "Subtotal or tax missing, so totals cannot be fully verified")
    if sub is not None and items and None not in amounts and abs(sum(amounts) - sub) > TOL:
        add("review", f"Lines add to {sum(amounts)}, subtotal says {sub}")
    if None not in (sub, tax, tot) and abs(sub + tax - tot) > TOL:
        add("review", f"Subtotal + tax = {sub + tax}, total says {tot}")
    if tot is not None and tot <= 0:
        add("review", "Zero or negative total (credit note?)")
    for u in inv.get("uncertain") or []:
        add("review", f"AI unsure: {u}")

    levels = {l for l, _ in out}
    return ("BLOCKED" if "block" in levels else "NEEDS REVIEW" if levels else "CHECKS PASSED"), out


def approve(inv, data, con):
    with con:
        con.execute("INSERT OR IGNORE INTO approved VALUES(?,?,?,?,?)", key(inv, data))
