import os
import sys
from dotenv import load_dotenv

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from analyzer import PROVIDERS, analyze_job, compute_cache_key, get_api_key
from parsers import (
    MAX_BATCH_JOBS,
    MAX_RESUME_VARIANTS,
    _JobPageTextExtractor,
    compute_lexical_overlap,
    parse_resume_variants,
    parse_session_snapshot,
    redact_pii,
    sanitize_csv_cell,
    serialize_session_snapshot,
    split_batch_jobs,
)

load_dotenv()

SAMPLE_RESUME = """
Python & AI Engineer (2021 - 2024) with 3 years of experience building REST APIs with FastAPI,
Postgres databases, Docker containers, Pydantic structured outputs, and LLM RAG pipelines.
"""

TEST_CASES = [
    {
        "name": "Strong Backend Match (with Synonym Normalization)",
        "job": (
            "Mid-Level Python Backend Engineer ($120k - $140k). "
            "Required: Python, FastAPI, PostgreSQL, Docker. "
            "Nice to have: Kubernetes, AWS."
        ),
        "expected_seniority": "Mid-Level",
        "min_score": 75,
        "max_score": 100,
        "must_miss": [],
        "forbidden_rewrite_terms": ["kubernetes", "aws"],
    },
    {
        "name": "Strong AI / FDE Match",
        "job": (
            "Forward-Deployed AI Engineer. "
            "Required: Python, LLM structured outputs, RAG pipelines, rapid API prototyping. "
            "Nice to have: Docker."
        ),
        "expected_seniority": "Unknown",
        "min_score": 75,
        "max_score": 100,
        "must_miss": [],
        "forbidden_rewrite_terms": [],
    },
    {
        "name": "Weak Frontend Mismatch",
        "job": (
            "Senior Frontend Engineer. "
            "Required: React, TypeScript, Next.js, GraphQL, CSS. "
            "Nice to have: Figma."
        ),
        "expected_seniority": "Senior",
        "min_score": 0,
        "max_score": 35,
        "must_miss": ["React", "TypeScript"],
        "forbidden_rewrite_terms": ["react", "typescript", "next.js", "graphql", "figma"],
    },
]

def run_security_unit_checks() -> None:
    sample_pii = "Jane Doe | 2021 - 2024 | jane.doe@example.com | +1 (555) 234-5678 | 123 Main Street"
    scrubbed = redact_pii(sample_pii)
    assert "2021 - 2024" in scrubbed, "Phone regex falsely redacted date range"
    assert "[REDACTED_EMAIL]" in scrubbed, "Email redaction failed"
    assert "[REDACTED_PHONE]" in scrubbed, "Phone redaction failed"
    assert "[REDACTED_ADDRESS]" in scrubbed, "Address redaction failed"
    assert sanitize_csv_cell("=cmd|'/C calc'!A0").startswith("'="), "CSV formula sanitization failed"

    html_sample = (
        "<html><head><script>alert(1)</script></head><body>"
        "<nav>Home Jobs Login</nav>"
        "<main><h1>Backend Engineer</h1><p>Build Python FastAPI APIs.</p></main>"
        "<footer>Copyright 2026</footer></body></html>"
    )
    extractor = _JobPageTextExtractor()
    extractor.feed(html_sample)
    clean_html = extractor.get_clean_text()
    assert "Backend Engineer" in clean_html and "alert(1)" not in clean_html and "Login" not in clean_html

    low_score, _ = compute_lexical_overlap("Python FastAPI Docker Postgres", "Registered Nurse ICU Pediatric Care")
    high_score, _ = compute_lexical_overlap("Python FastAPI Docker Postgres", "Python FastAPI Backend Engineer")
    assert low_score < 8 and high_score > low_score, f"Lexical gate failed: low={low_score}, high={high_score}"

    key1 = compute_cache_key("resume", "job", "Gemini (AI Studio)", "gemini-2.5-flash")
    key2 = compute_cache_key("resume", "job", "Gemini (AI Studio)", "gemini-2.5-flash")
    assert key1 == key2 and len(key1) == 64, "Prompt-versioned cache key failed"

    jobs = split_batch_jobs("Job A description\n---\nJob B description\n---\nJob C description")
    assert len(jobs) == 3 and jobs[1] == "Job B description", "Batch job splitting failed"

    raw_variants = (
        "Variant: Backend Systems\nPython FastAPI Postgres Docker\n---\n"
        "Applied AI Engineer with RAG and Pydantic experience"
    )
    parsed_variants = parse_resume_variants(raw_variants)
    assert len(parsed_variants) == 2, "Expected 2 parsed resume variants"
    assert parsed_variants[0][0] == "Backend Systems", f"Unexpected custom label: {parsed_variants[0][0]}"
    assert parsed_variants[1][0] == "Variant 2", f"Unexpected default label: {parsed_variants[1][0]}"

    try:
        parse_resume_variants("Only one resume block without separator")
        raise AssertionError("Expected ValueError when fewer than 2 variants are provided")
    except ValueError:
        pass

    oversized_variants = "\n---\n".join(f"Resume variant {i}" for i in range(MAX_RESUME_VARIANTS + 1))
    try:
        parse_resume_variants(oversized_variants)
        raise AssertionError("Expected ValueError when exceeding MAX_RESUME_VARIANTS")
    except ValueError:
        pass

    sample_row = {
        "role_title": "Backend Engineer",
        "job_family": "Software Engineering (SDE)",
        "seniority": "Mid-Level",
        "salary_range": "$130k",
        "required_skills": ["Python"],
        "nice_to_have_skills": [],
        "missing_skills": [],
        "score_reasoning": "Strong Python fit.",
        "match_score": 90,
        "tailored_pitch": "Experienced Python engineer. Ready to ship APIs.",
        "resume_bullet_rewrites": [
            {
                "source_evidence": "Built REST APIs with FastAPI",
                "target_keyword": "Python APIs",
                "rewritten_bullet": "Engineered Python REST APIs using FastAPI.",
            }
        ],
        "cache_key": "abc123hash",
    }
    snap_str = serialize_session_snapshot([sample_row], {"abc123hash": sample_row})
    restored_hist, restored_cache = parse_session_snapshot(snap_str.encode("utf-8"))
    assert len(restored_hist) == 1 and "abc123hash" in restored_cache, "Session snapshot round-trip failed"

    print("Security & determinism unit checks passed (PII, HTML, CSV, lexical gate, batch splitter, JSON snapshot).\n")

def run_evals(provider_name: str = "Gemini (AI Studio)") -> None:
    run_security_unit_checks()

    provider = PROVIDERS[provider_name]
    api_key = get_api_key(provider_name)
    if not api_key:
        raise RuntimeError(f"Set {provider['env_key']} in .env before running evals.")

    passed = 0
    for case in TEST_CASES:
        print(f"Running eval: {case['name']}...")
        result, telemetry = analyze_job(
            job_description=case["job"],
            my_resume=SAMPLE_RESUME,
            api_key=api_key,
            base_url=provider["base_url"],
            model=provider["default_model"],
        )

        score_ok = case["min_score"] <= result.match_score <= case["max_score"]
        seniority_ok = result.seniority == case["expected_seniority"]
        family_ok = bool(result.job_family.strip())

        missing_lower = [s.lower() for s in result.missing_skills]
        gaps_ok = all(req.lower() in missing_lower for req in case["must_miss"])

        rewrites = result.resume_bullet_rewrites
        bullets_schema_ok = (
            1 <= len(rewrites) <= 4
            and all(
                bool(b.source_evidence.strip())
                and bool(b.target_keyword.strip())
                and bool(b.rewritten_bullet.strip())
                for b in rewrites
            )
        )

        rewritten_corpus = " ".join(b.rewritten_bullet.lower() for b in rewrites)
        no_hallucinations = all(
            term not in rewritten_corpus for term in case["forbidden_rewrite_terms"]
        )

        if score_ok and seniority_ok and family_ok and gaps_ok and bullets_schema_ok and no_hallucinations:
            print(
                f"  PASS | Family: {result.job_family} | Score: {result.match_score} "
                f"| Rewrites: {len(rewrites)} | Latency: {telemetry['latency_sec']}s"
            )
            passed += 1
        else:
            print(
                f"  FAIL | Family: {result.job_family} | Score: {result.match_score} "
                f"(expected {case['min_score']}-{case['max_score']}), "
                f"Seniority: {result.seniority} (expected {case['expected_seniority']}), "
                f"Missing: {result.missing_skills}, "
                f"BulletsOK: {bullets_schema_ok}, NoHallucinations: {no_hallucinations}"
            )

    print(f"\nEval Summary: {passed}/{len(TEST_CASES)} passed.")
    if passed != len(TEST_CASES):
        sys.exit(1)

if __name__ == "__main__":
    run_evals()
