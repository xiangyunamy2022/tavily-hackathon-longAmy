"""The page: a four-stage guide with a Next step button.

    1 Find customers -> 2 Find a site -> 3 Launch checklist -> 4 Expand

Run from the repo root:
    uv run streamlit run launch_app/app.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from planner import USE_CASES, run_step
from scoring import CRITERIA, DEFAULT_WEIGHTS, rank

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"  # last live result per step, used as the demo backup
SAMPLES = HERE / "sample_results"  # made-up data for building the page
load_dotenv(HERE.parent / ".env")
HAVE_KEYS = bool(os.getenv("ANTHROPIC_API_KEY") and os.getenv("TAVILY_API_KEY"))

STAGES = ["Find customers", "Find a site", "Launch checklist", "Expand"]

st.set_page_config(page_title="Third Place: local business launch planner", layout="wide")
state = st.session_state
state.setdefault("stage", 0)


# ------------------------------------------------------------ getting results


def get_result(step: str, inputs: dict, live: bool) -> dict | None:
    """Run the step live, or load the last saved result (falling back to sample data)."""
    if live:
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


def link(url: str, missing: str = "no source found") -> str:
    return f" ([source]({url}))" if url else f" ({missing})"


def show_meta(result: dict) -> None:
    meta = result.get("meta", {})
    if meta.get("sample"):
        st.warning("Sample data for building the page. It is made up, not real research.")
        return
    used = meta.get("inputs", {})
    searches = meta.get("searches", [])
    st.caption(
        f"Researched {meta.get('generated_at', '?')} for: {used.get('concept', '?')}, "
        f"{used.get('city', '?')} ({', '.join(used.get('neighborhoods', []))}). "
        f"{len(searches)} Tavily calls, model {meta.get('model', '?')}."
    )
    with st.expander("Searches the app ran"):
        for s in searches:
            detail = s["input"].get("query") or ", ".join(s["input"].get("urls", []))
            st.markdown(f"- `{s['tool'].replace('tavily_', '')}` {detail}")


def show_map(ranked: list[dict], first_site: dict | None = None) -> None:
    """Pins: red = top pick, blue = other candidates, green = the first site."""
    pins = [
        {"lat": c["lat"], "lon": c["lon"], "color": "#d62728" if i == 0 else "#1f77b4"}
        for i, c in enumerate(ranked)
        if c.get("lat") is not None and c.get("lon") is not None
    ]
    if first_site and first_site.get("lat") is not None:
        pins.append({"lat": first_site["lat"], "lon": first_site["lon"], "color": "#2ca02c"})
    if pins:
        st.map(pd.DataFrame(pins), latitude="lat", longitude="lon", color="color", size=350)
        legend = "Red: top pick. Blue: other candidates."
        if first_site:
            legend += " Green: your first site."
        st.caption(legend + " Pin positions are approximate.")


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
    concept = st.selectbox("What is it for? (use case)", list(USE_CASES))
    st.caption(USE_CASES[concept])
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

st.title("Third Place")
st.caption(
    "Open a neighborhood café that brings people together in person. "
    "Each step is researched on the live web by Claude and Tavily, with sources."
)

# -------------------------------------------------------------- progress line

for i, (col, name) in enumerate(zip(st.columns(len(STAGES)), STAGES)):
    done = "✓ " if i < state["stage"] else ""
    if i == state["stage"]:
        col.markdown(f"#### :red[● {i + 1}. {name}]")
    else:
        col.markdown(f"#### :gray[{done}{i + 1}. {name}]")
st.divider()

stage = state["stage"]

# ---------------------------------------------------------- 1 find customers

if stage == 0:
    st.header("1. Find your customers")
    st.write("Who will come, what brings them out, and what existing places fail to offer them.")
    if st.button("Profile my customers", type="primary", disabled=not neighborhoods):
        state["customer"] = get_result("customer", base, live)
    if state.get("customer"):
        cust = state["customer"]
        show_meta(cust)
        st.markdown("**Likely customers**")
        for line in cust["customers"]:
            st.markdown(f"- {line}")
        show_cited("What brings people to the area", cust["traffic_drivers"])
        show_cited("What existing places are missing", cust["competitor_gaps"])
        fit = cust["concept_fit"]
        st.markdown(f"**Use case fit {fit['score']}/5:** {fit['reason']}")
        st.markdown(f"**Suggested use case:** {cust['suggested_concept']}")
        st.info(cust["summary"])

# --------------------------------------------------------------- 2 find a site

elif stage == 1:
    st.header("2. Find a site")
    st.write("Each neighborhood is scored on demand, competition, cost and feasibility.")
    if st.button("Score my neighborhoods", type="primary", disabled=len(neighborhoods) < 2):
        cust = state.get("customer") or {}
        profile = "\n".join(filter(None, [cust.get("summary", ""), *cust.get("customers", [])]))
        state["site"] = get_result("site", {**base, "profile": profile}, live)
    if state.get("site"):
        site = state["site"]
        show_meta(site)
        ranked = rank(site["candidates"], weights)
        show_map(ranked)
        ranked = show_ranking(site["candidates"], weights)
        st.info(site["summary"])
        if ranked:
            names = [c["name"] for c in ranked]
            st.success(f"Top pick with your weights: **{names[0]}**")
            state["chosen"] = st.selectbox("Open your first site in", names)

# ----------------------------------------------------------- 3 launch checklist

elif stage == 2:
    chosen = state.get("chosen") or (neighborhoods[0] if neighborhoods else "")
    st.header(f"3. Launch checklist for {chosen}")
    st.write("From permits to opening day: what to do, in order.")
    if st.button("Build my launch checklist", type="primary", disabled=not chosen):
        state["checklist"] = get_result("checklist", {**base, "neighborhood": chosen}, live)
    if state.get("checklist"):
        plan = state["checklist"]
        show_meta(plan)
        st.info(plan["summary"])
        for s_i, section in enumerate(plan["sections"]):
            st.subheader(section["stage"])
            for i_i, item in enumerate(section["items"]):
                label = item["text"] + link(item.get("source", ""), "general guidance")
                st.checkbox(label, key=f"check-{s_i}-{i_i}")

# ------------------------------------------------------------------- 4 expand

else:
    chosen = state.get("chosen") or (neighborhoods[0] if neighborhoods else "")
    st.header("4. Expand to more sites")
    st.write(f"Where to open next after {chosen}, and what to share across sites.")
    if st.button("Plan my next locations", type="primary", disabled=not chosen):
        cust = state.get("customer") or {}
        profile = "\n".join(filter(None, [cust.get("summary", ""), *cust.get("customers", [])]))
        state["expand"] = get_result(
            "expand", {**base, "neighborhood": chosen, "profile": profile}, live
        )
    if state.get("expand"):
        exp = state["expand"]
        show_meta(exp)
        ranked = rank(exp["candidates"], weights)

        st.markdown("**Your sites**")
        track = [(chosen, "Site 1 · first site")] + [
            (c["name"], f"Site {i} · {'next to open' if i == 2 else 'later'}")
            for i, c in enumerate(ranked[:2], start=2)
        ]
        for col, (name, status) in zip(st.columns(len(track)), track):
            col.metric(status, name)

        first = next(
            (c for c in (state.get("site") or {}).get("candidates", []) if c["name"] == chosen),
            None,
        )
        show_map(ranked, first_site=first)
        show_ranking(exp["candidates"], weights)
        st.info(exp["summary"])
        if exp["centralize"]:
            st.markdown("**What to share across sites**")
            for line in exp["centralize"]:
                st.markdown(f"- {line}")
        show_cited("Supplier cost news", exp["supplier_notes"])

# ----------------------------------------------------------------- navigation

st.divider()
back, _, forward = st.columns([1, 4, 1])
if stage > 0 and back.button("← Back"):
    state["stage"] -= 1
    st.rerun()
if stage < len(STAGES) - 1 and forward.button("Next step →", type="primary"):
    state["stage"] += 1
    st.rerun()
