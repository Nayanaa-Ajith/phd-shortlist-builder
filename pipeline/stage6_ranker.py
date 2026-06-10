"""
Stage 6: Ranker and Output Formatter
Ranks final candidates and produces the clean output JSON.
Ensures schema consistency and coverage across research areas.
"""

import json
import logging
from datetime import datetime
from collections import defaultdict

logger = logging.getLogger(__name__)

# Target: at least this many per research area
MIN_PER_AREA = 5
# Hard cap on final output size
MAX_OUTPUT = 200
MIN_OUTPUT = 50


def score_candidate(candidate: dict) -> float:
    """
    Composite score for ranking. Higher = better.
    Weights:
      - Citation count (log scale, normalised): signals research impact
      - Works count (log scale): signals productivity
      - Evidence quality: number of papers with DOIs
      - Ambiguity penalty: flagged names score lower
    """
    import math

    citations = candidate.get("cited_by_count", 0)
    works = candidate.get("works_count", 0)
    papers = candidate.get("evidence", {}).get("papers", [])

    citation_score = math.log1p(citations) / 15.0       # normalise roughly 0–1
    works_score = math.log1p(works) / 10.0
    evidence_score = sum(1 for p in papers if p.get("doi")) / max(len(papers), 1)

    # Penalise ambiguous names slightly (they may need manual verification)
    ambiguity_penalty = 0.1 if candidate.get("validation", {}).get("name_ambiguity_flagged") else 0.0

    score = (citation_score * 0.5) + (works_score * 0.3) + (evidence_score * 0.2) - ambiguity_penalty
    return round(score, 4)


def ensure_area_coverage(
    candidates: list[dict],
    min_per_area: int = MIN_PER_AREA
) -> list[dict]:
    """
    Ensure each research area has at least min_per_area candidates in the final list.
    Strategy: rank globally, then top-up any under-represented area.
    """
    # Sort globally by score
    sorted_all = sorted(candidates, key=score_candidate, reverse=True)

    # Track what we have per area
    area_counts = defaultdict(int)
    selected = []
    deferred = []

    # First pass: greedily pick top-scored, track area balance
    for c in sorted_all:
        area = c.get("source_interest", "unknown")
        if area_counts[area] < min_per_area:
            selected.append(c)
            area_counts[area] += 1
        else:
            deferred.append(c)

    # Second pass: fill up to MAX_OUTPUT from deferred (already sorted)
    for c in deferred:
        if len(selected) >= MAX_OUTPUT:
            break
        selected.append(c)

    logger.info(
        f"Coverage: {dict(area_counts)} | "
        f"Total selected: {len(selected)}"
    )
    return selected


def format_supervisor_entry(candidate: dict, rank: int) -> dict:
    """
    Format a single supervisor into the output schema.
    See schema.md for field definitions.
    """
    papers = candidate.get("evidence", {}).get("papers", [])
    profile_url = candidate.get("evidence", {}).get("profile_url", "")

    return {
        "rank": rank,
        "supervisor_id": candidate.get("openalex_id", ""),
        "name": candidate.get("name", ""),
        "institution": candidate.get("institution", ""),
        "country": candidate.get("country_code", ""),
        "contact_email": None,    # Not obtainable from OpenAlex; email finder is a separate enrichment step
        "profile_url": profile_url,
        "research_focus": candidate.get("research_focus", ""),
        "top_concepts": candidate.get("top_concepts", []),
        "evidence": {
            "papers": [
                {
                    "title": p.get("title", ""),
                    "year": p.get("year"),
                    "venue": p.get("venue"),
                    "doi": p.get("doi"),
                    "url": p.get("url"),
                    "cited_by_count": p.get("cited_by_count", 0)
                }
                for p in papers
            ]
        },
        "why_match": candidate.get("why_match", ""),
        "tier": candidate.get("tier", "target"),
        "source_research_area": candidate.get("source_interest", ""),
        "data_quality_flags": {
            "name_ambiguity_flagged": candidate.get("validation", {}).get("name_ambiguity_flagged", False),
            "ambiguity_note": candidate.get("validation", {}).get("ambiguity_note")
        },
        "ranking_score": score_candidate(candidate)
    }


def build_final_output(
    enriched_candidates: list[dict],
    student_profile: dict,
    elapsed_seconds: float
) -> dict:
    """
    Main function for Stage 6.
    Produces the final output JSON conforming to schema.md.
    """
    # Ensure coverage across areas
    selected = ensure_area_coverage(enriched_candidates)

    # Re-sort selected by score for final ranking
    selected_sorted = sorted(selected, key=score_candidate, reverse=True)

    # Format each entry
    supervisors = [
        format_supervisor_entry(c, rank=i+1)
        for i, c in enumerate(selected_sorted)
    ]

    # Coverage stats for metadata
    area_coverage = defaultdict(int)
    tier_counts = defaultdict(int)
    for s in supervisors:
        area_coverage[s["source_research_area"]] += 1
        tier_counts[s["tier"]] += 1

    output = {
        "schema_version": "1.0",
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "elapsed_seconds": round(elapsed_seconds, 1),
        "student_id": student_profile["student_id"],
        "target_countries": student_profile.get("target_countries", []),
        "research_interests": student_profile.get("research_interests", []),
        "summary": {
            "total_supervisors": len(supervisors),
            "by_tier": dict(tier_counts),
            "by_research_area": dict(area_coverage),
            "coverage_note": (
                f"{len(supervisors)} supervisors across "
                f"{len(area_coverage)} research areas"
            )
        },
        "supervisors": supervisors
    }

    return output


def save_output(output: dict, student_id: str, output_dir: str = "sample_output") -> str:
    """Save output JSON to file and return path."""
    import os
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"{student_id}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    logger.info(f"Output saved to: {path}")
    return path