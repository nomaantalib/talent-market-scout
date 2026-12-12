"""Canonical skill extraction & frequency counting (counted at most once per posting)."""

from __future__ import annotations

import re
from collections import Counter

from schemas.posting import JobPosting
from schemas.report import SkillCount

# Canonical skill -> regex patterns (aliases merged deterministically)
SKILL_PATTERNS: dict[str, re.Pattern[str]] = {
    "SQL": re.compile(r"\b(sql|t-sql|pl/sql|mysql|sqlite)\b", re.IGNORECASE),
    "PostgreSQL": re.compile(r"\b(postgres|postgresql)\b", re.IGNORECASE),
    "Python": re.compile(r"\b(python|python3)\b", re.IGNORECASE),
    "R": re.compile(r"(?<![a-zA-Z0-9])r(?![a-zA-Z0-9+#])"),
    "Excel": re.compile(r"\b(excel|ms excel|microsoft excel|vlookup|pivot tables?)\b", re.IGNORECASE),
    "Tableau": re.compile(r"\btableau\b", re.IGNORECASE),
    "Power BI": re.compile(r"\b(power\s*bi|powerbi)\b", re.IGNORECASE),
    "Looker": re.compile(r"\blooker\b", re.IGNORECASE),
    "Spark": re.compile(r"\b(spark|pyspark|apache spark)\b", re.IGNORECASE),
    "Airflow": re.compile(r"\b(airflow|apache airflow)\b", re.IGNORECASE),
    "dbt": re.compile(r"\bdbt\b", re.IGNORECASE),
    "Snowflake": re.compile(r"\bsnowflake\b", re.IGNORECASE),
    "BigQuery": re.compile(r"\bbigquery\b", re.IGNORECASE),
    "AWS": re.compile(r"\b(aws|amazon web services)\b", re.IGNORECASE),
    "GCP": re.compile(r"\b(gcp|google cloud|google cloud platform)\b", re.IGNORECASE),
    "Azure": re.compile(r"\bazure\b", re.IGNORECASE),
    "Docker": re.compile(r"\bdocker\b", re.IGNORECASE),
    "Kubernetes": re.compile(r"\b(kubernetes|k8s)\b", re.IGNORECASE),
    "Java": re.compile(r"\bjava\b", re.IGNORECASE),
    "JavaScript": re.compile(r"\b(javascript|ecmascript)\b", re.IGNORECASE),
    "TypeScript": re.compile(r"\btypescript\b", re.IGNORECASE),
    "React": re.compile(r"\breact(\.js|js)?\b", re.IGNORECASE),
    "Node.js": re.compile(r"\bnode(\.js|js)?\b", re.IGNORECASE),
    "Git": re.compile(r"\bgit\b", re.IGNORECASE),
    "Machine Learning": re.compile(r"\b(machine learning|scikit-learn|sklearn)\b", re.IGNORECASE),
    "Statistics": re.compile(r"\b(statistics|statistical|a/b testing|hypothesis testing)\b", re.IGNORECASE),
    "ETL": re.compile(r"\b(etl|elt|data pipelines?)\b", re.IGNORECASE),
    "Pandas": re.compile(r"\bpandas\b", re.IGNORECASE),
    "NumPy": re.compile(r"\bnumpy\b", re.IGNORECASE),
    "Terraform": re.compile(r"\bterraform\b", re.IGNORECASE),
    "CI/CD": re.compile(r"\b(ci/cd|github actions|jenkins)\b", re.IGNORECASE),
}

# Alias normalization for merging LLM-extracted skills across batches
ALIAS_MAP: dict[str, str] = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "powerbi": "Power BI",
    "power bi": "Power BI",
    "py": "Python",
    "python3": "Python",
    "k8s": "Kubernetes",
    "amazon web services": "AWS",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "ms excel": "Excel",
    "microsoft excel": "Excel",
    "js": "JavaScript",
    "ts": "TypeScript",
}


def canonicalize_skill(raw_skill: str) -> str:
    cleaned = raw_skill.strip()
    return ALIAS_MAP.get(cleaned.lower(), cleaned)


def extract_and_count_skills(
    postings: list[JobPosting],
    extra_llm_skills: list[str] | None = None,
    top_n: int = 12,
) -> list[SkillCount]:
    """Count canonical skills at most once per posting, merged with any batch-extracted skills."""
    total = len(postings)
    if total == 0:
        return []

    counter: Counter[str] = Counter()
    for p in postings:
        blob = f"{p.title}\n{p.description}"
        matched_in_posting: set[str] = set()
        for skill_name, pattern in SKILL_PATTERNS.items():
            if pattern.search(blob):
                matched_in_posting.add(skill_name)
        for sk in matched_in_posting:
            counter[sk] += 1

    # Merge any additional LLM-discovered canonical skills not already in SKILL_PATTERNS
    if extra_llm_skills:
        for raw_sk in extra_llm_skills:
            canon = canonicalize_skill(raw_sk)
            if canon and canon not in counter:
                # Verify against postings deterministically so counts are exact
                pat = re.compile(rf"\b{re.escape(canon)}\b", re.IGNORECASE)
                hits = sum(1 for p in postings if pat.search(f"{p.title}\n{p.description}"))
                if hits > 0:
                    counter[canon] = hits

    return [
        SkillCount(
            skill=sk,
            postings_count=cnt,
            share_pct=round((cnt / total) * 100.0, 1),
        )
        for sk, cnt in counter.most_common(top_n)
    ]
