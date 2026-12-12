"""The page: inputs, three step buttons, weight sliders, results.

Run from the repo root:
    uv run streamlit run launch_app/app.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from scoring import CRITERIA, DEFAULT_WEIGHTS, rank

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"  # last live result per step, used as the demo backup
SAMPLES = HERE / "sample_results"  # made-up data for building the page
load_dotenv(HERE.parent / ".env")
HAVE_KEYS = bool(os.getenv("ANTHROPIC_API_KEY") and os.getenv("TAVILY_API_KEY"))

CONCEPTS = ["Bookstore café", "Social hangout", "Quick coffee and breakfast", "Afternoon tea"]

st.set_page_config(page_title="Local business launch planner", layout="wide")


# ------------------------------------------------------------ getting results


def get_result(step: str, inputs: dict, live: bool) -> dict | None:
    """Run the step live, or load the last saved result (falling back to sample data)."""
    if live:
        from planner import run_step  # imported here so the page loads without API keys

        with st.status("Researching with Claude and Tavily…", expanded=True) as status:
            try:
                result = run_step(step, inputs, on_event=status.write)
            except Exception as exc:
                status.update(label="Research failed", state="error")
                st.error(f"{type(exc).__name__}: {exc}")
                return None
            status.update(label="Research complete", state="complete", expanded=False)
        CACHE.mkdir(exist_ok=True)
        (CACHE / f"{step}.json").write_text(json.dumps(result, indent=2))
        return result
    for folder in (CACHE, SAMPLES):
        path = folder / f"{step}.json"
        if path.exists():
            return json.loads(path.read_text())
    st.error(f"No saved result for this step yet. Run it live once to create {step}.json.")
    return None


# ------------------------------------------------------------------ rendering


def link(url: str) -> str:
    return f" ([source]({url}))" if url else " (no source found)"


def show_meta(result: dict) -> None:
    meta = result.get("meta", {})
    if meta.get("sample"):
        st.warning("Sample data for building the page. It is made up, not real research.")
        return
    searches = meta.get("searches", [])
    st.caption(
        f"Researched {meta.get('generated_at', '?')} with {meta.get('model', '?')}"
        f" and {len(searches)} Tavily calls."
    )
    with st.expander("Searches the app ran"):
        for s in searches:
            detail = s["input"].get("query") or ", ".join(s["input"].get("urls", []))
            st.markdown(f"- `{s['tool'].replace('tavily_', '')}` {detail}")


def show_ranking(candidates: list[dict], weights: dict) -> list[dict]:
    ranked = rank(candidates, weights)
    rows = [
        {
            "Rank": i,
            "Neighborhood": c["name"],
            "Total (1-5)": round(c["total"], 2),
            **{name.title(): c["scores"][name]["score"] for name in CRITERIA},
        }
        for i, c in enumerate(ranked, start=1)
    ]
    st.dataframe(rows, hide_index=True)
    for c in ranked:
        with st.expander(f"Why {c['name']} scored {c['total']:.2f}"):
            for name in CRITERIA:
                s = c["scores"][name]
                flag = "" if s.get("evidence", True) else " **No evidence found; scored 3.**"
                st.markdown(f"- **{name.title()} {s['score']}/5:** {s['reason']}{flag}{link(s['source'])}")
    return ranked


def show_cited(title: str, items: list[dict]) -> None:
    if items:
        st.markdown(f"**{title}**")
        for item in items:
            st.markdown(f"- {item['text']}{link(item.get('source', ''))}")


# --------------------------------------------------------------------- inputs

with st.sidebar:
    st.header("Your business")
    business = st.text_input("Business type", "Café and bakery")
    concept = st.selectbox("Concept", CONCEPTS)
    city = st.text_input("City", "Seattle, WA")
    hoods_text = st.text_input(
        "Candidate neighborhoods (comma-separated)", "Capitol Hill, Ballard, Columbia City"
    )
    neighborhoods = [h.strip() for h in hoods_text.split(",") if h.strip()]

    st.header("What matters most")
    weights = {
        name: st.slider(name.title(), 0, 100, DEFAULT_WEIGHTS[name], step=5, help=desc)
        for name, desc in CRITERIA.items()
    }

    st.header("Mode")
    mode = st.radio(
        "Results",
        ["Live research", "Saved results"],
        index=0 if HAVE_KEYS else 1,
        help="Saved results replay the last live run of each step. Use them as the demo backup.",
    )
    live = mode == "Live research"
    if live and not HAVE_KEYS:
        st.error("Add ANTHROPIC_API_KEY and TAVILY_API_KEY to .env to run live.")

base = {"business": business, "concept": concept, "city": city, "neighborhoods": neighborhoods}
state = st.session_state

st.title("Local business launch planner")
st.caption("Find a site, understand your customers, and plan your next location, from live web evidence.")

# --------------------------------------------------------------------- step 1

st.header("1. Find a site")
if st.button("Score my neighborhoods", type="primary", disabled=len(neighborhoods) < 2):
    state["site"] = get_result("site", base, live)
if state.get("site"):
    site = state["site"]
    show_meta(site)
    ranked = show_ranking(site["candidates"], weights)
    if ranked:
        st.success(f"Top pick with your weights: **{ranked[0]['name']}**")
        state["top_pick"] = ranked[0]["name"]
    st.markdown(site["summary"])
    show_cited("Licenses and permits", site["permits"])

# --------------------------------------------------------------------- step 2

st.header("2. Find your customers")
options = neighborhoods or [""]
top = state.get("top_pick")
chosen = st.selectbox(
    "Neighborhood for your first site", options, index=options.index(top) if top in options else 0
)
if st.button("Profile my customers", type="primary", disabled=not chosen):
    state["customer"] = get_result("customer", {**base, "neighborhood": chosen}, live)
if state.get("customer"):
    cust = state["customer"]
    show_meta(cust)
    st.markdown("**Likely customers**")
    for line in cust["customers"]:
        st.markdown(f"- {line}")
    show_cited("What brings people to the area", cust["traffic_drivers"])
    show_cited("What competitors are missing", cust["competitor_gaps"])
    fit = cust["concept_fit"]
    st.markdown(f"**Concept fit {fit['score']}/5:** {fit['reason']}")
    st.markdown(f"**Suggested concept:** {cust['suggested_concept']}")
    st.markdown(cust["summary"])

# --------------------------------------------------------------------- step 3

st.header("3. Expand to more sites")
if st.button("Plan my next location", type="primary", disabled=not chosen):
    cust = state.get("customer") or {}
    profile = "\n".join(filter(None, [cust.get("summary", ""), *cust.get("customers", [])]))
    state["expand"] = get_result("expand", {**base, "neighborhood": chosen, "profile": profile}, live)
if state.get("expand"):
    exp = state["expand"]
    show_meta(exp)
    ranked = show_ranking(exp["candidates"], weights)
    if ranked:
        st.success(f"Best next location with your weights: **{ranked[0]['name']}**")
    st.markdown(exp["summary"])
    if exp["centralize"]:
        st.markdown("**What to share across sites**")
        for line in exp["centralize"]:
            st.markdown(f"- {line}")
    show_cited("Supplier cost news", exp["supplier_notes"])
