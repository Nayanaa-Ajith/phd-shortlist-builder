# Output Schema — PhD Shortlist

Version: `1.0`

---

## Top-Level Structure

```json
{
  "schema_version": "1.0",
  "generated_at": "2025-09-01T10:22:00Z",
  "elapsed_seconds": 487.3,
  "student_id": "student_001",
  "target_countries": ["US", "CA", "AU"],
  "research_interests": ["Federated Learning", "..."],
  "summary": { ... },
  "supervisors": [ ... ]
}
```

| Field | Type | Description |
|-------|------|-------------|
| `schema_version` | string | Schema version for forward compatibility |
| `generated_at` | ISO 8601 string | UTC timestamp of generation |
| `elapsed_seconds` | float | Wall-clock time for entire pipeline run |
| `student_id` | string | Matches input profile student_id |
| `target_countries` | string[] | ISO 3166-1 alpha-2 country codes |
| `research_interests` | string[] | Student's stated interests (from input) |
| `summary` | object | Aggregate statistics (see below) |
| `supervisors` | object[] | Ordered list of supervisor recommendations |

---

## Summary Object

```json
{
  "total_supervisors": 87,
  "by_tier": { "reach": 12, "target": 48, "safety": 27 },
  "by_research_area": {
    "Federated Learning and Privacy-Preserving ML": 18,
    "Machine Learning for Healthcare": 22,
    "...": "..."
  },
  "coverage_note": "87 supervisors across 5 research areas"
}
```

---

## Supervisor Object

```json
{
  "rank": 1,
  "supervisor_id": "https://openalex.org/A2123456789",
  "name": "Jane Smith",
  "institution": "University of Toronto",
  "country": "CA",
  "contact_email": null,
  "profile_url": "https://openalex.org/A2123456789",
  "research_focus": "Federated Learning, Differential Privacy, Healthcare AI",
  "top_concepts": ["Machine Learning", "Privacy", "Health Informatics"],
  "evidence": {
    "papers": [ ... ]
  },
  "why_match": "The student's M.Tech thesis on federated learning with differential privacy...",
  "tier": "target",
  "source_research_area": "Federated Learning and Privacy-Preserving Machine Learning",
  "data_quality_flags": {
    "name_ambiguity_flagged": false,
    "ambiguity_note": null
  },
  "ranking_score": 0.7234
}
```

| Field | Type | Description |
|-------|------|-------------|
| `rank` | integer | Global rank (1 = best match) |
| `supervisor_id` | string | OpenAlex author ID (stable, unique) |
| `name` | string | Full display name |
| `institution` | string | Current institutional affiliation |
| `country` | string | ISO 3166-1 alpha-2 code — guaranteed to be in `target_countries` |
| `contact_email` | string \| null | Direct email if available; null if not found |
| `profile_url` | string | Verifiable OpenAlex profile URL |
| `research_focus` | string | Derived from top paper concepts |
| `top_concepts` | string[] | OpenAlex-assigned research concepts |
| `evidence.papers` | object[] | Array of verified papers (see below) |
| `why_match` | string | 3–4 sentence personalised match explanation |
| `tier` | enum | `"reach"` / `"target"` / `"safety"` |
| `source_research_area` | string | Which student interest area this match comes from |
| `data_quality_flags.name_ambiguity_flagged` | boolean | True if surname is common — manual verification advised |
| `data_quality_flags.ambiguity_note` | string \| null | Explains why the flag was set |
| `ranking_score` | float | Internal composite score (citation + evidence + feedback) |

---

## Paper Evidence Object

```json
{
  "title": "Differentially Private Federated Learning for Medical Imaging",
  "year": 2023,
  "venue": "Nature Machine Intelligence",
  "doi": "10.1038/s42256-023-00001-1",
  "url": "https://doi.org/10.1038/s42256-023-00001-1",
  "cited_by_count": 142
}
```

| Field | Type | Description |
|-------|------|-------------|
| `title` | string | Paper title (from OpenAlex) |
| `year` | integer | Publication year |
| `venue` | string \| null | Journal or conference name |
| `doi` | string \| null | Digital Object Identifier |
| `url` | string \| null | `https://doi.org/{doi}` — verifiable link |
| `cited_by_count` | integer | Citation count (from OpenAlex) |

---

## Tier Definitions

| Tier | Criteria | Interpretation |
|------|----------|----------------|
| `reach` | > 10,000 citations OR > 200 publications | Highly prominent PI; competitive to get a reply |
| `target` | 2,000–10,000 citations OR 50–200 publications | Established PI, realistic for a strong applicant |
| `safety` | < 2,000 citations AND < 50 publications | Emerging PI or smaller lab; higher reply probability |

---

## Notes

- `contact_email` is null in all current outputs. Email discovery requires a separate enrichment step (e.g., Hunter.io API or institutional directory lookup). The supervisor's institutional page URL can typically be constructed from `institution` + `name` for manual lookup.
- All `url` fields in evidence papers are verified DOI links. Papers without DOIs are included but have `url: null`.
- `supervisor_id` is a stable OpenAlex identifier that can be used to re-fetch updated information at any time.
