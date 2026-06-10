"""
Bonus: Feedback Loop — Outcome-Driven Shortlist Improvement
Ingests a CSV of email outcomes and improves future shortlists.

Design philosophy:
  We treat the outcome stream as a weak supervision signal.
  We do NOT retrain a model (overkill for 72h, and sparse signal).
  Instead, we maintain a lightweight score adjustment store that:
    1. Boosts supervisors / institutions / areas with positive outcomes
    2. Penalises supervisors with WRONG_PERSON / BOUNCE outcomes
    3. Learns area-level and country-level patterns over time

Outcome taxonomy (from assignment):
  POSITIVE: ADMIT, INTERVIEW, POSITIVE_REPLY
  NEUTRAL:  NO_REPLY, OUT_OF_OFFICE, NOT_RECRUITING
  NEGATIVE: REJECT, BOUNCE, WRONG_PERSON
"""

import csv
import json
import os
import logging
from collections import defaultdict
from datetime import datetime

logger = logging.getLogger(__name__)

OUTCOME_WEIGHTS = {
    "ADMIT":           +3.0,
    "INTERVIEW":       +2.0,
    "POSITIVE_REPLY":  +1.5,
    "NO_REPLY":        +0.0,   # neutral — professor may just be busy
    "OUT_OF_OFFICE":   +0.0,   # neutral
    "NOT_RECRUITING":  -0.5,   # soft negative — timing issue, not quality issue
    "REJECT":          -1.0,
    "BOUNCE":          -2.0,   # email bounced — likely bad contact info
    "WRONG_PERSON":    -3.0,   # our worst failure mode
}

FEEDBACK_STORE_PATH = "feedback_store.json"


def load_feedback_store(path: str = FEEDBACK_STORE_PATH) -> dict:
    """Load existing feedback store or create a fresh one."""
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return {
        "supervisor_scores": {},    # supervisor_id -> cumulative score
        "institution_scores": {},   # institution -> cumulative score
        "area_scores": {},          # research area -> cumulative score
        "wrong_person_ids": [],     # supervisor IDs confirmed WRONG_PERSON
        "last_updated": None,
        "total_outcomes_processed": 0
    }


def save_feedback_store(store: dict, path: str = FEEDBACK_STORE_PATH):
    """Persist feedback store to disk."""
    store["last_updated"] = datetime.utcnow().isoformat() + "Z"
    with open(path, "w") as f:
        json.dump(store, f, indent=2)
    logger.info(f"Feedback store updated: {path}")


def ingest_outcomes_csv(csv_path: str, store: dict) -> dict:
    """
    Read outcomes CSV and update the feedback store.

    CSV format (from assignment):
      student_id, supervisor_id, institution, area, sent_at, outcome
    """
    if not os.path.exists(csv_path):
        logger.error(f"CSV file not found: {csv_path}")
        return store

    processed = 0
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            supervisor_id = row.get("supervisor_id", "").strip()
            institution = row.get("institution", "").strip()
            area = row.get("area", "").strip()
            outcome = row.get("outcome", "").strip().upper()

            if outcome not in OUTCOME_WEIGHTS:
                logger.warning(f"Unknown outcome '{outcome}' — skipping")
                continue

            weight = OUTCOME_WEIGHTS[outcome]

            # Update supervisor-level score
            store["supervisor_scores"][supervisor_id] = (
                store["supervisor_scores"].get(supervisor_id, 0.0) + weight
            )

            # Track confirmed wrong-person IDs — hard blacklist
            if outcome == "WRONG_PERSON":
                if supervisor_id not in store["wrong_person_ids"]:
                    store["wrong_person_ids"].append(supervisor_id)
                    logger.warning(
                        f"WRONG_PERSON confirmed for supervisor {supervisor_id} "
                        f"at {institution} — blacklisted"
                    )

            # Update institution-level score (softer signal)
            if institution:
                store["institution_scores"][institution] = (
                    store["institution_scores"].get(institution, 0.0) + weight * 0.3
                )

            # Update area-level score (very soft signal — many factors at play)
            if area:
                store["area_scores"][area] = (
                    store["area_scores"].get(area, 0.0) + weight * 0.2
                )

            processed += 1

    store["total_outcomes_processed"] = (
        store.get("total_outcomes_processed", 0) + processed
    )
    logger.info(f"Processed {processed} outcome rows")
    return store


def apply_feedback_adjustments(
    candidates: list[dict],
    store: dict
) -> list[dict]:
    """
    Adjust candidate scores based on feedback store before final ranking.
    Called in Stage 6 if feedback store exists.

    Key adjustments:
      1. Hard remove any WRONG_PERSON blacklisted supervisor IDs
      2. Boost/penalise based on supervisor-level outcome history
      3. Soft boost/penalise based on institution patterns
    """
    wrong_person_set = set(store.get("wrong_person_ids", []))
    supervisor_scores = store.get("supervisor_scores", {})
    institution_scores = store.get("institution_scores", {})

    adjusted = []
    blacklisted_count = 0

    for candidate in candidates:
        sup_id = candidate.get("openalex_id", "")
        institution = candidate.get("institution", "")

        # Hard remove blacklisted supervisors
        if sup_id in wrong_person_set:
            logger.info(
                f"Blacklisted (WRONG_PERSON history): {candidate['name']} [{sup_id}]"
            )
            blacklisted_count += 1
            continue

        # Apply cumulative feedback score as an adjustment
        feedback_adjustment = supervisor_scores.get(sup_id, 0.0)
        inst_adjustment = institution_scores.get(institution, 0.0)

        # Store in candidate for use in scoring
        candidate["feedback_score_adjustment"] = feedback_adjustment + inst_adjustment
        adjusted.append(candidate)

    logger.info(
        f"Feedback adjustments applied: "
        f"{blacklisted_count} blacklisted, "
        f"{len(adjusted)} remaining"
    )
    return adjusted


def run_feedback_ingestion(csv_path: str):
    """
    CLI entry point: ingest a CSV and update the feedback store.
    Usage: python feedback_loop.py outcomes.csv
    """
    store = load_feedback_store()
    store = ingest_outcomes_csv(csv_path, store)
    save_feedback_store(store)

    print(f"\n=== Feedback Store Updated ===")
    print(f"Total outcomes processed: {store['total_outcomes_processed']}")
    print(f"Blacklisted supervisor IDs: {len(store['wrong_person_ids'])}")
    print(f"Supervisor score entries: {len(store['supervisor_scores'])}")

    if store["supervisor_scores"]:
        top_positive = sorted(
            store["supervisor_scores"].items(),
            key=lambda x: x[1], reverse=True
        )[:5]
        print(f"\nTop positive supervisors by outcome score:")
        for sid, score in top_positive:
            print(f"  {sid}: {score:+.1f}")


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python feedback_loop.py <outcomes_csv_path>")
        sys.exit(1)
    run_feedback_ingestion(sys.argv[1])