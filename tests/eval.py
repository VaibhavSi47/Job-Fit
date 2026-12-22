import os
import sys
from dotenv import load_dotenv

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from analyzer import PROVIDERS, analyze_job, get_api_key

load_dotenv()

SAMPLE_RESUME = """
Python Developer with 3 years of experience building REST APIs with FastAPI,
PostgreSQL databases, Docker containers, and Pydantic data validation.
"""

TEST_CASES = [
    {
        "name": "Strong Backend Match",
        "job": (
            "Mid-Level Python Backend Engineer ($120k - $140k). "
            "Required: Python, FastAPI, PostgreSQL, Docker. "
            "Nice to have: Kubernetes, AWS."
        ),
        "expected_seniority": "Mid-Level",
        "min_score": 75,
        "max_score": 100,
        "must_miss": [],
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
    },
]


def run_evals(provider_name: str = "Gemini (AI Studio)") -> None:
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
        missing_lower = [s.lower() for s in result.missing_skills]
        gaps_ok = all(req.lower() in missing_lower for req in case["must_miss"])

        if score_ok and seniority_ok and gaps_ok:
            print(f"  PASS | Score: {result.match_score} | Seniority: {result.seniority}")
            passed += 1
        else:
            print(
                f"  FAIL | Score: {result.match_score} (expected {case['min_score']}-{case['max_score']}), "
                f"Seniority: {result.seniority} (expected {case['expected_seniority']}), "
                f"Missing: {result.missing_skills}"
            )

    print(f"\nEval Summary: {passed}/{len(TEST_CASES)} passed.")
    if passed != len(TEST_CASES):
        sys.exit(1)


if __name__ == "__main__":
    run_evals()
