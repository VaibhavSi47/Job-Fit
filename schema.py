from typing import Literal
from pydantic import BaseModel, Field


class JobAnalysis(BaseModel):
    role_title: str = Field(description="Official job title from the posting.")
    seniority: Literal["Intern", "Junior", "Mid-Level", "Senior", "Lead/Principal", "Unknown"] = Field(
        description="Inferred seniority level of the role."
    )
    salary_range: str = Field(
        description="Listed salary or compensation range, or 'Not specified' if absent."
    )
    match_score: int = Field(
        ge=0,
        le=100,
        description="Overall fit score from 0 to 100 comparing the resume against the job requirements.",
    )
    required_skills: list[str] = Field(
        description="Core technical and domain skills explicitly required by the job."
    )
    nice_to_have_skills: list[str] = Field(
        description="Preferred or bonus skills mentioned in the posting."
    )
    missing_skills: list[str] = Field(
        description="Required skills from the job posting that are missing from the candidate resume."
    )
    tailored_pitch: str = Field(
        description="A concise 2-sentence pitch highlighting why the candidate fits this specific role."
    )