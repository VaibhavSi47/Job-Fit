import time
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from analyzer import PROVIDERS, analyze_job, compute_cache_key
from parsers import (
    MAX_RESUME_VARIANTS,
    compute_lexical_overlap,
    decrypt_workspace_vault,
    encrypt_workspace_vault,
    extract_text_from_pdf,
    extract_text_from_url,
    parse_resume_variants,
    redact_pii,
    sanitize_csv_cell,
    split_batch_jobs,
)

load_dotenv()

st.set_page_config(
    page_title="AI Job-Fit & Schema Extractor",
    page_icon="📄",
    layout="wide",
)

st.markdown(
    """
    <style>
        [data-testid="stToolbar"] { visibility: hidden; height: 0%; position: fixed; }
        [data-testid="stDecoration"] { display: none; }
        .stAppDeployButton { display: none; }
        #MainMenu { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)


if "history" not in st.session_state:
    st.session_state.history = []
if "cache" not in st.session_state:
    st.session_state.cache = {}
if "fetched_job_text" not in st.session_state:
    st.session_state.fetched_job_text = ""
if "vault_api_keys" not in st.session_state:
    st.session_state.vault_api_keys = {}
if "vault_resume" not in st.session_state:
    st.session_state.vault_resume = ""
if "vault_user" not in st.session_state:
    st.session_state.vault_user = ""


st.title("AI Job-Fit & Schema Extraction Pipeline")
st.caption(
    "Upload a PDF resume (or paste text) and evaluate single URLs, pasted postings, "
    "or multi-job batches with strict Pydantic v2 validation and sanitized CSV exports."
)
st.info(
    "**How to Use:** **1.** Paste your free Gemini/Groq API key in the left sidebar (held strictly in browser memory). "
    "**2.** Upload your resume PDF or paste text on the left, then paste or fetch a job posting on the right. "
    "**3.** Click **Analyze Fit**—or expand **Encrypted Workspace Vault** in the sidebar to save your key, resume, and history locally."
)


with st.sidebar:
    st.header("Provider & Privacy Settings")
    provider_name = st.selectbox("API Provider", list(PROVIDERS.keys()))
    provider = PROVIDERS[provider_name]

    saved_primary_key = st.session_state.vault_api_keys.get(provider_name, "")
    saved_groq_key = st.session_state.vault_api_keys.get("Groq", "")

    api_key = st.text_input(
        f"{provider['env_key']} (Required)",
        value=saved_primary_key,
        type="password",
        placeholder="Paste your API key (never stored on server)",
        help="Bring Your Own Key: held strictly in browser session memory or your encrypted .vault file.",
    )
    groq_fallback_key = st.text_input(
        "GROQ_API_KEY (Optional Failover)",
        value=saved_groq_key if provider_name != "Groq" else "",
        type="password",
        placeholder="Optional backup key for 429/503 failover",
    )
    if api_key.strip():
        st.session_state.vault_api_keys[provider_name] = api_key.strip()
    if groq_fallback_key.strip():
        st.session_state.vault_api_keys["Groq"] = groq_fallback_key.strip()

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
    with st.expander("Encrypted Workspace Vault (Optional)", expanded=bool(st.session_state.vault_user)):
        if st.session_state.vault_user:
            st.success(f"Unlocked: **{st.session_state.vault_user}**")

        vault_username = st.text_input(
            "Workspace Username",
            value=st.session_state.vault_user,
            placeholder="e.g. Alice",
            key="vault_user_input",
        )
        vault_passphrase = st.text_input(
            "Passphrase (min 6 chars)",
            type="password",
            placeholder="Used to encrypt/decrypt locally",
            key="vault_pass_input",
        )

        uploaded_vault = st.file_uploader(
            "Unlock Existing Workspace (.vault)",
            type=["vault"],
            key="vault_file_uploader",
        )
        if uploaded_vault is not None and st.button("Unlock Workspace", use_container_width=True):
            try:
                unlocked = decrypt_workspace_vault(
                    uploaded_vault.getvalue(),
                    vault_username,
                    vault_passphrase,
                )
                st.session_state.vault_user = unlocked["username"]
                st.session_state.vault_api_keys.update(unlocked["api_keys"])
                st.session_state.vault_resume = unlocked["default_resume"]
                st.session_state.history = unlocked["history"]
                st.session_state.cache.update(unlocked["cache"])
                st.toast(f"Unlocked workspace for {unlocked['username']}.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

        if st.button("Prepare Encrypted Vault", use_container_width=True):
            try:
                current_resume = st.session_state.get("resume_text_box", st.session_state.vault_resume)
                encrypted_blob = encrypt_workspace_vault(
                    username=vault_username,
                    passphrase=vault_passphrase,
                    api_keys=st.session_state.vault_api_keys,
                    default_resume=current_resume,
                    history=st.session_state.history,
                    cache=st.session_state.cache,
                )
                st.session_state.vault_user = vault_username.strip()
                st.session_state.ready_vault_blob = encrypted_blob
                st.session_state.ready_vault_name = f"{vault_username.strip().lower()}_workspace.vault"
            except Exception as exc:
                st.error(str(exc))

        if st.session_state.get("ready_vault_blob"):
            st.download_button(
                label=f"Download {st.session_state.ready_vault_name}",
                data=st.session_state.ready_vault_blob.encode("utf-8"),
                file_name=st.session_state.ready_vault_name,
                mime="application/json",
                use_container_width=True,
            )

    if st.session_state.history or st.session_state.cache or st.session_state.vault_user:
        if st.button("Lock & Clear Session", use_container_width=True):
            st.session_state.history = []
            st.session_state.cache = {}
            st.session_state.vault_api_keys = {}
            st.session_state.vault_resume = ""
            st.session_state.vault_user = ""
            st.session_state.pop("ready_vault_blob", None)
            st.rerun()


col1, col2 = st.columns(2)

with col1:
    resume_mode = st.radio(
        "Resume Input Method",
        ["Upload PDF", "Paste Text", "A/B Resume Variants (2–5)"],
        horizontal=True,
    )
    extracted_resume = ""
    uploaded_variant_pdfs = []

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

    elif resume_mode == "A/B Resume Variants (2–5)":
        uploaded_variant_pdfs = st.file_uploader(
            f"Upload 2–{MAX_RESUME_VARIANTS} Resume PDFs (or paste variants separated by --- below)",
            type=["pdf"],
            accept_multiple_files=True,
            key="variant_pdf_uploader",
        )
        if uploaded_variant_pdfs:
            st.info(f"{len(uploaded_variant_pdfs)} PDF variant(s) queued for A/B comparison.")

    resume_placeholder = (
        "Optional if PDFs uploaded above—otherwise paste 2–5 resume variants separated by --- on its own line "
        "(start a block with 'Variant: Backend' to label it)..."
        if resume_mode == "A/B Resume Variants (2–5)"
        else "Upload a PDF above or paste your skills, roles, and projects here..."
    )
    default_resume_val = extracted_resume or (
        st.session_state.vault_resume if resume_mode != "A/B Resume Variants (2–5)" else ""
    )
    resume_text = st.text_area(
        "Candidate Resume",
        value=default_resume_val,
        height=230,
        key="resume_text_box",
        placeholder=resume_placeholder,
    )


with col2:
    job_mode = st.radio(
        "Job Posting Input Method",
        ["Paste Text", "Fetch Job URL", "Batch Triage (Multiple Jobs)"],
        horizontal=True,
    )

    if job_mode == "Fetch Job URL":
        url_col, btn_col = st.columns([4, 1])
        with url_col:
            job_url = st.text_input(
                "Job Posting URL",
                placeholder="https://boards.greenhouse.io/... or company careers page",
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

    job_placeholder = (
        "Paste 2-10 job descriptions separated by --- on its own line..."
        if job_mode == "Batch Triage (Multiple Jobs)"
        else "Paste the job posting text here (or fetch from a URL above)..."
    )
    job_text = st.text_area(
        "Job Description",
        value=st.session_state.fetched_job_text if job_mode == "Fetch Job URL" else "",
        height=230 if job_mode == "Fetch Job URL" else 295,
        placeholder=job_placeholder,
    )

if st.button("Analyze Fit", type="primary"):
    if not api_key.strip():
        st.error(
            f"Enter your **{provider['env_key']}** in the sidebar (or unlock your `.vault` workspace) to run analysis."
        )

    elif not job_text.strip():
        st.warning("Please provide at least one job description.")
    elif resume_mode == "A/B Resume Variants (2–5)" and job_mode == "Batch Triage (Multiple Jobs)":
        st.warning("Use **A/B Resume Variants** against a single job posting (switch Job Posting mode to Paste Text or Fetch Job URL).")
    else:
        variants: list[tuple[str, str]] = []
        try:
            if resume_mode == "A/B Resume Variants (2–5)":
                if uploaded_variant_pdfs:
                    if len(uploaded_variant_pdfs) < 2 or len(uploaded_variant_pdfs) > MAX_RESUME_VARIANTS:
                        raise ValueError(
                            f"Upload between 2 and {MAX_RESUME_VARIANTS} PDF files (received {len(uploaded_variant_pdfs)})."
                        )
                    for pdf_file in uploaded_variant_pdfs:
                        extracted = extract_text_from_pdf(
                            pdf_file.getvalue(),
                            auto_redact=auto_redact_pii,
                        )
                        variants.append((pdf_file.name, extracted))
                else:
                    if not resume_text.strip():
                        raise ValueError("Upload 2–5 PDFs or paste 2–5 resume variants separated by '---'.")
                    raw_variants = parse_resume_variants(resume_text)
                    variants = [
                        (label, redact_pii(text) if auto_redact_pii else text)
                        for label, text in raw_variants
                    ]
            else:
                if not resume_text.strip():
                    raise ValueError("Please provide your candidate resume.")
                prepared = redact_pii(resume_text) if auto_redact_pii else resume_text
                variants = [("Primary Resume", prepared)]

            postings = (
                split_batch_jobs(job_text)
                if job_mode == "Batch Triage (Multiple Jobs)"
                else [job_text.strip()]
            )
        except ValueError as exc:
            st.warning(str(exc))
            st.stop()

        is_ab_mode = resume_mode == "A/B Resume Variants (2–5)"
        eval_pairs = (
            [(label, res_txt, postings[0]) for label, res_txt in variants]
            if is_ab_mode
            else [("Primary Resume", variants[0][1], job_txt) for job_txt in postings]
        )

        run_results = []
        total_items = len(eval_pairs)
        progress_bar = st.progress(0, text="Starting evaluation...") if total_items > 1 else None

        for idx, (variant_label, prepared_resume, single_job) in enumerate(eval_pairs):
            if progress_bar:
                item_noun = f"variant '{variant_label}'" if is_ab_mode else f"job {idx + 1}"
                progress_bar.progress(idx / total_items, text=f"Evaluating {item_noun} ({idx + 1}/{total_items})...")

            overlap_score, shared_terms = compute_lexical_overlap(prepared_resume, single_job)
            if overlap_score < min_lexical_overlap and not force_llm_override:
                label_prefix = f"Variant '{variant_label}'" if is_ab_mode else f"Job #{idx + 1}"
                msg = (
                    f"{label_prefix}: Skipped by Pre-LLM Gate ({overlap_score}% overlap < {min_lexical_overlap}% threshold; "
                    f"shared: {', '.join(shared_terms) or 'None'})."
                )
                if total_items == 1:
                    st.warning(f"**Pre-LLM Gate Triggered (`0` tokens used):** {msg}")
                    st.stop()
                else:
                    st.info(msg)
                    continue

            cache_key = compute_cache_key(prepared_resume, single_job, provider_name, model)

            if cache_key in st.session_state.cache:
                row = dict(st.session_state.cache[cache_key])
                row["resume_variant"] = variant_label
                row["latency_sec"] = 0.0
                row["total_tokens"] = 0
                row["cached"] = True
                if total_items == 1:
                    st.toast("Loaded identical analysis from SHA-256 cache (0 tokens used).")
                if not st.session_state.history or st.session_state.history[-1].get("cache_key") != cache_key:
                    st.session_state.history.append(row)
                run_results.append(row)
            else:
                spinner_msg = (
                    f"Evaluating {variant_label} ({idx + 1}/{total_items})..."
                    if total_items > 1
                    else "Classifying role, extracting skills, and validating schema..."
                )
                with st.spinner(spinner_msg):
                    try:
                        result, telemetry = analyze_job(
                            job_description=single_job,
                            my_resume=prepared_resume,
                            api_key=api_key.strip(),
                            base_url=provider["base_url"],
                            model=model.strip(),
                            groq_fallback_key=groq_fallback_key,
                        )
                        row = result.model_dump()
                        row["resume_variant"] = variant_label
                        row["provider"] = "Groq (Fallback)" if telemetry.get("fallback_used") else provider_name
                        row["model"] = telemetry.get("actual_model", model.strip())
                        row["latency_sec"] = telemetry["latency_sec"]
                        row["total_tokens"] = telemetry["total_tokens"]
                        row["cached"] = False
                        row["fallback_used"] = telemetry.get("fallback_used", False)
                        row["cache_key"] = cache_key
                        st.session_state.cache[cache_key] = row
                        st.session_state.history.append(row)
                        run_results.append(row)

                        if telemetry.get("fallback_used") and total_items == 1:
                            st.toast("Primary provider returned 503/429 — automatically failed over to Groq.")

                        if idx < total_items - 1:
                            time.sleep(1.5)
                    except Exception as exc:
                        st.error(f"Evaluation #{idx + 1} ({variant_label}) failed: {exc}")

        if progress_bar:
            progress_bar.progress(1.0, text="Evaluation complete!")

        if len(run_results) > 1:
            st.divider()
            if is_ab_mode:
                ranked = sorted(run_results, key=lambda r: r["match_score"], reverse=True)
                winner = ranked[0]
                st.subheader("A/B Resume Variant Comparison Leaderboard")
                st.success(
                    f"**Winning Variant:** `{winner['resume_variant']}` with **{winner['match_score']}/100** "
                    f"for **{winner['role_title']}** ({winner['job_family']})."
                )
                ab_df = pd.DataFrame([
                    {
                        "Rank": i + 1,
                        "Resume Variant": r["resume_variant"],
                        "Match Score": r["match_score"],
                        "Missing Skills": " | ".join(r["missing_skills"]) or "None",
                        "Score Reasoning": r["score_reasoning"],
                        "Source": "SHA-256 Cache" if r.get("cached") else r["provider"],
                    }
                    for i, r in enumerate(ranked)
                ])
                st.dataframe(ab_df, use_container_width=True, hide_index=True)
            else:
                st.subheader("Batch Triage Leaderboard (Ranked by Match Score)")
                ranked = sorted(run_results, key=lambda r: r["match_score"], reverse=True)
                leaderboard_df = pd.DataFrame([
                    {
                        "Rank": i + 1,
                        "Match Score": r["match_score"],
                        "Role Title": r["role_title"],
                        "Job Family": r["job_family"],
                        "Seniority": r["seniority"],
                        "Salary": r["salary_range"],
                        "Missing Skills": " | ".join(r["missing_skills"]) or "None",
                        "Source": "SHA-256 Cache" if r.get("cached") else r["provider"],
                    }
                    for i, r in enumerate(ranked)
                ])
                st.dataframe(leaderboard_df, use_container_width=True, hide_index=True)

if st.session_state.history:
    latest = st.session_state.history[-1]
    st.divider()
    st.subheader("Latest Analysis")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Match Score", f"{latest['match_score']} / 100")
    m2.metric("Job Family", latest["job_family"])
    m3.metric("Seniority", latest["seniority"])
    m4.metric("Salary", latest["salary_range"])

    variant_tag = f" | **Resume Variant:** `{latest['resume_variant']}`" if latest.get("resume_variant") else ""
    st.markdown(f"**Role:** {latest['role_title']}{variant_tag}")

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
