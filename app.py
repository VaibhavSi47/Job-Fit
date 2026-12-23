import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from analyzer import PROVIDERS, analyze_job, compute_cache_key, get_api_key
from parsers import (
    compute_lexical_overlap,
    extract_text_from_pdf,
    extract_text_from_url,
    parse_session_snapshot,
    redact_pii,
    sanitize_csv_cell,
    serialize_session_snapshot,
)

load_dotenv()

st.set_page_config(
    page_title="AI Job-Fit & Schema Extractor",
    page_icon="📄",
    layout="wide",
)

if "history" not in st.session_state:
    st.session_state.history = []
if "cache" not in st.session_state:
    st.session_state.cache = {}
if "fetched_job_text" not in st.session_state:
    st.session_state.fetched_job_text = ""

st.title("AI Job-Fit & Schema Extraction Pipeline")
st.caption(
    "Upload a PDF resume (or paste text) and fetch or paste a job posting to extract strict "
    "Pydantic-validated JSON, score fit across any tech role, and export sanitized CSVs."
)

with st.sidebar:
    st.header("Provider & Privacy Settings")
    provider_name = st.selectbox("API Provider", list(PROVIDERS.keys()))
    provider = PROVIDERS[provider_name]

    try:
        secrets_dict = dict(st.secrets)
    except Exception:
        secrets_dict = {}

    default_key = get_api_key(provider_name, secrets_dict)
    groq_fallback_key = get_api_key("Groq", secrets_dict)

    api_key = st.text_input(
        f"{provider['env_key']}",
        value=default_key,
        type="password",
        help="Prefilled from .env or Streamlit Secrets if configured.",
    )
    model = st.text_input("Model ID", value=provider["default_model"])
    auto_redact_pii = st.checkbox(
        "Auto-redact PII (email, phone, address)",
        value=True,
        help="Masks personal contact details before sending text to external LLM APIs.",
    )
    show_raw_json = st.checkbox("Show raw validated JSON", value=False)

    min_lexical_overlap = st.slider(
        "Pre-LLM Lexical Gate (%)",
        min_value=0,
        max_value=30,
        value=8,
        help="Skips LLM API calls if baseline keyword overlap is below this threshold (0 = disabled).",
    )
    force_llm_override = st.checkbox(
        "Bypass lexical gate (force LLM call)",
        value=False,
    )

    st.divider()
    st.subheader("Session Snapshot ($0 Persistence)")

    if st.session_state.history:
        snapshot_json = serialize_session_snapshot(
            st.session_state.history,
            st.session_state.cache,
        )
        st.download_button(
            label="Export Session (.json)",
            data=snapshot_json.encode("utf-8"),
            file_name="job_fit_session.json",
            mime="application/json",
            use_container_width=True,
        )

    uploaded_snapshot = st.file_uploader(
        "Restore Session (.json)",
        type=["json"],
        key="snapshot_uploader",
        help="Restores evaluated job history and SHA-256 cache without re-querying APIs.",
    )
    if uploaded_snapshot is not None:
        snapshot_sig = f"{uploaded_snapshot.name}:{uploaded_snapshot.size}"
        if st.session_state.get("last_restored_snapshot") != snapshot_sig:
            try:
                restored_history, restored_cache = parse_session_snapshot(uploaded_snapshot.getvalue())
                st.session_state.history = restored_history
                st.session_state.cache.update(restored_cache)
                st.session_state.last_restored_snapshot = snapshot_sig
                st.toast(f"Restored {len(restored_history)} analyses and SHA-256 cache.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    if st.session_state.history or st.session_state.cache:
        if st.button("Clear History & Cache", use_container_width=True):
            st.session_state.history = []
            st.session_state.cache = {}
            st.session_state.pop("last_restored_snapshot", None)
            st.rerun()

col1, col2 = st.columns(2)

with col1:
    resume_mode = st.radio(
        "Resume Input Method",
        ["Upload PDF", "Paste Text"],
        horizontal=True,
    )
    extracted_resume = ""

    if resume_mode == "Upload PDF":
        uploaded_file = st.file_uploader(
            "Upload Resume (.pdf)",
            type=["pdf"],
            help="Text-based PDFs only. PII is automatically masked when enabled.",
        )
        if uploaded_file is not None:
            try:
                extracted_resume = extract_text_from_pdf(
                    uploaded_file.getvalue(),
                    auto_redact=auto_redact_pii,
                )
                st.success(f"Extracted {len(extracted_resume)} characters from {uploaded_file.name}")
            except Exception as exc:
                st.error(str(exc))

    resume_text = st.text_area(
        "Candidate Resume",
        value=extracted_resume,
        height=230,
        placeholder="Upload a PDF above or paste your skills, roles, and projects here...",
    )

with col2:
    job_mode = st.radio(
        "Job Posting Input Method",
        ["Paste Text", "Fetch Job URL"],
        horizontal=True,
    )

    if job_mode == "Fetch Job URL":
        url_col, btn_col = st.columns([4, 1])
        with url_col:
            job_url = st.text_input(
                "Job Posting URL",
                placeholder="https://greenhouse.io... or company careers page",
                label_visibility="collapsed",
            )
        with btn_col:
            fetch_clicked = st.button("Fetch", use_container_width=True)

        if fetch_clicked:
            if not job_url.strip():
                st.warning("Enter a job posting URL first.")
            else:
                with st.spinner("Fetching and stripping HTML boilerplate..."):
                    try:
                        cleaned = extract_text_from_url(job_url)
                        st.session_state.fetched_job_text = cleaned
                        st.success(f"Fetched {len(cleaned)} clean characters from URL.")
                    except Exception as exc:
                        st.error(str(exc))

    job_text = st.text_area(
        "Job Description",
        value=st.session_state.fetched_job_text if job_mode == "Fetch Job URL" else "",
        height=230 if job_mode == "Fetch Job URL" else 295,
        placeholder="Paste the job posting text here (or fetch from a URL above)...",
    )

if st.button("Analyze Fit", type="primary"):
    if not api_key.strip():
        st.error("Add an API key in the sidebar, .env, or Streamlit Secrets first.")
    elif not resume_text.strip() or not job_text.strip():
        st.warning("Please provide both a resume and a job description.")
    else:
        prepared_resume = redact_pii(resume_text) if auto_redact_pii else resume_text

        overlap_score, shared_terms = compute_lexical_overlap(prepared_resume, job_text)
        if overlap_score < min_lexical_overlap and not force_llm_override:
            st.warning(
                f"**Pre-LLM Gate Triggered (`0` tokens used):** Baseline technical keyword overlap is "
                f"**{overlap_score}%** (threshold: **{min_lexical_overlap}%**). "
                f"Shared terms: `{', '.join(shared_terms) or 'None'}`. "
                "Enable **Bypass lexical gate** in the sidebar to force full LLM analysis."
            )
            st.stop()

        cache_key = compute_cache_key(prepared_resume, job_text, provider_name, model)

        if cache_key in st.session_state.cache:
            cached_row = dict(st.session_state.cache[cache_key])
            cached_row["latency_sec"] = 0.0
            cached_row["total_tokens"] = 0
            cached_row["cached"] = True
            st.toast("Loaded identical analysis from SHA-256 cache (0 tokens used).")
            if not st.session_state.history or st.session_state.history[-1].get("cache_key") != cache_key:
                st.session_state.history.append(cached_row)
        else:
            with st.spinner("Classifying role, extracting skills, and validating schema..."):
                try:
                    result, telemetry = analyze_job(
                        job_description=job_text,
                        my_resume=prepared_resume,
                        api_key=api_key.strip(),
                        base_url=provider["base_url"],
                        model=model.strip(),
                        groq_fallback_key=groq_fallback_key,
                    )
                    row = result.model_dump()
                    row["provider"] = "Groq (Fallback)" if telemetry.get("fallback_used") else provider_name
                    row["model"] = telemetry.get("actual_model", model.strip())
                    row["latency_sec"] = telemetry["latency_sec"]
                    row["total_tokens"] = telemetry["total_tokens"]
                    row["cached"] = False
                    row["fallback_used"] = telemetry.get("fallback_used", False)
                    row["cache_key"] = cache_key
                    st.session_state.cache[cache_key] = row
                    st.session_state.history.append(row)
                    if telemetry.get("fallback_used"):
                        st.toast("Primary provider returned 503/429 — automatically failed over to Groq.")
                except Exception as exc:
                    st.error(f"Extraction failed: {exc}")

if st.session_state.history:
    latest = st.session_state.history[-1]
    st.divider()
    st.subheader("Latest Analysis")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Match Score", f"{latest['match_score']} / 100")
    m2.metric("Job Family", latest["job_family"])
    m3.metric("Seniority", latest["seniority"])
    m4.metric("Salary", latest["salary_range"])

    st.markdown(f"**Role:** {latest['role_title']}")
    st.markdown(f"**Score Reasoning:** {latest['score_reasoning']}")
    st.markdown(f"**Tailored Pitch:** {latest['tailored_pitch']}")

    if latest.get("resume_bullet_rewrites"):
        st.markdown("**ATS-Aligned Resume Bullet Upgrades:**")
        for item in latest["resume_bullet_rewrites"]:
            if isinstance(item, dict):
                st.markdown(
                    f"- **{item['target_keyword']}:** {item['rewritten_bullet']} "
                    f"*(Source: {item['source_evidence']})*"
                )
            else:
                st.markdown(f"- {item}")

    cache_badge = " | Source: SHA-256 Cache" if latest.get("cached") else ""
    fallback_badge = " | Failover: Groq" if latest.get("fallback_used") else ""
    st.caption(
        f"Provider: {latest['provider']} ({latest['model']}) | "
        f"Latency: {latest['latency_sec']}s | Total Tokens: {latest['total_tokens'] or 'N/A'}"
        f"{cache_badge}{fallback_badge}"
    )

    c_req, c_miss, c_nice = st.columns(3)
    with c_req:
        st.markdown("**Required Skills**")
        st.write(", ".join(latest["required_skills"]) or "None listed")
    with c_miss:
        st.markdown("**Missing Skills**")
        st.write(", ".join(latest["missing_skills"]) or "None")
    with c_nice:
        st.markdown("**Nice to Have**")
        st.write(", ".join(latest["nice_to_have_skills"]) or "None listed")

    if show_raw_json:
        display_json = {k: v for k, v in latest.items() if k != "cache_key"}
        st.json(display_json)

    st.subheader("Exported Batch History")
    export_rows = [{k: v for k, v in r.items() if k != "cache_key"} for r in st.session_state.history]
    df = pd.DataFrame(export_rows)

    for list_col in ["required_skills", "nice_to_have_skills", "missing_skills"]:
        if list_col in df.columns:
            df[list_col] = df[list_col].apply(
                lambda v: " | ".join(v) if isinstance(v, list) else v
            )

    if "resume_bullet_rewrites" in df.columns:
        df["resume_bullet_rewrites"] = df["resume_bullet_rewrites"].apply(
            lambda v: " | ".join(
                f"[{item['target_keyword']}] {item['rewritten_bullet']} (Source: {item['source_evidence']})"
                if isinstance(item, dict)
                else str(item)
                for item in v
            )
            if isinstance(v, list)
            else v
        )

    st.dataframe(df, use_container_width=True)

    safe_df = df.map(sanitize_csv_cell)
    st.download_button(
        label="Download Sanitized CSV",
        data=safe_df.to_csv(index=False).encode("utf-8"),
        file_name="job_fit_results.csv",
        mime="text/csv",
    )
