from typing import Literal
from pydantic import BaseModel, Field


class BulletRewrite(BaseModel):
    source_evidence: str = Field(
        description="Exact project, role, or skill phrase from <resume> that this bullet is based on."
    )
    target_keyword: str = Field(
        description="Exact keyword or requirement from <job_description> being addressed."
    )
    rewritten_bullet: str = Field(
        description="Truthful, concise (<28 words) ATS-aligned resume bullet using only verified facts."
    )


class JobAnalysis(BaseModel):
    role_title: str = Field(description="Official job title from the posting.")
    job_family: str = Field(
        description=(
            "Detected primary engineering track from the posting, e.g., "
            "'Software Engineering (SDE)', 'AI / ML Engineering', 'Data Engineering', "
            "'Cloud / DevOps / SRE', 'Forward-Deployed / Solutions Engineering', "
            "or another concise domain label."
        )
    )
    seniority: Literal["Intern", "Junior", "Mid-Level", "Senior", "Lead/Principal", "Unknown"] = Field(
        description="Inferred seniority level of the role."
    )
    salary_range: str = Field(
        description="Listed salary or compensation range, or 'Not specified' if absent."
    )
    required_skills: list[str] = Field(
        description="Core technical and domain skills explicitly required by the job."
    )
    nice_to_have_skills: list[str] = Field(
        description="Preferred or bonus skills mentioned in the posting."
    )
    missing_skills: list[str] = Field(
        description="Required skills from the job posting that are genuinely absent from the candidate resume."
    )
    score_reasoning: str = Field(
        description="Brief 1-sentence justification for the match score citing exact skill and domain evidence."
    )
    match_score: int = Field(
        ge=0,
        le=100,
        description="Overall fit score from 0 to 100 anchored to the scoring rubric.",
    )
    tailored_pitch: str = Field(
        description="Exactly 2 concrete sentences mapping verified candidate experience to the role's primary technical need."
    )
    resume_bullet_rewrites: list[BulletRewrite] = Field(
        description=(
            "2 to 3 truthful, ATS-aligned resume bullet upgrades that reframe the candidate's "
            "existing verified projects/skills using terminology from the job posting without fabricating experience."
        )
    )
