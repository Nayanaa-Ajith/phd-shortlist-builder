"""
Stage 5: Why-Match Generator
Uses Groq (LLaMA 3.3 70B) to generate a personalised why_match blurb
for each supervisor, grounded in their actual papers and the student's profile.

Key design principle: LLM is given ONLY verified, factual context.
It is NOT asked to discover facts — only to articulate the match.
This prevents hallucination of fake papers or credentials.
"""

import os
import time
import json
import logging
import requests

logger = logging.getLogger(__name__)

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"
RATE_LIMIT_DELAY = 3.0  # seconds between requests
MAX_RETRIES = 3         # retry on 429 with exponential backoff


def build_why_match_prompt(candidate: dict, student_profile: dict) -> str:
    """
    Build a tight, fact-grounded prompt for the why_match generation.
    All facts come from verified OpenAlex data — LLM only synthesizes language.
    """
    # Student context
    student_interests = student_profile.get("research_interests", [])
    student_skills = student_profile.get("skills", [])
    student_thesis = None
    for edu in student_profile.get("education", []):
        if edu.get("thesis"):
            student_thesis = edu["thesis"]

    student_pubs = [
        p["title"] for p in student_profile.get("publications", [])
    ]
    student_projects = [
        f"{p['name']}: {p['description']}"
        for p in student_profile.get("projects", [])
    ]

    # Supervisor context
    sup_name = candidate.get("name", "")
    sup_institution = candidate.get("institution", "")
    sup_research_focus = candidate.get("research_focus", "")
    papers = candidate.get("evidence", {}).get("papers", [])

    paper_lines = []
    for p in papers[:3]:  # Top 3 papers only
        line = f'- "{p["title"]}" ({p["year"]})'
        if p.get("venue"):
            line += f' — {p["venue"]}'
        if p.get("cited_by_count", 0) > 0:
            line += f' [{p["cited_by_count"]} citations]'
        paper_lines.append(line)
    papers_text = "\n".join(paper_lines) if paper_lines else "No recent papers available"

    prompt = f"""You are helping a graduate student write a personalised cold-email to a PhD supervisor.
Your task: write a 3-4 sentence "why_match" paragraph that explains specifically why this student is a strong fit for this supervisor's lab.

RULES:
- Reference specific paper titles from the supervisor's work listed below
- Reference specific projects or skills from the student's profile
- Be concrete, not generic — never say "passionate about research" or "strong background"
- Do NOT invent any papers, grants, or facts not listed below
- Do NOT mention the student's name
- Write in third person ("The student's work on X aligns with...")
- Keep to 3-4 sentences maximum

SUPERVISOR:
Name: {sup_name}
Institution: {sup_institution}
Research focus: {sup_research_focus}
Recent papers:
{papers_text}

STUDENT PROFILE:
Research interests: {', '.join(student_interests)}
M.Tech thesis: {student_thesis or 'Not specified'}
Publications: {', '.join(student_pubs) if student_pubs else 'None listed'}
Key projects:
{chr(10).join('- ' + p for p in student_projects)}
Skills: {', '.join(student_skills[:10])}

Write only the why_match paragraph. No preamble, no explanation."""

    return prompt


def generate_why_match(candidate: dict, student_profile: dict, groq_api_key: str) -> str:
    """
    Call Groq API to generate the why_match blurb.
    Returns a string paragraph.
    """
    prompt = build_why_match_prompt(candidate, student_profile)

    headers = {
        "Authorization": f"Bearer {groq_api_key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "max_tokens": 200,
        "temperature": 0.4  # Low temp for factual, grounded output
    }

    try:
        resp = requests.post(
            GROQ_API_URL,
            headers=headers,
            json=payload,
            timeout=30
        )
        resp.raise_for_status()
        data = resp.json()
        why_match = data["choices"][0]["message"]["content"].strip()
        time.sleep(RATE_LIMIT_DELAY)
        return why_match

    except requests.RequestException as e:
        logger.warning(f"Groq API call failed for {candidate['name']}: {e}")
        return _fallback_why_match(candidate, student_profile)


def _fallback_why_match(candidate: dict, student_profile: dict) -> str:
    """
    Template-based fallback if Groq API is unavailable.
    Still grounded in real data, just less natural language.
    """
    papers = candidate.get("evidence", {}).get("papers", [])
    paper_title = papers[0]["title"] if papers else "recent work"
    interests = student_profile.get("research_interests", [])
    interest = interests[0] if interests else "machine learning"
    thesis = None
    for edu in student_profile.get("education", []):
        if edu.get("thesis"):
            thesis = edu["thesis"]

    return (
        f"The student's focus on {interest} directly aligns with "
        f"{candidate['name']}'s research, particularly their work on '{paper_title}'. "
        f"{'The student completed a thesis on ' + thesis + ', demonstrating relevant technical depth.' if thesis else ''} "
        f"This match represents a strong overlap in both research area and methodology."
    ).strip()


def assign_tier(candidate: dict, student_profile: dict) -> str:
    """
    Assign reach / target / safety tier based on citation count and works count.
    Heuristic: highly cited PIs at top institutions = reach.
    """
    citations = candidate.get("cited_by_count", 0)
    works = candidate.get("works_count", 0)

    # Top-tier labs (very prolific, highly cited)
    if citations > 10000 or works > 200:
        return "reach"
    # Mid-tier: solid established PI
    elif citations > 2000 or works > 50:
        return "target"
    # Emerging PI or smaller lab
    else:
        return "safety"


# Groq free tier: ~30 req/min, ~6000 tokens/min
# We use LLM for top 60 candidates (ranked by score) and fallback for the rest
# This keeps Stage 5 under 4 minutes and total pipeline under 15 minutes
GROQ_LLM_CAP = 25


def generate_all_why_matches(
    enriched_candidates: list[dict],
    student_profile: dict,
    groq_api_key: str
) -> list[dict]:
    """
    Main function for Stage 5.
    Adds why_match and tier to each candidate.
    Uses Groq LLM for top GROQ_LLM_CAP candidates only to stay within
    free tier rate limits and the 15-minute latency requirement.
    Remaining candidates get a grounded template fallback.
    """
    import math

    def quick_score(c):
        return math.log1p(c.get("cited_by_count", 0))

    # Sort by citation score so LLM budget goes to highest-quality candidates
    sorted_candidates = sorted(enriched_candidates, key=quick_score, reverse=True)
    llm_set = set(c["openalex_id"] for c in sorted_candidates[:GROQ_LLM_CAP])

    for i, candidate in enumerate(enriched_candidates):
        use_llm = candidate.get("openalex_id", "") in llm_set

        logger.info(
            f"Generating why_match [{i+1}/{len(enriched_candidates)}]: "
            f"{candidate['name']} ({'LLM' if use_llm else 'template'})"
        )

        if use_llm:
            candidate["why_match"] = generate_why_match(
                candidate, student_profile, groq_api_key
            )
        else:
            candidate["why_match"] = _fallback_why_match(candidate, student_profile)

        candidate["tier"] = assign_tier(candidate, student_profile)

    llm_count = sum(1 for c in enriched_candidates if c.get("openalex_id","") in llm_set)
    logger.info(f"Why-match complete: {llm_count} LLM-generated, {len(enriched_candidates)-llm_count} template")
    return enriched_candidates