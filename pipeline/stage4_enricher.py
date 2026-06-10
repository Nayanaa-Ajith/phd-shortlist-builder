"""
Stage 4: Evidence Enricher
For each validated candidate, fetch their top papers from OpenAlex.
Every supervisor in the final output MUST have verifiable evidence.
This satisfies Requirement #3 from the assignment.
"""

import time
import logging
import requests

logger = logging.getLogger(__name__)

OPENALEX_BASE = "https://api.openalex.org"
HEADERS = {
    "User-Agent": "phd-shortlist-builder/1.0 (research tool; mailto:contact@example.com)"
}
RATE_LIMIT_DELAY = 0.4


def fetch_top_papers(works_api_url: str, max_papers: int = 5) -> list[dict]:
    """
    Fetch most-cited recent papers for a supervisor.
    Returns simplified paper evidence objects.
    """
    if not works_api_url:
        return []

    try:
        params = {
            "per-page": max_papers,
            "sort": "cited_by_count:desc",
            "filter": "publication_year:>2018",
            "select": "id,title,publication_year,doi,primary_location,cited_by_count,concepts"
        }
        resp = requests.get(
            works_api_url,
            params=params,
            headers=HEADERS,
            timeout=15
        )
        resp.raise_for_status()
        data = resp.json()
        works = data.get("results", [])
        time.sleep(RATE_LIMIT_DELAY)

        papers = []
        for w in works:
            doi = w.get("doi")
            venue = None
            loc = w.get("primary_location") or {}
            source = loc.get("source") or {}
            venue = source.get("display_name")

            # Extract top 3 concepts for this paper (for LLM context later)
            paper_concepts = []
            for c in sorted(
                w.get("concepts", []),
                key=lambda x: x.get("score", 0),
                reverse=True
            )[:3]:
                paper_concepts.append(c.get("display_name", ""))

            papers.append({
                "title": w.get("title", "Untitled"),
                "year": w.get("publication_year"),
                "cited_by_count": w.get("cited_by_count", 0),
                "doi": doi,
                "url": f"https://doi.org/{doi}" if doi else None,
                "venue": venue,
                "concepts": paper_concepts
            })

        return papers

    except requests.RequestException as e:
        logger.warning(f"Failed to fetch papers for {works_api_url}: {e}")
        return []


def fetch_author_profile_url(openalex_id: str) -> str:
    """
    Build a human-readable OpenAlex profile URL for this author.
    Useful as a verifiable link in the output.
    """
    # OpenAlex IDs look like https://openalex.org/A1234567890
    if openalex_id.startswith("https://"):
        return openalex_id
    return f"https://openalex.org/{openalex_id}"


def enrich_with_evidence(validated_candidates: list[dict]) -> list[dict]:
    """
    Main function for Stage 4.
    For each candidate, fetch their papers and attach as evidence.
    Drops candidates where we cannot find ANY evidence (papers).
    """
    enriched = []
    dropped_no_evidence = 0

    for i, candidate in enumerate(validated_candidates):
        logger.info(
            f"Enriching [{i+1}/{len(validated_candidates)}]: {candidate['name']}"
        )

        works_api_url = candidate.get("works_api_url", "")
        papers = fetch_top_papers(works_api_url, max_papers=5)

        if not papers:
            logger.warning(
                f"  No papers found for {candidate['name']} — dropping"
            )
            dropped_no_evidence += 1
            continue

        # Attach evidence
        candidate["evidence"] = {
            "papers": papers,
            "profile_url": fetch_author_profile_url(
                candidate.get("openalex_id", "")
            )
        }

        # Build a short research_focus summary from paper titles + concepts
        # This will feed into the why_match LLM prompt
        all_concepts = []
        for p in papers:
            all_concepts.extend(p.get("concepts", []))
        # Unique, ordered by frequency
        concept_freq = {}
        for c in all_concepts:
            concept_freq[c] = concept_freq.get(c, 0) + 1
        top_research_concepts = sorted(
            concept_freq, key=concept_freq.get, reverse=True
        )[:5]

        candidate["research_focus"] = ", ".join(top_research_concepts) if top_research_concepts else (
            ", ".join(candidate.get("top_concepts", [])[:3])
        )

        enriched.append(candidate)

    logger.info(
        f"\nEnrichment complete: {len(enriched)} enriched, "
        f"{dropped_no_evidence} dropped (no evidence)"
    )
    return enriched