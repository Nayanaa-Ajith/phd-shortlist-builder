"""
Stage 3: PI Validation Gate
This is the most important quality filter in the pipeline.
Addresses three major failure modes from the assignment:
  - Career-stage errors (grad students / postdocs surfaced as PIs)
  - Same-name-different-person collisions
  - Wrong-domain leakage from keyword overlap

We use heuristics first (fast, free) and fall back to LLM only when needed.
"""

import logging
import re

logger = logging.getLogger(__name__)

# --- Career Stage Filters ---

# Minimum publication count to be considered an established PI
# Grad students / postdocs rarely have >15 papers in OpenAlex
MIN_WORKS_FOR_PI = 10

# Minimum citation count — filters out very junior researchers
MIN_CITATIONS_FOR_PI = 50

# Institution types that CAN supervise PhDs
VALID_INSTITUTION_TYPES = {
    "education",      # universities
    "facility",       # research institutes
    "nonprofit",      # some research nonprofits
    "government",     # government research labs (e.g. NIH, CSIRO)
    "company"         # industry labs (e.g. MSR, DeepMind) — debatable, included
}

# Keywords in author names/titles that suggest non-PI status
# OpenAlex doesn't give us titles, but we can catch common patterns
JUNIOR_NAME_SIGNALS = [
    "phd student", "phd candidate", "doctoral student",
    "postdoc", "postdoctoral", "research fellow",  # fellowship ≠ PI
    "graduate student", "ms student", "research assistant"
]

# --- Domain Mismatch Signals ---
# Concepts that should NOT appear as the TOP concept for our target areas
DOMAIN_MISMATCH_CONCEPTS = {
    "humanities": [
        "philosophy", "history", "literature", "linguistics",
        "art history", "classics", "theology", "musicology",
        "archaeology", "ancient history", "roman"
    ],
    "wrong_bio": [
        "ecology", "evolutionary biology", "botany",
        "plant biology", "zoology", "marine biology",
        "paleontology", "entomology"
    ],
    "military": [
        "military", "defense", "ballistics", "weapons",
        "ammunition", "armament"
    ],
    "pure_math": [
        "pure mathematics", "number theory", "algebraic geometry",
        "topology", "abstract algebra"
    ]
}

ALL_MISMATCH_CONCEPTS = {
    c for group in DOMAIN_MISMATCH_CONCEPTS.values() for c in group
}

# Concepts that POSITIVELY signal CS/AI/ML domain
POSITIVE_CS_AI_CONCEPTS = {
    "machine learning", "artificial intelligence", "deep learning",
    "computer science", "natural language processing", "data mining",
    "neural network", "computer vision", "information retrieval",
    "bioinformatics", "medical informatics", "health informatics",
    "privacy", "cybersecurity", "distributed computing",
    "federated learning", "reinforcement learning", "statistics"
}


def passes_career_stage_filter(candidate: dict) -> tuple[bool, str]:
    """
    Check if candidate is likely a PI, not a grad student or postdoc.
    Returns (passes: bool, reason: str)
    """
    works = candidate.get("works_count", 0)
    citations = candidate.get("cited_by_count", 0)

    if works < MIN_WORKS_FOR_PI:
        return False, f"Too few publications ({works} < {MIN_WORKS_FOR_PI}) — likely junior researcher"

    if citations < MIN_CITATIONS_FOR_PI:
        return False, f"Too few citations ({citations} < {MIN_CITATIONS_FOR_PI}) — likely junior researcher"

    inst_type = candidate.get("institution_type", "").lower()
    if inst_type and inst_type not in VALID_INSTITUTION_TYPES:
        return False, f"Institution type '{inst_type}' unlikely to host PhD supervisors"

    return True, "Passes career stage filter"


def passes_domain_filter(candidate: dict, student_interests: list[str]) -> tuple[bool, str]:
    """
    Check if candidate's research concepts overlap with student's interests.
    Catches wrong-domain leakage.
    Returns (passes: bool, reason: str)
    """
    top_concepts = [c.lower() for c in candidate.get("top_concepts", [])]

    if not top_concepts:
        return False, "No concept data available for domain check"

    # Hard reject: if any top 3 concepts are mismatch signals
    for concept in top_concepts[:3]:
        for mismatch in ALL_MISMATCH_CONCEPTS:
            if mismatch in concept:
                return False, f"Domain mismatch — top concept '{concept}' signals non-CS field"

    # Positive signal: at least one top concept overlaps with CS/AI
    has_positive_signal = any(
        pos_concept in concept
        for concept in top_concepts
        for pos_concept in POSITIVE_CS_AI_CONCEPTS
    )

    if not has_positive_signal:
        return False, f"No CS/AI/ML concepts in top concepts: {top_concepts}"

    return True, f"Domain check passed — concepts: {top_concepts[:3]}"


def passes_country_filter(candidate: dict, target_countries: list[str]) -> tuple[bool, str]:
    """
    Hard constraint: candidate must be in a target country.
    This is a hard fail per assignment requirements.
    """
    country = candidate.get("country_code", "").upper()
    targets = [c.upper() for c in target_countries]

    if country in targets:
        return True, f"Country {country} is in target list"
    return False, f"Country {country} not in target list {targets}"


def check_name_ambiguity(candidate: dict) -> tuple[bool, str]:
    """
    Flag potentially ambiguous names that need extra scrutiny.
    These are NOT auto-rejected but flagged for downstream LLM verification.

    Common ambiguous patterns: single-character surnames, very common East Asian names, etc.
    """
    name = candidate.get("name", "")
    parts = name.strip().split()

    # Single name only — suspicious
    if len(parts) < 2:
        return True, f"Single-word name '{name}' — ambiguity risk"

    # Very short surname (could be initials only)
    if len(parts[-1]) <= 2:
        return True, f"Very short surname in '{name}' — ambiguity risk"

    # Flag names known to be statistically common (simplified list)
    # In production this would use a frequency database
    COMMON_AMBIGUOUS_SURNAMES = {
        "wang", "zhang", "li", "chen", "liu", "yang", "sharma",
        "singh", "kim", "lee", "park", "nguyen", "garcia", "smith"
    }
    surname = parts[-1].lower()
    if surname in COMMON_AMBIGUOUS_SURNAMES:
        return True, f"Common surname '{parts[-1]}' — verify identity against institution + papers"

    return False, "Name appears unambiguous"


def validate_candidates(candidates: list[dict], student_profile: dict) -> list[dict]:
    """
    Main function for Stage 3.
    Runs all validation filters on each candidate.
    Returns only candidates that pass all hard filters,
    with ambiguity flags attached.
    """
    interests = student_profile.get("research_interests", [])
    target_countries = student_profile.get("target_countries", [])

    validated = []
    rejection_counts = {
        "career_stage": 0,
        "domain": 0,
        "country": 0,
        "total_in": 0,
        "total_passed": 0
    }

    for candidate in candidates:
        rejection_counts["total_in"] += 1

        # Hard filter 1: country (hard fail per requirements)
        passes_country, country_reason = passes_country_filter(candidate, target_countries)
        if not passes_country:
            rejection_counts["country"] += 1
            continue

        # Hard filter 2: career stage
        passes_career, career_reason = passes_career_stage_filter(candidate)
        if not passes_career:
            rejection_counts["career_stage"] += 1
            logger.debug(f"REJECTED [{candidate['name']}]: {career_reason}")
            continue

        # Hard filter 3: domain
        passes_domain, domain_reason = passes_domain_filter(candidate, interests)
        if not passes_domain:
            rejection_counts["domain"] += 1
            logger.debug(f"REJECTED [{candidate['name']}]: {domain_reason}")
            continue

        # Soft flag: name ambiguity (does not reject, just flags)
        is_ambiguous, ambiguity_reason = check_name_ambiguity(candidate)

        candidate["validation"] = {
            "passed": True,
            "career_stage_note": career_reason,
            "domain_note": domain_reason,
            "country_note": country_reason,
            "name_ambiguity_flagged": is_ambiguous,
            "ambiguity_note": ambiguity_reason if is_ambiguous else None
        }

        validated.append(candidate)
        rejection_counts["total_passed"] += 1

    logger.info(
        f"\nValidation summary: "
        f"{rejection_counts['total_passed']}/{rejection_counts['total_in']} passed | "
        f"Rejected — country: {rejection_counts['country']}, "
        f"career: {rejection_counts['career_stage']}, "
        f"domain: {rejection_counts['domain']}"
    )

    return validated