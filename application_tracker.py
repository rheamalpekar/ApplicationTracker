import json
import logging
import os
import uuid
from datetime import date
from pathlib import Path
import streamlit as st
from extraction import CHUNK_CHARS, OVERLAP
from src.streamlit_adapter import submit
from src import telemetry as telemetry
from ledger import Store, STATUSES, export_csv

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

def setting(name, default=""):
    if os.environ.get(name):
        return os.environ[name]
    try:
        return str(st.secrets.get(name, default))
    except FileNotFoundError:
        return default

@st.cache_resource
def database(url):
    return Store(url)

def draft(data=None):
    st.session_state.draft = data or {}
    st.session_state.draft_key = uuid.uuid4().hex

def editor(data, key, label):
    with st.form(key):
        left, right = st.columns(2)
        item = {"company": left.text_input("Company", value=data.get("company", ""), max_chars=200),
                "role": right.text_input("Role", value=data.get("role", ""), max_chars=200)}
        item["location"] = st.text_input("Location", value=data.get("location", ""))
        a, b = st.columns(2)
        item["deadline"] = a.text_input("Deadline (YYYY-MM-DD; blank if unknown)", value=data.get("deadline", ""))
        item["pay"] = b.text_input("Pay", value=data.get("pay", ""))
        item["url"] = st.text_input("Job link", value=data.get("url", ""))
        item["status"] = st.selectbox("Stage", STATUSES, index=STATUSES.index(data.get("status", "Saved")))
        item["requirements"] = st.text_area("Requirements", value=data.get("requirements", ""))
        item["visa_sponsorship"] = st.text_input("Visa sponsorship (blank if unknown)", value=data.get("visa_sponsorship") or "")
        stack = data.get("tech_stack") or []
        item["tech_stack"] = st.text_area("Tech stack (one per line)", value="\n".join(stack) if isinstance(stack,list) else stack).splitlines()
        item["notes"] = st.text_area("Interview notes and next steps", value=data.get("notes", ""))
        allow = st.checkbox("Allow a possible duplicate after reviewing existing applications")
        saved = st.form_submit_button(label, type="primary")
    return item, allow, saved

def main():
    st.set_page_config(page_title="Application Ledger", page_icon="📒", layout="wide")
    st.markdown('''<style>
    .stApp {background:#fff5e9;color:#191715;}
    .block-container {max-width:1200px;padding-top:2.5rem;}
    [data-testid="stSidebar"] {background:#f3bf98;border-right:2px solid #191715;}
    h1 {letter-spacing:-.055em;font-size:clamp(2.5rem,6vw,4.5rem)!important;font-weight:900!important;text-transform:uppercase;line-height:1.05!important;}
    h2,h3 {letter-spacing:-.025em;}
    [data-testid="stMetric"] {background:#d5fa84;border:2px solid #191715;border-radius:0;padding:22px;box-shadow:5px 5px 0 #191715;margin-bottom:12px;}
    [data-testid="stMetricValue"] {color:#191715;}
    [data-testid="stForm"], [data-testid="stExpander"] {border:2px solid #191715;border-radius:0;background:#fffcf7;}
    .stButton button,.stDownloadButton button {border:2px solid #191715;border-radius:0;min-height:48px;box-shadow:3px 3px 0 #191715;color:#191715;}
    button[kind="primary"] {background:#cfc1fa;color:#191715;font-weight:800;}
    .stButton button:hover {transform:translate(-1px,-1px);box-shadow:5px 5px 0 #191715;}
    [data-testid="stTextArea"] textarea {background:#fff;border:2px solid #191715;color:#191715;font-size:16px;}
    .ledger-banner {background:#191715;color:#fff5e9;padding:16px 22px;font-weight:700;letter-spacing:.06em;margin:20px 0;}
    [data-baseweb="tab-list"] {gap:24px;margin:18px 0;}
    [data-baseweb="tab"] {font-size:16px;}
    </style>''', unsafe_allow_html=True)
    st.caption("CAREER WORKSPACE / YOUR NEXT CHAPTER")
    st.title("Application Ledger")
    st.caption("Your job search, organized. Review the details. Keep the next step in sight.")
    st.markdown('<div class="ledger-banner">LESS ADMIN. MORE MOMENTUM. &nbsp; PASTE · EXTRACT · TRACK</div>', unsafe_allow_html=True)
    root = Path(__file__).resolve().parent / "data"
    root.mkdir(exist_ok=True)
    store = database(setting("DATABASE_URL", f"sqlite:///{root / 'ledger.db'}"))
    token = st.session_state.get("token")
    if not token:
        st.subheader("Your next chapter starts here.")
        st.caption("A private career workspace for students and early-career applicants. Collect opportunities, review the details, and keep moving.")
        login_tab, signup_tab = st.tabs(["Sign in", "Create account"])
        with login_tab, st.form("login"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in", type="primary"):
                try:
                    st.session_state.token = store.login(email, password)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        with signup_tab, st.form("signup"):
            email = st.text_input("Email", key="new_email")
            password = st.text_input("Password (12–128 characters)", type="password", key="new_password")
            confirm = st.text_input("Confirm password", type="password")
            if st.form_submit_button("Create account"):
                try:
                    if password != confirm:
                        raise ValueError("Passwords do not match.")
                    store.register(email, password)
                    st.success("Account created. You can now sign in.")
                except ValueError as exc:
                    st.error(str(exc))
        st.caption("Private accounts. Email verification and password recovery are not yet available.")
        return
    try:
        records = store.list(token)
    except PermissionError:
        st.session_state.clear()
        st.rerun()
    with st.sidebar:
        st.header("Workspace")
        if st.button("Sign out"):
            store.logout(token)
            st.session_state.clear()
            st.rerun()
        st.download_button("Export my applications", export_csv(records), "applications.csv", "text/csv")
        with st.expander("AI settings"):
            api_key = setting("GEMINI_API_KEY").strip()
            st.caption("Configure your key beside the posting below, or save GEMINI_API_KEY in .streamlit/secrets.toml to remember it between sessions.")
            st.caption("Submitted text is sent to Google, including irrelevant text. Remove private information first.")
            model = setting("GEMINI_MODEL", "auto")
            st.caption("Model: " + model)
        with st.expander("Import previous applications"):
            uploaded = st.file_uploader("Old applications.json", type=["json"])
            if st.button("Import records", disabled=uploaded is None):
                try:
                    if uploaded.size > 2_000_000:
                        raise ValueError("File must be smaller than 2 MB.")
                    old = json.loads(uploaded.getvalue())
                    if not isinstance(old, list) or len(old) > 1000:
                        raise ValueError("Expected a list of at most 1,000 records.")
                    added, errors = 0, []
                    for index, record in enumerate(old):
                        try:
                            if not isinstance(record, dict):
                                raise ValueError("Expected an object.")
                            record = dict(record)
                            if record.get("deadline") == "Not specified":
                                record["deadline"] = ""
                            store.save(token, record)
                            added += 1
                        except ValueError as exc:
                            errors.append(f"Row {index + 1}: {exc}")
                    st.success(f"Imported {added}; skipped {len(errors)}. Refresh the list below.")
                    for error in errors[:20]:
                        st.caption(error)
                except (ValueError, UnicodeDecodeError) as exc:
                    st.error(str(exc))
    m1, m2, m3 = st.columns(3)
    m1.metric("Applications", len(records))
    m2.metric("Interviewing", sum(r["status"] == "Interviewing" for r in records))
    upcoming = [r for r in records if r["deadline"] and r["status"] == "Saved"
                and 0 <= (date.fromisoformat(r["deadline"]) - date.today()).days <= 7]
    m3.metric("Deadlines within 7 days", len(upcoming))
    add_tab, list_tab = st.tabs(["Add application", "My applications"])
    with add_tab:
        st.subheader("Your next opportunity starts here.")
        st.caption("01 / PASTE  ·  02 / EXTRACT  ·  03 / REVIEW & SAVE")
        if api_key:
            st.success("API key loaded from server settings. Ready for extraction.")
        else:
            api_key = st.text_input("Gemini API key", type="password", key="api_key",
                                    help="Required for AI extraction. This entry lasts for this session only.").strip()
            if not api_key:
                st.info("A posting alone is not enough: add your Gemini key here. For one-time setup, save it in .streamlit/secrets.toml.")
        posting = st.text_area("Paste job description", height=240)
        count = max(1, (max(0, len(posting) - OVERLAP) + CHUNK_CHARS - OVERLAP - 1) // (CHUNK_CHARS - OVERLAP))
        st.caption(f"{len(posting):,} characters · up to two model attempts. Maximum 120,000 characters per posting.")
        st.caption("By clicking Extract details, you send the pasted text to Google for AI processing. Remove private information first.")
        busy = st.session_state.get("extraction") is not None
        if st.button("Extract details", type="primary", disabled=busy, use_container_width=True):
            try:
                missing = []
                if not posting.strip():
                    missing.append("Paste a job description.")
                if not api_key:
                    missing.append("Enter your Gemini API key above, or configure GEMINI_API_KEY in Streamlit secrets.")
                if missing:
                    raise ValueError(" ".join(missing))
                st.session_state.extraction = submit(api_key, model, posting, store, token)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        with st.popover("Other ways to add"):
            st.caption("Already have the details? Create a blank application card.")
            if st.button("Enter manually", disabled=busy):
                draft()
                st.rerun()
        @st.fragment(run_every="0.5s" if busy else None)
        def extraction_status():
            future = st.session_state.get("extraction")
            if future is None:
                return
            if not future.done():
                progress = getattr(future, "progress", {})
                st.info(f"Processing chunk {progress.get('chunk', 0)} · "
                        f"{progress.get('model', 'Connecting')} · attempt {progress.get('attempt', 0)}. "
                        "Long postings are split automatically. Keep this session open.")
                return
            st.session_state.pop("extraction", None)
            try:
                result = future.result()
                result["requirements"] = "\n".join(result.pop("key_requirements"))
                draft(result)
            except ValueError as exc:
                st.session_state.extraction_error = str(exc)
            st.rerun()
        extraction_status()
        if st.session_state.get("extraction_error"):
            st.error(st.session_state.pop("extraction_error"))
        if "draft" in st.session_state:
            st.subheader("Review before saving")
            st.caption("AI can make mistakes. Confirm every field against the original posting.")
            data = st.session_state.draft
            if "extraction_seconds" in data:
                st.caption(f"Extracted in {data['extraction_seconds']:.2f} seconds · review the facts below.")
            if data.get("uncertain_fields"):
                st.warning("Check missing or ambiguous fields: " + ", ".join(data["uncertain_fields"]))
            if data.get("evidence"):
                with st.expander("Source evidence — verify extracted facts"):
                    st.dataframe(data["evidence"], hide_index=True)
            if data.get("discarded_facts"):
                st.warning("Some unsupported facts were discarded. Check the posting for omissions.")
            item, allow, saved = editor(data, "draft_" + st.session_state.draft_key, "Save application")
            if saved:
                try:
                    if data.get("_draft_id"):
                        telemetry.approve(store,(token,telemetry.owner(store,token)),data["_draft_id"],item,allow)
                    else:
                        store.save(token, item, allow_duplicate=allow)
                    st.session_state.pop("draft")
                    st.session_state.notice = "Application saved."
                    st.rerun()
                except (ValueError, PermissionError) as exc:
                    st.error(str(exc))
            if data.get("_draft_id") and st.button("Regenerate draft", disabled=busy):
                telemetry.event(store,telemetry.owner(store,token),data["_draft_id"],"regenerate")
                with store.engine.connect() as c:
                    original = telemetry.get_draft(c,telemetry.owner(store,token),data["_draft_id"])["raw_text"]
                st.session_state.extraction = submit(api_key,model,original,store,token)
                st.session_state.pop("draft")
                st.rerun()
            if st.button("Discard draft"):
                if data.get("_draft_id"):
                    telemetry.event(store,telemetry.owner(store,token),data["_draft_id"],"abandon")
                st.session_state.pop("draft")
                st.rerun()
    with list_tab:
        if "notice" in st.session_state:
            st.success(st.session_state.pop("notice"))
        a, b, c = st.columns([2, 2, 1])
        query = a.text_input("Search company, role, location or notes").casefold()
        stages = b.multiselect("Filter stages", STATUSES)
        order = c.selectbox("Sort", ["Newest", "Deadline", "Company"])
        if st.button("Refresh list"):
            st.rerun()
        visible = [r for r in records if (not stages or r["status"] in stages)
                   and query in " ".join(r.get(k, "") for k in ("company", "role", "location", "notes")).casefold()]
        if order == "Deadline":
            visible.sort(key=lambda r: r["deadline"] or "9999-12-31")
        elif order == "Company":
            visible.sort(key=lambda r: r["company"].casefold())
        st.caption(f"Showing {len(visible)} of {len(records)} applications")
        if not visible:
            st.info("No matching applications. Add one or change your filters.")
        for record in visible:
            colors = {"Saved":"#e9efdf","Applied":"#eef4fc","Interviewing":"#f4effc","Offer":"#edf7ec","Rejected":"#fcf0ef","Withdrawn":"#eeeeee"}
            st.markdown(f'<div style="height:8px;background:{colors[record["status"]]};border-radius:6px"></div>', unsafe_allow_html=True)
            with st.expander(f"{record['company']} · {record['role']} · {record['status']}"):
                if record["deadline"] and record["status"] == "Saved":
                    days = (date.fromisoformat(record["deadline"]) - date.today()).days
                    if days < 0:
                        st.warning("Application deadline has passed.")
                    elif days <= 7:
                        st.warning(f"Application deadline in {days} day(s).")
                item, allow, saved = editor(record, f"edit_{record['id']}_{record['revision']}", "Save changes")
                if saved:
                    try:
                        store.save(token, item, record["id"], record["revision"], allow)
                        st.rerun()
                    except (ValueError, PermissionError) as exc:
                        st.error(str(exc))
                confirm = st.checkbox("Confirm permanently deleting this application", key="confirm_"+record["id"])
                if st.button("Delete application", key="delete_"+record["id"], disabled=not confirm):
                    try:
                        store.remove(token, record["id"])
                        st.rerun()
                    except (ValueError, PermissionError) as exc:
                        st.error(str(exc))

if __name__ == "__main__":
    main()
