import json, os
import streamlit as st
from checks import approve, check, db
from extract import extract

st.set_page_config(page_title="Invoice Check", layout="wide")
for _k in ("GEMINI_API_KEY", "GEMINI_MODEL", "INVOICE_EXTRACTOR_MODE"):
    try:
        os.environ.setdefault(_k, str(st.secrets[_k]))
    except Exception:
        pass
st.title("Invoice Check")
st.caption("Demo only: do not upload real council invoices.")

file = st.file_uploader("Upload an invoice", type=["pdf", "png", "jpg", "jpeg"])
if not file:
    st.stop()
data = file.getvalue()
if st.session_state.get("fid") != file.file_id:
    try:
        with st.spinner("Reading invoice..."):
            st.session_state.inv = extract(data, file.type)
        st.session_state.fid = file.file_id
    except Exception as e:
        st.error(f"Could not read this file. Key it manually or retry. ({e})")
        st.stop()
inv, fid = dict(st.session_state.inv), file.file_id

left, right = st.columns(2)
with left:
    if file.type == "application/pdf":
        st.download_button("Open original PDF", data, file.name)
        try:
            st.pdf(data, height=700)
        except Exception:
            st.info("Preview unavailable; download the original.")
    else:
        st.image(data)
with right:
    banner = st.empty()
    for f in ["vendor", "invoice_number", "invoice_date", "due_date", "currency", "subtotal", "tax", "total"]:
        val = st.text_input(f.replace("_", " ").title(), "" if inv[f] is None else str(inv[f]), key=f + fid)
        inv[f] = val.strip() or None
    inv["line_items"] = st.data_editor(inv["line_items"], num_rows="dynamic", key="items" + fid)
    con = db()
    status, issues = check(inv, data, con)
    {"BLOCKED": banner.error, "NEEDS REVIEW": banner.warning, "CHECKS PASSED": banner.success}[status](status)
    for level, msg in issues:
        (st.error if level == "block" else st.warning)(msg)
    seen = st.checkbox("I compared these values with the original", key="seen" + fid)
    ready = seen and status != "BLOCKED" and all(inv[f] for f in ["vendor", "invoice_number", "total"])
    if st.button("Approve", disabled=not ready):
        approve(inv, data, con)
        st.session_state.done = fid
        st.rerun()
    if st.session_state.get("done") == fid:
        st.success("Recorded as approved.")
        st.download_button("Download JSON", json.dumps(inv, indent=2, default=str), "invoice.json")
