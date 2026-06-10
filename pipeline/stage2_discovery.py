"""
Stage 2: Supervisor Discovery via OpenAlex API
Strategy: query WORKS (papers) by keyword + country, then extract authors.
This is the correct way to use OpenAlex — author search is unreliable for
multi-word queries, but works search is robust.

OpenAlex is free, open, no API key required.
Docs: https://docs.openalex.org/
"""

import time
import requests
import logging
from typing import Optional

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

OPENALEX_BASE = "https://api.openalex.org"
HEADERS = {
    "User-Agent": "phd-shortlist-builder/1.0 (research tool; mailto:contact@example.com)"
}
RATE_LIMIT_DELAY = 0.5


def search_works_by_keyword(
    search_term: str,
    country_codes: list[str],
    per_page: int = 25,
    max_pages: int = 2
) -> list[dict]:
    """
    Search OpenAlex WORKS by keyword + country filter on author institution.
    Returns raw work objects with authorship info.
    """
    all_works = []
    country_filter = "|".join(country_codes)  # OR across countries

    for page in range(1, max_pages + 1):
        params = {
            "search": search_term,
            "filter": (
                f"authorships.institutions.country_code:{country_filter},"
                f"publication_year:>2018,"
                f"type:article"
            ),
            "per-page": per_page,
            "page": page,
            "sort": "cited_by_count:desc",
            "select": (
                "id,title,publication_year,cited_by_count,"
                "authorships,primary_location,doi,concepts"
            )
        }

        try:
            resp = requests.get(
                f"{OPENALEX_BASE}/works",
                params=params,
                headers=HEADERS,
                timeout=15
            )
            resp.raise_for_status()
            data = resp.json()
            results = data.get("results", [])

            if not results:
                break

            all_works.extend(results)
            logger.info(
                f"  '{search_term}' page {page}: {len(results)} works"
            )
            time.sleep(RATE_LIMIT_DELAY)

        except requests.RequestException as e:
            logger.warning(f"OpenAlex works request failed: {e}")
            time.sleep(2)
            continue

    return all_works


def extract_authors_from_works(
    works: list[dict],
    target_country_codes: list[str],
    search_term: str,
    source_interest: str
) -> list[dict]:
    """
    Extract unique authors from work objects.
    Only keep authors whose institution is in target countries.
    Returns author candidate dicts.
    """
    seen_ids = set()
    candidates = []
    target_codes_upper = [c.upper() for c in target_country_codes]

    for work in works:
        authorships = work.get("authorships", [])

        # Only look at corresponding/first authors (position == "first")
        # to reduce chance of pulling in junior co-authors
        first_authors = [
            a for a in authorships
            if a.get("author_position") in ("first", "corresponding")
        ]
        # Fallback: if no first author tagged, take all
        if not first_authors:
            first_authors = authorships[:2]  # cap at 2 per paper

        for authorship in first_authors:
            author = authorship.get("author", {})
            author_id = author.get("id", "")

            if not author_id or author_id in seen_ids:
                continue

            # Check institution country
            institutions = authorship.get("institutions", [])
            matching_inst = None
            for inst in institutions:
                if not inst:
                    continue
                inst_country = (inst.get("country_code") or "").upper()
                if inst_country in target_codes_upper:
                    matching_inst = inst
                    break

            if not matching_inst:
                continue

            seen_ids.add(author_id)

            # Extract paper concepts for domain checking
            paper_concepts = [
                c.get("display_name", "")
                for c in sorted(
                    work.get("concepts", []),
                    key=lambda x: x.get("score", 0),
                    reverse=True
                )[:5]
            ]

            candidates.append({
                "openalex_id": author_id,
                "name": author.get("display_name", ""),
                "institution": matching_inst.get("display_name", ""),
                "country_code": matching_inst.get("country_code", "").upper(),
                "institution_type": matching_inst.get("type", ""),
                "works_count": author.get("works_count", 0),
                "cited_by_count": author.get("cited_by_count", 0),
                "top_concepts": paper_concepts,
                "works_api_url": f"{OPENALEX_BASE}/works?filter=authorships.author.id:{author_id}",
                "source_interest": source_interest,
                "search_term_used": search_term,
                # Attach the paper that led us here as seed evidence
                "seed_paper": {
                    "title": work.get("title", ""),
                    "year": work.get("publication_year"),
                    "doi": work.get("doi"),
                    "cited_by_count": work.get("cited_by_count", 0)
                }
            })

    return candidates


def fetch_author_details(author_id: str) -> Optional[dict]:
    """
    Fetch full author details from OpenAlex to get works_count + cited_by_count.
    These are needed for career-stage validation.
    """
    try:
        resp = requests.get(
            f"{OPENALEX_BASE}/authors/{author_id.split('/')[-1]}",
            headers=HEADERS,
            timeout=15
        )
        resp.raise_for_status()
        data = resp.json()
        time.sleep(RATE_LIMIT_DELAY)
        return data
    except requests.RequestException:
        return None


def enrich_author_stats(candidates: list[dict]) -> list[dict]:
    """
    Batch-fetch author stats using OpenAlex filter API (up to 50 IDs per call).
    Much faster than one request per author.
    """
    # Split into batches of 50
    needs_enrichment = [c for c in candidates if c.get("works_count", 0) == 0]
    already_ok = [c for c in candidates if c.get("works_count", 0) > 0]

    if not needs_enrichment:
        return candidates

    logger.info(f"  Batch enriching {len(needs_enrichment)} authors...")

    # Build id->candidate map
    id_map = {}
    for c in needs_enrichment:
        short_id = c["openalex_id"].split("/")[-1]
        id_map[short_id] = c

    batch_size = 50
    ids = list(id_map.keys())

    for i in range(0, len(ids), batch_size):
        batch = ids[i:i+batch_size]
        pipe_ids = "|".join(batch)
        try:
            resp = requests.get(
                f"{OPENALEX_BASE}/authors",
                params={
                    "filter": f"openalex_id:{pipe_ids}",
                    "per-page": batch_size,
                    "select": "id,works_count,cited_by_count,x_concepts"
                },
                headers=HEADERS,
                timeout=20
            )
            resp.raise_for_status()
            results = resp.json().get("results", [])
            for r in results:
                rid = r.get("id", "").split("/")[-1]
                if rid in id_map:
                    id_map[rid]["works_count"] = r.get("works_count", 0)
                    id_map[rid]["cited_by_count"] = r.get("cited_by_count", 0)
                    concepts = [
                        c.get("display_name", "")
                        for c in sorted(
                            r.get("x_concepts", []),
                            key=lambda x: x.get("score", 0),
                            reverse=True
                        )[:5]
                    ]
                    if concepts:
                        id_map[rid]["top_concepts"] = concepts
            time.sleep(RATE_LIMIT_DELAY)
            logger.info(f"  Enriched batch {i//batch_size + 1}: {len(results)} authors")
        except requests.RequestException as e:
            logger.warning(f"Batch enrichment failed: {e}")

    return already_ok + list(id_map.values())


def discover_candidates(search_plan: dict) -> list[dict]:
    """
    Main function for Stage 2.
    Queries OpenAlex works per search term, extracts authors, deduplicates.
    """
    seen_ids = set()
    all_candidates = []
    country_codes = search_plan["country_filters"]

    for interest, terms in search_plan["expanded_terms"].items():
        logger.info(f"\nSearching for area: {interest}")

        for term in terms[:3]:  # top 3 terms per area
            logger.info(f"  Query: '{term}'")
            works = search_works_by_keyword(
                search_term=term,
                country_codes=country_codes,
                per_page=25,
                max_pages=2
            )

            candidates = extract_authors_from_works(
                works, country_codes, term, interest
            )

            for c in candidates:
                if c["openalex_id"] not in seen_ids:
                    seen_ids.add(c["openalex_id"])
                    all_candidates.append(c)

    logger.info(f"\nTotal unique candidates before stat enrichment: {len(all_candidates)}")

    # Enrich author stats for career-stage validation
    logger.info("Fetching author stats for career-stage validation...")
    all_candidates = enrich_author_stats(all_candidates)

    logger.info(f"Total unique candidates discovered: {len(all_candidates)}")
    return all_candidates