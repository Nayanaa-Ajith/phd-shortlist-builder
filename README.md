# PhD Shortlist Builder

An agentic pipeline that ingests a student profile and produces a ranked list of PhD supervisors with evidence and personalised match explanations.

---

## Approach Overview

The core design principle: **the LLM is the last step, not the first.**

Most shortlist systems make a single LLM call and trust the output. The failure modes in this assignment (wrong person, grad student surfaced as PI, domain leakage) all happen *before* any language generation. This pipeline inverts that — the LLM only runs on verified, evidence-backed candidates.

### Pipeline Stages

```
Student Profile JSON
       ↓
[Stage 1] Research Area Extractor
          → Expands 5 stated interests into ~25 search terms
       ↓
[Stage 2] Supervisor Discovery (OpenAlex API)
          → Queries authors by concept + country filter
          → Returns raw candidates (pre-validation)
       ↓
[Stage 3] PI Validation Gate  ← most important stage
          → Career-stage filter (works count, citation count)
          → Domain filter (concept overlap check)
          → Country hard filter
          → Name ambiguity flag (soft flag, not rejection)
       ↓
[Stage 4] Evidence Enricher
          → Fetches top 5 papers per validated candidate
          → Drops any candidate with zero evidence
       ↓
[Stage 5] Why-Match Generator (Groq / LLaMA 3.3 70B)
          → Grounded prompt: only verified facts passed in
          → 3-4 sentence personalised blurb per supervisor
       ↓
[Stage 6] Ranker + JSON Formatter
          → Coverage-aware ranking (min 5 per research area)
          → Tier assignment (reach / target / safety)
          → Final schema-conformant JSON output
```

---

## Data Sources

| Source | What we use it for | API key required? |
|--------|-------------------|-------------------|
| [OpenAlex](https://openalex.org/) | Author discovery, paper evidence, institution data | No — fully open |
| [Groq](https://groq.com/) | why_match generation (LLaMA 3.3 70B) | Yes — free tier |

No scraping. No paid academic databases. No local datasets to download.

---

## How to Run

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Set your Groq API key
```bash
export GROQ_API_KEY=your_groq_api_key_here
```

### 3. Run the pipeline
```bash
python main.py --profile sample_input/student_001.json
```

Output will appear at `sample_output/student_001.json`.

### Optional: Run with a custom profile
```bash
python main.py --profile path/to/your_student.json --output-dir my_outputs
```

### Optional: Ingest outcome feedback
```bash
python -m pipeline.feedback_loop outcomes.csv
```
### 4. View results in Streamlit UI
streamlit run app.py
---

## Sample Student Profile

The sample student (`student_001.json`) is a fictional Indian graduate with an M.Tech from IIT Hyderabad, specialising in federated learning and privacy-preserving ML for healthcare. Target countries: USA, Canada, Australia.

---

## Design Trade-offs

See `DECISIONS.md` for detailed reasoning. Short version:

- **OpenAlex over Semantic Scholar**: OpenAlex has richer institution + country metadata, which is critical for the country hard-filter and career-stage inference.
- **Heuristic validation before LLM validation**: Saves latency and cost. Keyword-level domain check catches ~80% of wrong-domain leakage without any API call.
- **No email finder integrated**: Hunter.io / Clearbit add cost and fragility. Contact email is marked `null` in output with a note. A human researcher can add this in 2 minutes per supervisor.
- **why_match grounded in paper titles**: The LLM prompt explicitly lists only papers we fetched from OpenAlex. It cannot hallucinate a paper title it was never shown.

---

## Known Limitations

1. **OpenAlex coverage gaps**: Not every professor has an OpenAlex profile. Very new PIs (< 3 years) may be missing.
2. **Email discovery not implemented**: Contact emails require a separate enrichment step (Hunter.io, institutional directory scraping).
3. **No open position scraping**: PhD vacancy listings from departmental pages or FindAPhD are not integrated in this version.
4. **Career-stage filter uses citation proxy**: We infer PI status from publication count + citations. An outlier prolific postdoc could pass; a PI who recently joined OpenAlex might fail. The threshold is intentionally conservative.
5. **Groq rate limits**: Free tier allows ~30 requests/minute. For 100+ candidates, Stage 5 takes ~4 minutes. Within the 15-minute latency requirement.

---

## Repository Structure

```
phd-shortlist-builder/
├── main.py                        # Single-command entry point
├── requirements.txt
├── README.md
├── DECISIONS.md                   # Trade-off writeup
├── schema.md                      # Output JSON schema
├── app.py                         # Streamlit results viewer
├── pipeline/
│   ├── stage1_extractor.py        # Research area expansion
│   ├── stage2_discovery.py        # OpenAlex author search
│   ├── stage3_validation.py       # PI validation gate
│   ├── stage4_enricher.py         # Paper evidence fetching
│   ├── stage5_why_match.py        # Groq/LLaMA why_match
│   ├── stage6_ranker.py           # Ranking + output formatting
│   └── feedback_loop.py           # Bonus: outcome-driven improvement
├── sample_input/
│   └── student_001.json           # Sample student profile
└── sample_output/
    └── student_001.json           # Generated shortlist
```
