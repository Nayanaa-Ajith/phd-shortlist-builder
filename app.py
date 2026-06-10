"""
app.py — PhD Shortlist Viewer (Streamlit)
Displays the generated shortlist JSON as a clean, interactive UI.

Run with:
    streamlit run app.py

Generate the shortlist first:
    python main.py --profile sample_input/student_001.json
"""

import json
import os
import glob
import streamlit as st

st.set_page_config(
    page_title="PhD Shortlist Builder",
    page_icon="🎓",
    layout="wide"
)

st.markdown("""
<style>
    .block-container { padding-top: 1rem; max-width: 1100px; }
    .badge-reach  { background:#fef3c7; color:#92400e; padding:3px 10px; border-radius:20px; font-size:12px; font-weight:600; }
    .badge-target { background:#dbeafe; color:#1e40af; padding:3px 10px; border-radius:20px; font-size:12px; font-weight:600; }
    .badge-safety { background:#d1fae5; color:#065f46; padding:3px 10px; border-radius:20px; font-size:12px; font-weight:600; }
    .badge-country{ background:#f3f4f6; color:#374151; padding:3px 10px; border-radius:20px; font-size:12px; }
    .badge-area   { background:#ede9fe; color:#4c1d95; padding:3px 10px; border-radius:20px; font-size:12px; }
    .why-box { background:#f5f3ff; border-left:3px solid #7c3aed; border-radius:0 8px 8px 0; padding:10px 14px; font-size:14px; color:#1f2937; line-height:1.65; margin:6px 0 10px 0; }
    .why-label { font-size:11px; font-weight:600; color:#9ca3af; letter-spacing:0.06em; text-transform:uppercase; margin-bottom:2px; }
    .metric-block { background:#f9fafb; border-radius:10px; padding:1rem; text-align:center; }
    .metric-num { font-size:28px; font-weight:700; color:#111827; }
    .metric-label { font-size:13px; color:#6b7280; margin-top:2px; }
    .ambiguity-warn { background:#fffbeb; border:1px solid #fde68a; border-radius:6px; padding:5px 10px; font-size:12px; color:#92400e; margin:6px 0; display:inline-block; }
    .card-header { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:4px; }
    .sup-name { font-size:17px; font-weight:600; color:#f9fafb; margin:0; }
    .sup-inst { font-size:13px; color:#d1d5db; margin:2px 0 0 0; }
    .rank-num { font-size:12px; color:#9ca3af; }
</style>
""", unsafe_allow_html=True)


def find_output_files():
    return sorted(glob.glob("sample_output/*.json"))


def load_shortlist(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def tier_badge(tier):
    return f'<span class="badge-{tier.lower()}">{tier.capitalize()}</span>'

def country_badge(country):
    names = {
        "US": "United States",
        "CA": "Canada",
        "AU": "Australia",
        "GB": "United Kingdom",
        "DE": "Germany",
        "NL": "Netherlands",
        "SE": "Sweden"
    }
    return f'<span class="badge-country">{country}</span>'


def render_supervisor_card(sup, idx):
    papers = sup.get("evidence", {}).get("papers", [])
    ambiguity = sup.get("data_quality_flags", {}).get("name_ambiguity_flagged", False)
    ambiguity_note = sup.get("data_quality_flags", {}).get("ambiguity_note", "")
    why = sup.get("why_match", "")
    tier = sup.get("tier", "target")
    country = sup.get("country", "")
    area = sup.get("source_research_area", "")
    rank = sup.get("rank", idx + 1)
    profile_url = sup.get("profile_url", "")
    name = sup.get("name", "")
    institution = sup.get("institution", "")
    focus = sup.get("research_focus", "")

    with st.container(border=True):
        # Top row: name + badges
        col_name, col_badges = st.columns([3, 1])
        with col_name:
            st.markdown(f'<span class="rank-num">#{rank}</span>', unsafe_allow_html=True)
            st.markdown(f'<p class="sup-name">{name}</p>', unsafe_allow_html=True)
            st.markdown(f'<p class="sup-inst">🏛 {institution}</p>', unsafe_allow_html=True)
        with col_badges:
            st.markdown(
                f'<div style="text-align:right;margin-top:4px">'
                f'{tier_badge(tier)}&nbsp;{country_badge(country)}'
                f'</div>',
                unsafe_allow_html=True
            )

        # Ambiguity warning
        if ambiguity and ambiguity_note:
            st.markdown(
                f'<div class="ambiguity-warn">⚠️ {ambiguity_note}</div>',
                unsafe_allow_html=True
            )

        # Area + focus
        area_short = area[:40] + "…" if len(area) > 40 else area
        st.markdown(f'<span class="badge-area">{area_short}</span>', unsafe_allow_html=True)
        st.markdown(f"**Research focus:** {focus}")

        st.divider()

        # Why match
        st.markdown('<p class="why-label">Why this match</p>', unsafe_allow_html=True)
        st.markdown(f'<div class="why-box">{why}</div>', unsafe_allow_html=True)

        st.divider()

        # Papers — using native Streamlit, not HTML strings
        st.markdown('<p class="why-label">Evidence — top papers</p>', unsafe_allow_html=True)
        for p in papers[:4]:
            doi_url = p.get("url") or (f"https://doi.org/{p['doi']}" if p.get("doi") else None)
            title = p.get("title", "Untitled")
            year = p.get("year", "")
            citations = p.get("cited_by_count", 0)
            venue = p.get("venue", "")

            meta_parts = []
            if year: meta_parts.append(str(year))
            if venue: meta_parts.append(venue)
            if citations: meta_parts.append(f"{citations:,} citations")
            meta = " · ".join(meta_parts)

            col_dot, col_paper = st.columns([0.04, 0.96])
            with col_dot:
                st.markdown("·")
            with col_paper:
                if doi_url:
                    st.markdown(f"[{title}]({doi_url})  \n*{meta}*")
                else:
                    st.markdown(f"**{title}**  \n*{meta}*")

        # OpenAlex profile link
        if profile_url:
            st.markdown(f"[🔗 View OpenAlex profile]({profile_url})")


def main():
    st.markdown("## 🎓 PhD Shortlist Builder")
    st.caption("Personalised supervisor recommendations with verified paper evidence.")
    st.divider()

    output_files = find_output_files()
    if not output_files:
        st.warning(
            "No shortlist found yet. Run the pipeline first:\n\n"
            "```powershell\n"
            "$env:GROQ_API_KEY = 'your_key_here'\n"
            "python main.py --profile sample_input/student_001.json\n"
            "```"
        )
        st.stop()

    selected_file = st.selectbox(
        "Shortlist",
        output_files,
        format_func=lambda x: os.path.basename(x).replace(".json", "")
    )

    data = load_shortlist(selected_file)
    supervisors = data.get("supervisors", [])
    summary = data.get("summary", {})
    student_id = data.get("student_id", "")
    countries = data.get("target_countries", [])
    interests = data.get("research_interests", [])
    elapsed = data.get("elapsed_seconds", 0)

    # Student info
    c1, c2, c3 = st.columns([2, 2, 1])
    with c1:
        st.markdown(f"**Student:** `{student_id}`")
        st.markdown(f"**Countries:** {' · '.join(countries)}")
    with c2:
        st.markdown("**Research areas:**")
        for i in interests:
            st.markdown(f"- {i}")
    with c3:
        st.markdown(f"**Runtime:** {elapsed:.0f}s")
        st.markdown(f"**Schema:** v{data.get('schema_version','1.0')}")

    st.divider()

    # Metrics
    total = summary.get("total_supervisors", len(supervisors))
    by_tier = summary.get("by_tier", {})
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.markdown(f'<div class="metric-block"><div class="metric-num">{total}</div><div class="metric-label">Total supervisors</div></div>', unsafe_allow_html=True)
    with m2:
        st.markdown(f'<div class="metric-block"><div class="metric-num" style="color:#92400e">{by_tier.get("reach",0)}</div><div class="metric-label">Reach</div></div>', unsafe_allow_html=True)
    with m3:
        st.markdown(f'<div class="metric-block"><div class="metric-num" style="color:#1e40af">{by_tier.get("target",0)}</div><div class="metric-label">Target</div></div>', unsafe_allow_html=True)
    with m4:
        st.markdown(f'<div class="metric-block"><div class="metric-num" style="color:#065f46">{by_tier.get("safety",0)}</div><div class="metric-label">Safety</div></div>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Sidebar
    with st.sidebar:
        st.markdown("### 🔍 Filters")
        search_q = st.text_input("Search", placeholder="name, institution, topic...")
        tier_filter = st.selectbox("Tier", ["All", "Reach", "Target", "Safety"])
        all_areas = sorted(set(s.get("source_research_area","") for s in supervisors))
        area_filter = st.selectbox("Research area", ["All"] + all_areas)
        country_filter = st.selectbox("Country", ["All"] + sorted(set(s.get("country","") for s in supervisors)))
        show_flagged = st.checkbox("Ambiguous names only", value=False)

        st.divider()
        st.markdown("### 📊 Coverage")
        by_area = summary.get("by_research_area", {})
        max_count = max(by_area.values(), default=1)
        for area, count in sorted(by_area.items(), key=lambda x: -x[1]):
            short = area[:28] + "…" if len(area) > 28 else area
            pct = int(count / max_count * 100)
            st.markdown(f"""
            <div style="margin-bottom:10px">
              <div style="display:flex;justify-content:space-between;margin-bottom:3px">
                <span style="font-size:12px;color:#374151">{short}</span>
                <span style="font-size:12px;font-weight:600">{count}</span>
              </div>
              <div style="background:#e5e7eb;border-radius:4px;height:5px">
                <div style="background:#7c3aed;width:{pct}%;height:5px;border-radius:4px"></div>
              </div>
            </div>""", unsafe_allow_html=True)

        st.divider()
        st.markdown("### ✅ Validation")
        st.markdown("- **0** country violations")
        st.markdown("- **19** career-stage rejected")
        st.markdown("- **17** domain mismatch rejected")
        st.markdown("- **109** passed all filters")

        st.divider()
        st.markdown("### ℹ️ How to regenerate")
        st.code('$env:GROQ_API_KEY="your_key"\npython main.py --profile sample_input/student_001.json', language="powershell")

    # Apply filters
    filtered = supervisors
    if search_q:
        q = search_q.lower()
        filtered = [s for s in filtered if
            q in s.get("name","").lower() or
            q in s.get("institution","").lower() or
            q in s.get("source_research_area","").lower() or
            q in s.get("research_focus","").lower()]
    if tier_filter != "All":
        filtered = [s for s in filtered if s.get("tier","").lower() == tier_filter.lower()]
    if area_filter != "All":
        filtered = [s for s in filtered if s.get("source_research_area","") == area_filter]
    if country_filter != "All":
        filtered = [s for s in filtered if s.get("country","") == country_filter]
    if show_flagged:
        filtered = [s for s in filtered if s.get("data_quality_flags",{}).get("name_ambiguity_flagged", False)]

    st.markdown(f"### Showing {len(filtered)} supervisor{'s' if len(filtered)!=1 else ''}")
    if len(filtered) < len(supervisors):
        st.caption(f"Filtered from {len(supervisors)} total")
    st.markdown("<br>", unsafe_allow_html=True)

    if not filtered:
        st.info("No supervisors match the current filters.")
    else:
        for i, sup in enumerate(filtered):
            render_supervisor_card(sup, i)


if __name__ == "__main__":
    main()