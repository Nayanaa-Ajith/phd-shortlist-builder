"""
main.py — PhD Shortlist Builder
Run with: python main.py --profile sample_input/student_001.json

Requires:
  - GROQ_API_KEY environment variable set
  - Internet access (OpenAlex API, no key needed)

Produces:
  - sample_output/<student_id>.json
"""

import argparse
import json
import logging
import os
import sys
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger(__name__)

# Pipeline stages
from pipeline.stage1_extractor import extract_search_plan
from pipeline.stage2_discovery import discover_candidates
from pipeline.stage3_validation import validate_candidates
from pipeline.stage4_enricher import enrich_with_evidence
from pipeline.stage5_why_match import generate_all_why_matches
from pipeline.stage6_ranker import build_final_output, save_output
from pipeline.feedback_loop import load_feedback_store, apply_feedback_adjustments


def load_profile(path: str) -> dict:
    if not os.path.exists(path):
        logger.error(f"Profile not found: {path}")
        sys.exit(1)
    with open(path) as f:
        return json.load(f)


def run_pipeline(profile_path: str, groq_api_key: str, output_dir: str = "sample_output"):
    start_time = time.time()

    logger.info("=" * 60)
    logger.info("PhD SHORTLIST BUILDER — Starting pipeline")
    logger.info("=" * 60)

    # Load student profile
    student_profile = load_profile(profile_path)
    logger.info(f"Student: {student_profile['name']} ({student_profile['student_id']})")
    logger.info(f"Target countries: {student_profile['target_countries']}")
    logger.info(f"Research areas: {len(student_profile['research_interests'])}")

    # Stage 1: Extract + expand search terms
    logger.info("\n--- Stage 1: Research Area Extraction ---")
    search_plan = extract_search_plan(student_profile)
    logger.info(f"Expanded {len(search_plan['expanded_terms'])} research areas")

    # Stage 2: Discover candidates from OpenAlex
    logger.info("\n--- Stage 2: Supervisor Discovery (OpenAlex) ---")
    raw_candidates = discover_candidates(search_plan)
    logger.info(f"Raw candidates discovered: {len(raw_candidates)}")

    if not raw_candidates:
        logger.error("No candidates found. Check internet connection.")
        sys.exit(1)

    # Stage 3: Validate (career stage, domain, country)
    logger.info("\n--- Stage 3: Validation Gate ---")
    validated = validate_candidates(raw_candidates, student_profile)
    logger.info(f"Validated candidates: {len(validated)}")

    if len(validated) < 20:
        logger.warning(
            f"Only {len(validated)} candidates passed validation. "
            f"Consider relaxing filters or adding more search terms."
        )

    # Stage 4: Enrich with paper evidence
    logger.info("\n--- Stage 4: Evidence Enrichment ---")
    enriched = enrich_with_evidence(validated)
    logger.info(f"Enriched candidates with evidence: {len(enriched)}")

    # Apply feedback adjustments if store exists
    feedback_store = load_feedback_store()
    if feedback_store.get("total_outcomes_processed", 0) > 0:
        logger.info(
            f"\n--- Applying Feedback Adjustments "
            f"({feedback_store['total_outcomes_processed']} historical outcomes) ---"
        )
        enriched = apply_feedback_adjustments(enriched, feedback_store)

    # Stage 5: Generate why_match blurbs
    logger.info("\n--- Stage 5: Why-Match Generation (Groq/LLaMA) ---")
    with_why_match = generate_all_why_matches(enriched, student_profile, groq_api_key)

    # Stage 6: Rank and format output
    logger.info("\n--- Stage 6: Ranking and Output Formatting ---")
    elapsed = time.time() - start_time
    final_output = build_final_output(with_why_match, student_profile, elapsed)

    # Save output
    output_path = save_output(
        final_output,
        student_profile["student_id"],
        output_dir
    )

    # Print summary
    logger.info("\n" + "=" * 60)
    logger.info("PIPELINE COMPLETE")
    logger.info("=" * 60)
    logger.info(f"Total supervisors: {final_output['summary']['total_supervisors']}")
    logger.info(f"By tier: {final_output['summary']['by_tier']}")
    logger.info(f"By area: {final_output['summary']['by_research_area']}")
    logger.info(f"Elapsed: {elapsed:.1f}s")
    logger.info(f"Output: {output_path}")

    return final_output


def main():
    parser = argparse.ArgumentParser(description="PhD Shortlist Builder")
    parser.add_argument(
        "--profile",
        default="sample_input/student_001.json",
        help="Path to student profile JSON"
    )
    parser.add_argument(
        "--output-dir",
        default="sample_output",
        help="Directory for output JSON"
    )
    args = parser.parse_args()

    groq_api_key = os.environ.get("GROQ_API_KEY")
    if not groq_api_key:
        logger.error(
            "GROQ_API_KEY environment variable not set.\n"
            "Export it with: export GROQ_API_KEY=your_key_here"
        )
        sys.exit(1)

    run_pipeline(args.profile, groq_api_key, args.output_dir)


if __name__ == "__main__":
    main()