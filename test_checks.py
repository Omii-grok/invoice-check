from datetime import date
from checks import approve, check, db, norm, norm_code

INV = dict(
    is_invoice=True,
    vendor="Acme Ltd",
    invoice_number="INV-001",
    invoice_date="2026-11-02",
    due_date="2026-12-02",
    subtotal=100,
    tax=18,
    total=118,
    uncertain=[],
    line_items=[dict(quantity=2, unit_price=50, amount=100)],
)
T = date(2026, 12, 29)
con = db(":memory:")

# Baseline and basic rule checks
assert check(INV, b"a", con, T)[0] == "CHECKS PASSED"
assert check({**INV, "total": 128}, b"a", con, T)[0] == "NEEDS REVIEW"
assert check({**INV, "invoice_number": None}, b"a", con, T)[0] == "NEEDS REVIEW"
assert check({**INV, "is_invoice": False}, b"a", con, T)[0] == "BLOCKED"

# Date checks
status, issues = check({**INV, "invoice_date": "2027-01-15", "due_date": "2027-02-15"}, b"d1", con, T)
assert status == "NEEDS REVIEW" and any("future" in m.lower() for _, m in issues)

status, issues = check({**INV, "invoice_date": "2026-11-10", "due_date": "2026-11-01"}, b"d2", con, T)
assert status == "NEEDS REVIEW" and any("before invoice date" in m.lower() for _, m in issues)

status, issues = check({**INV, "invoice_date": "04/05/26"}, b"d3", con, T)
assert status == "NEEDS REVIEW" and any("YYYY-MM-DD" in m for _, m in issues)

# Line-item and subtotal mismatch checks
status, issues = check(
    {**INV, "line_items": [dict(quantity=2, unit_price=50, amount=90)]},
    b"m1",
    con,
    T,
)
assert status == "NEEDS REVIEW" and any("is not" in m for _, m in issues)

status, issues = check(
    {**INV, "line_items": [dict(quantity=1, unit_price=50, amount=50), dict(quantity=1, unit_price=40, amount=40)]},
    b"m2",
    con,
    T,
)
assert status == "NEEDS REVIEW" and any("subtotal says" in m.lower() for _, m in issues)

# Credit note / zero or negative total and AI uncertain warnings
status, issues = check(
    {**INV, "subtotal": -50, "tax": -10, "total": -60, "line_items": [dict(quantity=-1, unit_price=50, amount=-50)]},
    b"c1",
    con,
    T,
)
assert status == "NEEDS REVIEW" and any("credit note" in m.lower() for _, m in issues)

status, issues = check({**INV, "uncertain": ["Blurred total"]}, b"u1", con, T)
assert status == "NEEDS REVIEW" and any("AI unsure" in m for _, m in issues)

# Vendor suffix normalization
assert norm("Northside Supplies Ltd") == norm("NORTHSIDE SUPPLIES LTD.") == norm("Northside Supplies Limited")
assert norm("Acme, LLC") == norm("Acme Inc.") == norm("Acme Corp") == norm("Acme Co.") == "acme"
assert norm("Co") == "co"
assert norm_code("INV-CO") != norm_code("INV")

# Approval and duplicate detection
approve(INV, b"a", con)
approve(INV, b"a", con)  # idempotent: must not raise IntegrityError
assert con.execute("SELECT COUNT(*) FROM approved").fetchone()[0] == 1

assert check(INV, b"a", con, T)[0] == "BLOCKED"
assert check({**INV, "vendor": "ACME LIMITED", "invoice_number": "inv 001"}, b"b", con, T)[0] == "BLOCKED"
assert check({**INV, "vendor": "Acme Corp.", "invoice_number": "INV-001"}, b"b2", con, T)[0] == "BLOCKED"
assert check({**INV, "invoice_number": "X9"}, b"c", con, T)[0] == "NEEDS REVIEW"

# Empty vendor/total/date must not falsely trigger possible-duplicate match
empty_inv = dict(
    is_invoice=True,
    vendor=None,
    invoice_number=None,
    invoice_date=None,
    due_date=None,
    subtotal=None,
    tax=None,
    total=None,
    uncertain=[],
    line_items=[],
)
approve(empty_inv, b"e1", con)
approve(empty_inv, b"e1", con)  # idempotent
_, empty_issues = check(empty_inv, b"e2", con, T)
assert not any("Possible duplicate" in m for _, m in empty_issues)

print("all checks tests passed")
