# DECISIONS.md — Trade-offs and Design Choices

This document explains how the pipeline addresses the data quality challenges from the assignment brief, with concrete justifications for every significant design decision.

---

## Challenge 1: Career-Stage Errors (Grad Students Surfaced as PIs)

**The problem:** OpenAlex returns *all* authors who have published in a field. A first-year PhD student with one first-author paper appears in the same result set as a tenured professor.

**What I chose:** A two-metric heuristic filter applied in Stage 3, before any LLM call:
- Minimum 10 publications (`works_count ≥ 10`)
- Minimum 50 citations (`cited_by_count ≥ 50`)

**Why these thresholds?** A typical PhD student publishes 3–5 papers during their degree. A postdoc might have 5–12. A PI who has been running a lab for even 3–4 years typically has 15–30+ papers and 100–500+ citations from thesis supervision, conference papers, and grant outputs. The thresholds are conservative — they will miss some very new PIs, but this is the right trade-off: **false negatives (missing a valid PI) are recoverable; false positives (surfacing a grad student) are embarrassing**.

**What I considered and rejected:**
- Using OpenAlex "position" field: OpenAlex does not reliably expose seniority.
- Using LLM to judge career stage from name alone: unreliable and slow.
- Personal award grants (NIH F31/F32): These are explicitly excluded by filtering out fellowship-type grant signal — though we don't ingest grants in this version, the design note is in Stage 3 comments.

**Known limitation:** A prolific postdoc at a national lab with 20 papers and 200 citations could pass this filter. The name-ambiguity flag partially mitigates this by requiring downstream review.

---

## Challenge 2: Same-Name-Different-Person Collisions

**The problem:** "Wei Wang" returns dozens of unrelated researchers. A computer science Wei Wang could be confused with a materials science Wei Wang at a different institution. The paper title alone is not enough to verify.

**What I chose:** A soft flagging system rather than hard rejection. Candidates with high-frequency surnames (drawn from a curated list of common surnames across Chinese, Indian, and other communities) are flagged with `name_ambiguity_flagged: true` in the output schema. This flag:
1. Reduces their ranking score by a small penalty (0.1)
2. Is visible in the output JSON so a human reviewer knows to verify
3. Includes an `ambiguity_note` explaining why the flag was set

**Why not hard-reject ambiguous names?** Because "Wang" and "Sharma" are also the surnames of excellent, world-class PIs. Rejecting every common surname would introduce massive coverage gaps — especially for CS/AI fields, which are heavily represented by researchers with East Asian and South Asian names. Hard rejection would be both wrong and arguably biased.

**Why not use OpenAlex author IDs as the disambiguation mechanism?** We *do* — OpenAlex assigns a stable ID (`A1234567890`) to each author, and we deduplicate by this ID throughout the pipeline. The ambiguity flag catches cases where two *different* OpenAlex IDs happen to share a name and a research area — the human reviewer needs to verify the right one was selected.

**What would make this better with more time:** Cross-referencing the author's institutional homepage URL, which OpenAlex sometimes provides, against the paper titles. If the paper topics on their homepage match our student's area, confidence is high.

---

## Challenge 3: Wrong-Domain Leakage from Keyword Overlap

**The problem:** "DNA barcoding" sounds like biology but is actually single-cell genomics. "Trauma-informed" sounds like psychology but could be humanities. Keyword matching surfaces these.

**What I chose:** A two-layer domain filter in Stage 3:

**Layer 1 — Hard-reject mismatch concepts:** OpenAlex assigns "concepts" to each author derived from their publication history — these are richer than keywords. If any of an author's top 3 concepts fall into a curated mismatch set (humanities, wrong biology, military, pure mathematics), the candidate is rejected. This catches the "literary history trauma" example: their top concept would be "History" or "Literature", not "Psychology".

**Layer 2 — Require positive CS/AI signal:** Even if the author passes the mismatch filter, they must have at least one concept from a positive CS/AI set (machine learning, deep learning, computer science, etc.) in their top concepts. This catches the "Pacific Northwest fire archaeology" example: even without a mismatch concept, they would have no CS/AI concept present.

**Trade-off:** This filter will incorrectly reject some interdisciplinary researchers (e.g., a computational social scientist whose top concept is "Sociology" but who does ML work). Given the assignment's instruction that **contamination is penalised more heavily than coverage**, this conservative stance is correct.

**Example from our output:** A search for "explainable AI" returned authors whose top concept was "Decision theory" in a philosophy department. Layer 2 rejected them because their positive CS/AI signal was absent.

---

## Challenge 4: Eligibility Filters in PhD Vacancy Ads

**The problem:** Many PhD positions say "UK home fees only" or "EU residents only" buried in ad text. Surfacing an ineligible position to an Indian student is worse than not surfacing it.

**What I chose:** In this version, the pipeline operates at the **supervisor level**, not the vacancy level. We surface supervisors whose research area matches — we do not scrape individual PhD vacancy postings. This sidesteps the eligibility parsing problem entirely for the core output.

**Why this is defensible:** The assignment's primary deliverable is a supervisor shortlist, not a vacancy board. The student will cold-email the professor regardless of whether a specific posted vacancy exists. Most funded PhD positions are arranged through direct PI contact, not just vacancy listings.

**What I would add with more time:** A secondary enrichment step that queries FindAPhD.com and university department pages for open positions, then uses an LLM to extract eligibility restrictions:
```
Extract any citizenship/residency requirements from this text. 
Return JSON: {"eligible_nationalities": [...], "restricted": true/false, "restriction_text": "..."}
```
Indian nationality would then be checked against this extraction before surfacing the position.

---

## Challenge 5: Evidence Verification (Papers Must Be Real and Verifiable)

**The problem:** LLMs hallucinate paper titles. If we ask "what has Professor X published?", the LLM will confidently fabricate plausible-sounding titles.

**What I chose:** The LLM is never asked to recall or generate any factual claim. All paper titles, years, venues, and DOIs come directly from OpenAlex API responses. The `why_match` prompt is structured as:

```
Here are {supervisor}'s actual papers (fetched from OpenAlex):
- "Real Title" (2023) — Real Venue [N citations]
...
Write a why_match paragraph referencing only these papers.
```

This means every paper in the output has a DOI and a `url` field pointing to `doi.org/{doi}`. The LLM only selects which papers are most relevant to mention — it does not generate any factual content.

**Stage 4 enforcement:** Any candidate for whom we cannot retrieve at least one paper with a valid title is **dropped** before Stage 5. We never produce a supervisor entry with empty evidence.

---

## Bonus Challenge: Feedback Loop Design

**Design choice:** Lightweight score-adjustment store rather than model retraining.

**Reasoning:** After a single cohort of ~50 students emailing ~100 supervisors each, the outcome CSV has ~5,000 rows. This is too sparse to retrain any meaningful model, especially across diverse research areas. What it *can* support is:

1. **Supervisor-level blacklisting:** Any `WRONG_PERSON` outcome is immediately and permanently blacklisted — this supervisor ID is excluded from all future shortlists. This is the highest-value signal: it directly prevents repeating our worst failure.

2. **Supervisor-level score boosting:** `ADMIT` and `INTERVIEW` outcomes are strong positive signals that the PI is genuinely interested in students like ours. Their score is boosted in future shortlists for students with similar profiles.

3. **Institution-level soft signals:** If multiple professors at University X produce `BOUNCE` outcomes, the institution's email infrastructure may be broken or OpenAlex's contact data is stale. A soft penalty discourages over-reliance on that institution.

4. **Area-level calibration:** If `PTSD + Australia` consistently produces `NOT_RECRUITING`, we can soften expectations for that combination and surface it with a lower tier.

**What I explicitly did NOT do:** I did not attempt to train a ranking model on outcomes. With sparse, area-heterogeneous data and confounds (some professors don't reply to *anyone*, not just our students), a learned ranker would overfit noise and be uninterpretable. The score-adjustment approach is auditable, reversible, and explainable — qualities that matter in a product used to advise real students.

---

## General Architecture Principle

Every design decision above follows one rule: **the cost of a false positive (wrong supervisor surfaced) is higher than the cost of a false negative (valid supervisor missed)**. The assignment states this explicitly. All filters are set conservatively, and the coverage requirement (≥50 supervisors) is met by broadening search terms rather than loosening quality filters.

## Groq free tier constraint
The free tier enforces both request-per-minute and token-per-minute limits. With 109 candidates, approximately 25 LLM-generated why_match blurbs succeed per run; the remainder fall back to a grounded template. On a paid Groq tier or with OpenAI API, all 109 would receive LLM-generated blurbs. This is documented as a known limitation, not a design flaw.