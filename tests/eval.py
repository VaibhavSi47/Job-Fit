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
    decrypt_workspace_vault, 
    encrypt_workspace_vault,
    redact_pii,
    sanitize_csv_cell,
    split_batch_jobs,
)

load_dotenv()

SAMPLE_RESUME = """
Python & AI Engineer with 3 years of experience building REST APIs with FastAPI,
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
    sample_pii = (
        "Jane Doe | jane.doe@example.com | +1 (555) 234-5678 | "
        "123 Main Street | Software Engineer (2021 - 2024)"
    )
    scrubbed = redact_pii(sample_pii)
    assert "[REDACTED_EMAIL]" in scrubbed, "Email redaction failed"
    assert "[REDACTED_PHONE]" in scrubbed, "Phone redaction failed"
    assert "[REDACTED_ADDRESS]" in scrubbed, "Address redaction failed"
    assert "2021 - 2024" in scrubbed, f"Phone regex corrupted employment dates: {scrubbed}"

    assert sanitize_csv_cell("=cmd|'/C calc'!A0").startswith("'="), "CSV formula sanitization failed"

    low_score, _ = compute_lexical_overlap("Python FastAPI Docker Postgres", "Registered Nurse ICU Pediatric Care")
    high_score, _ = compute_lexical_overlap("Python FastAPI Docker Postgres", "Python FastAPI Backend Engineer")
    assert low_score < 8 and high_score > low_score, f"Lexical gate failed: low={low_score}, high={high_score}"

    sample_html = """
    <html>
      <nav>Home | Careers | Sign In</nav>
      <main>
        <h1>Senior AI Engineer</h1>
        <p>Build Python and FastAPI microservices in production.</p>
        <h2>Apply for this job</h2>
        <form><label>Resume/CV</label><button>Attach</button><option>LinkedIn Profile</option></form>
      </main>
      <footer>Privacy Policy</footer>
    </html>
    """
    extractor = _JobPageTextExtractor()
    extractor.feed(sample_html)
    clean_job_text = extractor.get_clean_text()
    assert "Senior AI Engineer" in clean_job_text and "FastAPI" in clean_job_text
    assert "Sign In" not in clean_job_text and "Privacy Policy" not in clean_job_text
    assert "Resume/CV" not in clean_job_text and "LinkedIn Profile" not in clean_job_text

    jobs = split_batch_jobs("Job A description\n---\nJob B description\n---\nJob C description")
    assert len(jobs) == 3 and jobs[1] == "Job B description", "Batch job splitting failed"

    try:
        split_batch_jobs("\n---\n".join(f"Job {i}" for i in range(MAX_BATCH_JOBS + 1)))
        raise AssertionError("Expected ValueError when exceeding MAX_BATCH_JOBS")
    except ValueError:
        pass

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

    cache_k = compute_cache_key("resume", "job", "Gemini (AI Studio)", "gemini-2.5-flash")
    assert len(cache_k) == 64, "Invalid SHA-256 cache key length"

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
            "[Python APIs] Engineered Python REST APIs using FastAPI (Source: Built REST APIs with FastAPI)."
        ],
        "cache_key": cache_k,
    }

    vault_blob = encrypt_workspace_vault(
        username="vaibhav",
        passphrase="StrongPassword#2026",
        api_keys={"Gemini (AI Studio)": "AIzaFakeKey123"},
        default_resume="Python & AI Engineer",
        history=[sample_row],
        cache={cache_k: sample_row},
    )
    unlocked = decrypt_workspace_vault(vault_blob.encode("utf-8"), "vaibhav", "StrongPassword#2026")
    assert unlocked["api_keys"]["Gemini (AI Studio)"] == "AIzaFakeKey123", "Vault API key restore failed"
    assert unlocked["default_resume"] == "Python & AI Engineer", "Vault default resume restore failed"
    assert len(unlocked["history"]) == 1 and cache_k in unlocked["cache"], "Vault history/cache restore failed"

    try:
        decrypt_workspace_vault(vault_blob.encode("utf-8"), "vaibhav", "WrongPassword")
        raise AssertionError("Expected ValueError on wrong vault passphrase")
    except ValueError:
        pass

    tampered_blob = vault_blob.replace('"format": "jobfit-vault-v1"', '"format": "jobfit-vault-v1" ')
    tampered_blob = tampered_blob[:-5] + "XXXX}"
    try:
        decrypt_workspace_vault(tampered_blob.encode("utf-8"), "vaibhav", "StrongPassword#2026")
        raise AssertionError("Expected ValueError on tampered vault ciphertext/MAC")
    except ValueError:
        pass

    print("Security & determinism unit checks passed (PII dates, CSV, lexical gate, URL form stripping, batch, A/B, encrypted vault).\n")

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
            and all(isinstance(b, str) and len(b.strip()) >= 10 for b in rewrites)
        )

        rewritten_bodies = [
            b.split("]", 1)[1].lower() if b.startswith("[") and "]" in b else b.lower()
            for b in rewrites
        ]
        rewritten_corpus = " ".join(rewritten_bodies)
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
