"""The page: a four-stage guide with a Next step button.

    1 Find customers -> 2 Find a site -> 3 Launch checklist -> 4 Expand

Run from the repo root:
    uv run streamlit run launch_app/app.py
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pydeck as pdk
import streamlit as st
from dotenv import load_dotenv

from companion import render_companion
from planner import USE_CASES, run_step
from scoring import CRITERIA, DEFAULT_WEIGHTS, budget_totals, payback, rank

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"  # last live result per step, used as the demo backup
SAMPLES = HERE / "sample_results"  # made-up data for building the page
load_dotenv(HERE.parent / ".env")

STAGES = ["Find customers", "Find a site", "Launch checklist", "Expand"]

st.set_page_config(page_title="Third Place: local business launch planner", layout="wide")

# On a hosted deployment the keys come from the host's secrets instead of .env.
for _key in ("ANTHROPIC_API_KEY", "TAVILY_API_KEY", "LIVE_PASSCODE"):
    try:
        if not os.getenv(_key) and _key in st.secrets:
            os.environ[_key] = str(st.secrets[_key])
    except Exception:  # no secrets file: running locally with .env
        pass
HAVE_KEYS = bool(os.getenv("ANTHROPIC_API_KEY") and os.getenv("TAVILY_API_KEY"))
# If LIVE_PASSCODE is set, live research (which spends API credits) needs the passcode.
PASSCODE = os.getenv("LIVE_PASSCODE", "")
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


def metro_line(stops: list[str], current: int, all_done: bool = False) -> None:
    """Draw a metro line: one round stop per stage, the current one highlighted."""
    red, grey = "#E4572E", "#C8C8C8"
    parts = []
    for i, name in enumerate(stops):
        reached = all_done or i <= current
        if i:
            parts.append(
                f'<div style="flex:1;height:6px;margin-top:15px;'
                f'background:{red if reached else grey}"></div>'
            )
        fill = red if (i == current and not all_done) else ("#fff" if not reached else red)
        ring = red if reached else grey
        weight = "700" if i == current and not all_done else "400"
        parts.append(
            f'<div style="width:150px;text-align:center;opacity:{1 if reached else 0.55}">'
            f'<div style="width:36px;height:36px;border-radius:50%;margin:0 auto;'
            f'border:6px solid {ring};background:{fill};box-sizing:border-box"></div>'
            f'<div style="margin-top:6px;font-weight:{weight}">{name}</div></div>'
        )
    st.markdown(
        f'<div style="display:flex;align-items:flex-start;margin:6px 0 14px">{"".join(parts)}</div>',
        unsafe_allow_html=True,
    )


def show_map(ranked: list[dict], first_site: dict | None = None) -> None:
    """Labelled pins: red = top pick, blue = other candidates, green = the first site."""
    pins = [
        {
            "name": c["name"],
            "label": f"{i}. {c['name']}  {c['total']:.1f}/5",
            "lat": c["lat"],
            "lon": c["lon"],
            "color": [214, 39, 40] if i == 1 else [31, 119, 180],
        }
        for i, c in enumerate(ranked, start=1)
        if c.get("lat") is not None and c.get("lon") is not None
    ]
    if first_site and first_site.get("lat") is not None:
        pins.append(
            {
                "name": first_site["name"],
                "label": f"{first_site['name']} (first site)",
                "lat": first_site["lat"],
                "lon": first_site["lon"],
                "color": [44, 160, 44],
            }
        )
    if not pins:
        st.caption("No map: this result has no pin positions.")
        return
    view = pdk.ViewState(
        latitude=sum(p["lat"] for p in pins) / len(pins),
        longitude=sum(p["lon"] for p in pins) / len(pins),
        zoom=10.5,
    )
    layers = [
        pdk.Layer("ScatterplotLayer", pins, get_position="[lon, lat]", get_fill_color="color",
                  get_radius=450, pickable=True, opacity=0.85),
        pdk.Layer("TextLayer", pins, get_position="[lon, lat]", get_text="label", get_size=15,
                  get_color=[20, 20, 20], get_pixel_offset=[0, -22], background=True,
                  get_background_color=[255, 255, 255, 220]),
    ]
    st.pydeck_chart(pdk.Deck(layers=layers, initial_view_state=view, map_style="light",
                             tooltip={"text": "{label}"}))
    legend = "Red: top pick with your weights. Blue: other candidates."
    if first_site:
        legend += " Green: your first site."
    st.caption(legend + " Pin positions are approximate neighborhood centers.")


def show_ranking(candidates: list[dict], weights: dict) -> list[dict]:
    """One card per neighborhood, best first, with a bar per criterion."""
    ranked = rank(candidates, weights)
    for col, (i, c) in zip(st.columns(len(ranked) or 1), enumerate(ranked, start=1)):
        with col.container(border=True):
            st.markdown(f"**{i}. {c['name']}**")
            st.markdown(f"### {c['total']:.1f} / 5")
            for name in CRITERIA:
                s = c["scores"][name]
                st.progress(s["score"] / 5, text=f"{name.title()} {s['score']}/5")
            with st.expander("Why"):
                for name in CRITERIA:
                    s = c["scores"][name]
                    flag = "" if s.get("evidence", True) else " **No evidence found; scored 3.**"
                    st.markdown(f"**{name.title()}:** {s['reason']}{flag}{link(s['source'])}")
    return ranked


def customer_profile(cust: dict | None) -> str:
    """The stage 1 result as a few lines of text, passed on to stages 2 and 4."""
    cust = cust or {}
    lines = [cust.get("summary", ""), *cust.get("customers", [])]
    lines += [f"{p['label']}: {p['who']} Wants: {p['wants']}" for p in cust.get("personas", [])]
    return "\n".join(filter(None, lines))


def first_sentences(text: str, n: int = 1) -> str:
    return " ".join(re.split(r"(?<=[.!?])\s+", text.strip())[:n])


def headline(text: str, n: int = 2) -> None:
    """Show the first sentences of a summary; the rest is one click away."""
    short = first_sentences(text, n)
    st.info(short)
    if len(short) < len(text.strip()):
        with st.expander("Full summary"):
            st.write(text)


def show_cited(title: str, items: list[dict]) -> None:
    """A collapsed list: the title and count show, the cited detail opens on click."""
    if items:
        with st.expander(f"{title} ({len(items)})"):
            for item in items:
                st.markdown(f"- {item['text']}{link(item.get('source', ''))}")


def money(n: float) -> str:
    return f"${n:,.0f}"


def show_money(budget: dict) -> None:
    """How much to invest and how long until it is earned back. Arithmetic is in scoring.py."""
    lines = budget.get("lines", []) if isinstance(budget, dict) else []
    totals = budget_totals(lines)
    start_low, start_high = totals["one_time"]
    month_low, month_high = totals["monthly"]
    researched_spend = budget.get("average_spend", 0) if isinstance(budget, dict) else 0

    st.subheader("How much to invest, and when you earn it back")
    if not lines:
        st.caption("No researched cost figures in this result yet. Enter your own estimates.")
    a, b, c = st.columns(3)
    investment = a.number_input("Start-up investment ($)", 0, 5_000_000,
                                int((start_low + start_high) / 2), step=10_000)
    monthly_costs = b.number_input("Monthly running costs ($)", 0, 1_000_000,
                                   int((month_low + month_high) / 2), step=1_000)
    spend = c.number_input("Average spend per visit ($)", 1.0, 100.0,
                           float(researched_spend or 9.0), step=0.5)
    d, e, f = st.columns(3)
    customers = d.slider("Customers per day", 20, 600, 220, step=10)
    days = e.slider("Days open per month", 20, 31, 26)
    goods = f.slider("Cost of ingredients (% of sales)", 15, 50, 30)

    result = payback(investment, customers, spend, days, goods, monthly_costs)
    state["page_money"] = {  # what the panel shows, so Quasong can talk about "my numbers"
        "startup_investment": investment, "monthly_running_costs": monthly_costs,
        "spend_per_visit": spend, "customers_per_day": customers, "days_open_per_month": days,
        "ingredients_pct_of_sales": goods, "monthly_revenue": round(result["revenue"]),
        "monthly_profit": round(result["profit"]),
        "months_to_earn_back": round(result["months"], 1) if result["months"] else (
            "no investment entered yet" if not investment else "never at these numbers"),
        "researched_startup_range": totals["one_time"], "researched_monthly_range": totals["monthly"],
    }
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("To invest", money(investment),
              f"{money(start_low)} to {money(start_high)} researched" if lines else None,
              delta_color="off")
    m2.metric("Monthly profit", money(result["profit"]))
    if result["months"]:
        m3.metric("Earned back in", f"{result['months']:.0f} months", f"{result['months'] / 12:.1f} years",
                  delta_color="off")
    elif investment == 0:
        m3.metric("Earned back in", "Enter an investment")
    else:
        m3.metric("Earned back in", "Not at these numbers")
    m4.metric("In-person visits a month", f"{result['visits']:,.0f}")
    st.caption(
        "Investment, running costs and spend start from the cited figures below where found. "
        "Customers per day, days open and ingredient cost are starting assumptions for you to "
        "change. A simple estimate, not financial advice."
    )
    if lines:
        with st.expander(f"Where the cost figures come from ({len(lines)})"):
            for kind, title in (("one_time", "One-time"), ("monthly", "Monthly")):
                for line in (l for l in lines if l["kind"] == kind):
                    st.markdown(
                        f"- **{title} · {line['label']}:** {money(line['low'])} to {money(line['high'])}. "
                        f"{line.get('basis', '')}{link(line.get('source', ''))}"
                    )
            if researched_spend:
                st.markdown(f"- **Average spend per visit:** ${researched_spend:,.2f}"
                            f"{link(budget.get('average_spend_source', ''))}")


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
        index=0 if HAVE_KEYS and not PASSCODE else 1,
        help="Saved results replay the last live run of each step. Use them as the demo backup.",
    )
    live = mode == "Live research"
    if live and PASSCODE:
        if st.text_input("Passcode for live research", type="password") != PASSCODE:
            st.info("Live research is limited to the team and judges. Enter the passcode, or use Saved results.")
            live = False
            mode = "Saved results"
    if live and not HAVE_KEYS:
        st.error("Add ANTHROPIC_API_KEY and TAVILY_API_KEY to .env to run live.")

base = {"business": business, "concept": concept, "city": city, "neighborhoods": neighborhoods}

st.title("Third Place")
st.markdown(
    f"**Mission:** {first_sentences(USE_CASES[concept])} "
    "Each step is researched on the live web by Claude and Tavily, with sources."
)

# -------------------------------------------------------------- progress line

metro_line(STAGES, state["stage"])
st.divider()

stage = state["stage"]

# ---------------------------------------------------------- 1 find customers

if stage == 0:
    st.header("1. Find your customers")
    st.write("Who will come, where they already gather, and what existing places fail to offer them.")
    if st.button("Profile my customers", type="primary", disabled=not neighborhoods):
        state["customer"] = get_result("customer", base, live)
    if state.get("customer"):
        cust = state["customer"]
        show_meta(cust)
        fit = cust["concept_fit"]
        left, right = st.columns([1, 3])
        left.metric("Fit with your mission", f"{fit['score']} / 5")
        with right:
            headline(cust["summary"], 2)
        personas = cust.get("personas", [])
        if personas:
            st.markdown("**Meet your customers**")
            for col, p in zip(st.columns(len(personas)), personas):
                with col.container(border=True):
                    st.markdown(f"#### {p['label']}")
                    st.markdown(first_sentences(p["who"]))
                    st.markdown(f"**Wants:** {first_sentences(p['wants'])}")
                    with st.expander("Where they gather and how to reach them"):
                        st.markdown(f"**Gathers now:** {p['gathers_now']}")
                        st.markdown(f"**How to reach them:** {p['reach']}{link(p.get('source', ''))}")
            st.caption("Composite portraits built from public, community-level sources. Not real individuals.")
        else:
            for line in cust["customers"]:
                st.markdown(f"- {line}")
        show_cited("Where the community already meets", cust.get("community_signals", []))
        show_cited("What brings people to the area", cust["traffic_drivers"])
        show_cited("What existing places are missing", cust["competitor_gaps"])
        with st.expander("Why this fit score, and the suggested use case"):
            st.markdown(f"{fit['reason']}{link(fit.get('source', ''))}")
            st.markdown(f"**Suggested use case:** {cust['suggested_concept']}")

# --------------------------------------------------------------- 2 find a site

elif stage == 1:
    st.header("2. Find a site")
    st.write("Your candidate neighborhoods on the map, scored on demand, competition, cost and feasibility.")
    if st.button("Score my neighborhoods", type="primary", disabled=len(neighborhoods) < 2):
        profile = customer_profile(state.get("customer"))
        state["site"] = get_result("site", {**base, "profile": profile}, live)
    if state.get("site"):
        site = state["site"]
        show_meta(site)
        ranked = rank(site["candidates"], weights)
        if ranked:
            st.success(f"Top pick with your weights: **{ranked[0]['name']}**")
        show_map(ranked)
        ranked = show_ranking(site["candidates"], weights)
        headline(site["summary"], 2)
        if ranked:
            state["chosen"] = st.selectbox("Open your first site in", [c["name"] for c in ranked])

# ----------------------------------------------------------- 3 launch checklist

elif stage == 2:
    chosen = state.get("chosen") or (neighborhoods[0] if neighborhoods else "")
    st.header(f"3. Open in {chosen}: money and checklist")
    st.write("What it costs, when you earn it back, and what to do from permits to opening day.")
    if st.button("Build my launch checklist", type="primary", disabled=not chosen):
        state["checklist"] = get_result("checklist", {**base, "neighborhood": chosen}, live)
    if state.get("checklist"):
        plan = state["checklist"]
        show_meta(plan)
        show_money(plan.get("budget", {}))
        st.subheader("What to do, in order")
        headline(plan["summary"], 1)
        for s_i, section in enumerate(plan["sections"]):
            with st.expander(f"{s_i + 1}. {section['stage']} · {len(section['items'])} actions"):
                for i_i, item in enumerate(section["items"]):
                    label = item["text"] + link(item.get("source", ""), "general guidance")
                    st.checkbox(label, key=f"check-{s_i}-{i_i}")

# ------------------------------------------------------------------- 4 expand

else:
    chosen = state.get("chosen") or (neighborhoods[0] if neighborhoods else "")
    st.header("4. Expand to more sites")
    st.write(f"Where to open next after {chosen}, and what to share across sites.")
    if st.button("Plan my next locations", type="primary", disabled=not chosen):
        profile = customer_profile(state.get("customer"))
        state["expand"] = get_result(
            "expand", {**base, "neighborhood": chosen, "profile": profile}, live
        )
    if state.get("expand"):
        exp = state["expand"]
        show_meta(exp)
        ranked = rank(exp["candidates"], weights)

        st.markdown("**Your sites**")
        metro_line([f"Site 1: {chosen}"] + [f"Site {i}: {c['name']}" for i, c in enumerate(ranked[:2], start=2)], 0)
        st.caption("Site 1 is your first site. Site 2 is the best next location with your weights, site 3 the one after.")

        first = next(
            (c for c in (state.get("site") or {}).get("candidates", []) if c["name"] == chosen),
            None,
        )
        show_map(ranked, first_site=first)
        show_ranking(exp["candidates"], weights)
        headline(exp["summary"], 2)
        if exp["centralize"]:
            with st.expander(f"What to share across sites ({len(exp['centralize'])})"):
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

# --------------------------------------------- companion: Quasong, a floating chat bubble

render_companion(state, base, live=live and HAVE_KEYS)
