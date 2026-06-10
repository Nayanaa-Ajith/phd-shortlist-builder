"""
Stage 1: Research Area Extractor
Converts student's stated research interests into structured search terms
for OpenAlex queries. Also expands each interest into related keywords.
"""

import json

# Manually curated expansion map for common DS/AI research areas
# This avoids an LLM call for a deterministic, fast step
AREA_EXPANSION = {
    "federated learning": [
        "federated learning",
        "federated machine learning",
        "distributed learning privacy",
        "split learning",
        "federated optimization"
    ],
    "privacy-preserving machine learning": [
        "differential privacy machine learning",
        "privacy preserving deep learning",
        "secure multi-party computation ML",
        "homomorphic encryption machine learning",
        "private federated learning"
    ],
    "trustworthy ai": [
        "trustworthy machine learning",
        "robust machine learning",
        "AI fairness accountability",
        "reliable deep learning",
        "safe AI systems"
    ],
    "explainable ai": [
        "explainable artificial intelligence",
        "interpretable machine learning",
        "model interpretability",
        "SHAP LIME explainability",
        "neural network explanation"
    ],
    "machine learning for healthcare": [
        "machine learning healthcare",
        "clinical machine learning",
        "medical AI",
        "health informatics deep learning",
        "electronic health records machine learning"
    ],
    "large language models": [
        "large language models",
        "clinical NLP transformers",
        "biomedical language models",
        "GPT healthcare",
        "LLM clinical text"
    ],
    "clinical nlp": [
        "clinical natural language processing",
        "biomedical NLP",
        "medical text mining",
        "clinical information extraction",
        "electronic health record NLP"
    ],
    "responsible ai": [
        "responsible AI",
        "AI governance",
        "algorithmic fairness",
        "bias mitigation machine learning",
        "ethical AI systems"
    ]
}

COUNTRY_CODES = {
    "US": "us",
    "CA": "ca",
    "AU": "au",
    "GB": "gb",
    "DE": "de",
    "NL": "nl",
    "SE": "se"
}


def normalize_interest(interest: str) -> str:
    """Lowercase and strip a research interest string."""
    return interest.lower().strip()


def expand_interests(research_interests: list[str]) -> dict:
    """
    For each stated research interest, find matching expanded search terms.
    Returns a dict mapping each original interest to its search terms.
    """
    expanded = {}
    for interest in research_interests:
        norm = normalize_interest(interest)
        matched_terms = []

        # Check each key in expansion map
        for key, terms in AREA_EXPANSION.items():
            if key in norm or any(word in norm for word in key.split()):
                matched_terms.extend(terms)

        # Deduplicate
        matched_terms = list(dict.fromkeys(matched_terms))

        # Fallback: use the raw interest if nothing matched
        if not matched_terms:
            matched_terms = [norm]

        expanded[interest] = matched_terms[:5]  # cap at 5 per area

    return expanded


def get_openalex_country_filters(target_countries: list[str]) -> list[str]:
    """Convert target country list to OpenAlex filter codes."""
    return [
        COUNTRY_CODES[c]
        for c in target_countries
        if c in COUNTRY_CODES
    ]


def extract_search_plan(student_profile: dict) -> dict:
    """
    Main function for Stage 1.
    Returns a search plan: expanded terms per area + country filters.
    """
    interests = student_profile.get("research_interests", [])
    countries = student_profile.get("target_countries", [])

    expanded = expand_interests(interests)
    country_filters = get_openalex_country_filters(countries)

    search_plan = {
        "student_id": student_profile["student_id"],
        "original_interests": interests,
        "expanded_terms": expanded,
        "country_filters": country_filters,
        "target_countries_raw": countries
    }

    return search_plan


if __name__ == "__main__":
    with open("../sample_input/student_001.json") as f:
        profile = json.load(f)
    plan = extract_search_plan(profile)
    print(json.dumps(plan, indent=2))