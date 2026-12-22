import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from analyzer import PROVIDERS, analyze_job, get_api_key
from parsers import extract_text_from_pdf

load_dotenv()

st.set_page_config(
    page_title="AI Job-Fit & Schema Extractor",
    page_icon="📄",
    layout="wide",
)

if "history" not in st.session_state:
    st.session_state.history = []

st.title("AI Job-Fit & Schema Extraction Pipeline")
st.caption(
    "Upload a PDF resume (or paste text) and a job posting to extract strict "
    "Pydantic-validated JSON, score fit, and export results to CSV."
)

with st.sidebar:
    st.header("Provider Settings")
    provider_name = st.selectbox("API Provider", list(PROVIDERS.keys()))
    provider = PROVIDERS[provider_name]

    try:
        secrets_dict = dict(st.secrets)
    except Exception:
        secrets_dict = {}

    default_key = get_api_key(provider_name, secrets_dict)
    api_key = st.text_input(
        f"{provider['env_key']}",
        value=default_key,
        type="password",
        help="Prefilled from .env or Streamlit Secrets if configured.",
    )
    model = st.text_input("Model ID", value=provider["default_model"])
    show_raw_json = st.checkbox("Show raw validated JSON", value=False)

    if st.session_state.history:
        if st.button("Clear History", use_container_width=True):
            st.session_state.history = []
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
            help="Text-based PDFs only. Remove sensitive personal details before analyzing.",
        )
        if uploaded_file is not None:
            try:
                extracted_resume = extract_text_from_pdf(uploaded_file.getvalue())
                st.success(f"Extracted {len(extracted_resume)} characters from {uploaded_file.name}")
            except Exception as exc:
                st.error(str(exc))

    resume_text = st.text_area(
        "Candidate Resume (review & remove personal contact info)",
        value=extracted_resume,
        height=230,
        placeholder="Upload a PDF above or paste your skills, roles, and projects here...",
    )

with col2:
    st.markdown("**Job Posting**")
    job_text = st.text_area(
        "Job Description",
        height=295,
        placeholder="Paste the job posting text here...",
    )

if st.button("Analyze Fit", type="primary"):
    if not api_key.strip():
        st.error("Add an API key in the sidebar, .env, or Streamlit Secrets first.")
    elif not resume_text.strip() or not job_text.strip():
        st.warning("Please provide both a resume and a job description.")
    else:
        with st.spinner("Extracting and validating schema..."):
            try:
                result, telemetry = analyze_job(
                    job_description=job_text,
                    my_resume=resume_text,
                    api_key=api_key.strip(),
                    base_url=provider["base_url"],
                    model=model.strip(),
                )
                row = result.model_dump()
                row["provider"] = provider_name
                row["model"] = model.strip()
                row["latency_sec"] = telemetry["latency_sec"]
                row["total_tokens"] = telemetry["total_tokens"]
                st.session_state.history.append(row)
            except Exception as exc:
                st.error(f"Extraction failed: {exc}")

if st.session_state.history:
    latest = st.session_state.history[-1]
    st.divider()
    st.subheader("Latest Analysis")

    m1, m2, m3 = st.columns(3)
    m1.metric("Match Score", f"{latest['match_score']} / 100")
    m2.metric("Seniority", latest["seniority"])
    m3.metric("Salary", latest["salary_range"])

    st.markdown(f"**Role:** {latest['role_title']}")
    st.markdown(f"**Score Reasoning:** {latest['score_reasoning']}")
    st.caption(f"Latency: {latest['latency_sec']}s | Total Tokens: {latest['total_tokens'] or 'N/A'}")
    st.markdown(f"**Tailored Pitch:** {latest['tailored_pitch']}")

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
        st.json(latest)

    st.subheader("Exported Batch History")
    df = pd.DataFrame(st.session_state.history)
    for list_col in ["required_skills", "nice_to_have_skills", "missing_skills"]:
        if list_col in df.columns:
            df[list_col] = df[list_col].apply(
                lambda v: " | ".join(v) if isinstance(v, list) else v
            )

    st.dataframe(df, use_container_width=True)
    st.download_button(
        label="Download CSV",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name="job_fit_results.csv",
        mime="text/csv",
    )
