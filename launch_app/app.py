"""The page: a four-stage guide with a Next step button.

    1 Find customers -> 2 Find a site -> 3 Launch checklist -> 4 Expand

Run from the repo root:
    uv run streamlit run launch_app/app.py
"""

from __future__ import annotations

import html
import json
import os
import re
import time
from pathlib import Path

import pydeck as pdk
import streamlit as st
from dotenv import load_dotenv

from companion import quasong_status_slot, render_companion, say, status_icon, unsay
from planner import USE_CASES, run_step
from scoring import CRITERIA, DEFAULT_WEIGHTS, budget_totals, payback, rank

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache"  # latest live run
DEMO = HERE / "demo"  # fixed Seattle results, independent of live runs
SAMPLES = HERE / "sample_results"  # made-up data for building the page
load_dotenv(HERE.parent / ".env")

STAGES = ["Find customers", "Find a site", "Launch checklist", "Expand"]
STEP_KEYS = ["customer", "site", "checklist", "expand"]
STEP_NAMES = {"customer": "customer profile", "site": "neighborhood scores",
              "checklist": "launch checklist", "expand": "expansion plan"}

st.set_page_config(page_title="Third Place: local business launch planner", page_icon="☕", layout="wide")
st.markdown(f"<style>{(HERE / 'style.css').read_text()}</style>", unsafe_allow_html=True)
quasong_status_slot(st.session_state)  # Quasong's face and speech bubble: what is going on right now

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
for _name, _value in DEFAULT_WEIGHTS.items():
    state.setdefault(f"w_{_name}", _value)
# Streamlit forgets a widget's value when the widget is not drawn, which happens on every
# stage change. Re-saving these keys keeps ticks, weights and picks across stages.
for _key in list(state.keys()):
    if str(_key).startswith(("check-", "w_", "persona-", "chosen_pick", "money-")):
        state[_key] = state[_key]

MUST_HAVES = [
    "Near transit", "Walk-in foot traffic", "Room for events and groups",
    "Outdoor seating", "Parking", "Near offices or a campus", "Kitchen space for baking",
]
# Startup budget choices and their upper bound in dollars (None = no limit stated).
BUDGETS = {
    "Not sure yet": None, "Under $100k": 100_000, "$100k–$250k": 250_000,
    "$250k–$500k": 500_000, "Over $500k": None,
}
SEATTLE_HOODS = [
    "Capitol Hill", "Ballard", "Columbia City", "Fremont", "Wallingford", "Queen Anne",
    "Beacon Hill", "West Seattle", "University District", "Georgetown", "Greenwood",
    "Rainier Beach", "Lake City", "Belltown", "Green Lake",
]


# ------------------------------------------------------------ getting results


def get_result(step: str, inputs: dict, live: bool) -> dict | None:
    """Run the step live or replay the fixed demo, with cache and sample fallbacks."""
    name = STEP_NAMES[step]
    if live:
        say(state, "searching", f"Researching your {name} on the live web. About 1–2 minutes…", toast=True)
        draw_progress(running=step)
        started, lookups = time.time(), [0]

        def progress(line: str) -> None:  # each Tavily lookup shows in the panel and in Quasong's bubble
            lookups[0] += 1
            took = int(time.time() - started)
            status.write(line)
            status.update(label=f"Researching your {name}… {lookups[0]} lookups · {took // 60}:{took % 60:02d}")
            draw_progress(running=step, detail=f"{lookups[0]} lookups · {took // 60}:{took % 60:02d} · {line}")
            say(state, "searching", line)

        with st.status("Researching with Claude and Tavily…", expanded=True) as status:
            try:
                result = run_step(step, inputs, on_event=progress)
            except Exception as exc:
                status.update(label="Research failed", state="error")
                st.error(f"{type(exc).__name__}: {exc}")
                say(state, "error", f"The {name} research hit a snag ({type(exc).__name__}). "
                    "Try again, or switch to Saved results.", toast=True)
                draw_progress()
                return None
            took = int(time.time() - started)
            status.update(label=f"Research complete: {lookups[0]} lookups in {took // 60}:{took % 60:02d}",
                          state="complete", expanded=False)
        CACHE.mkdir(exist_ok=True)
        (CACHE / f"{step}.json").write_text(json.dumps(result, indent=2))
        n = len(result.get("meta", {}).get("searches", []))
        say(state, "celebrate", f"Your {name} is ready: {n} live lookups, every claim linked to its source.",
            toast=True)
        return result
    for folder in (DEMO, CACHE, SAMPLES):
        path = folder / f"{step}.json"
        if path.exists():
            say(state, "sleepy", f"Loaded the saved demo {name}. Switch to Live research to run yours.",
                toast=True)
            return json.loads(path.read_text())
    st.error(f"No saved result for this step yet. Run it live once to create {step}.json.")
    say(state, "worried", f"No saved {name} yet. Run this step live once.", toast=True)
    return None


# ------------------------------------------------------------------ rendering


def link(url: str, missing: str = "no source found") -> str:
    return f" ([source]({url}))" if url else f" ({missing})"


def stale_note(result: dict, current: dict) -> str:
    """Say which of the owner's current inputs differ from those the result was made for."""
    used = result.get("meta", {}).get("inputs", {})
    if not used:
        return ""
    diffs = [
        label
        for key, label in (("business", "business type"), ("concept", "use case"),
                           ("city", "city"), ("neighborhoods", "neighborhoods"))
        if key in used and used[key] != current.get(key)
    ]
    if (used.get("preferences") or "") != (current.get("preferences") or ""):
        diffs.append("your priorities")
    return ", ".join(diffs)


def show_meta(result: dict, current: dict | None = None) -> None:
    meta = result.get("meta", {})
    if meta.get("sample"):
        st.warning("Sample data for building the page. It is made up, not real research.")
        return
    changed = stale_note(result, current or {})
    if changed:
        rerun = "Press the button above to research again." if live else (
            "Saved results only cover the demo case. Switch to Live research to run yours."
        )
        st.warning(f"These results were made before you changed: {changed}. {rerun}")
        say(state, "worried", f"Heads up: these results are older than your change to {changed}.",
            once=f"stale-{stage}")  # the page-wide "out of date" notice is the toast
    else:
        unsay(state, f"stale-{stage}")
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


def metro_line(stops: list[str], current: int, all_done: bool = False,
               states: list[tuple[str, str]] | None = None, where=None) -> None:
    """Draw a metro line: one numbered stop per stage, current one filled. Without `states`,
    stops before the current one are ticked; with them, each stop shows its own status
    (ready, stale, running, todo) and a short note under its name."""
    parts = []
    for i, name in enumerate(stops):
        if states:
            kind, note = states[i]
        else:
            kind, note = ("done" if all_done or i < current else ""), ""
        cls = f"{kind} now" if i == current else kind
        if i:
            parts.append(f'<div class="seg {"on" if i <= current or all_done else ""}"></div>')
        mark = {"done": "✓", "ready": "✓", "stale": "!", "running": "…"}.get(kind, str(i + 1))
        note_html = f'<div class="note">{html.escape(note)}</div>' if note else ""
        parts.append(
            f'<div class="stop {cls}"><div class="dot">{mark}</div>'
            f'<div class="name">{html.escape(name)}</div>{note_html}</div>'
        )
    (where or st).markdown(f'<div class="tp-metro">{"".join(parts)}</div>', unsafe_allow_html=True)


def step_states(running: str | None = None) -> list[tuple[str, str]]:
    """Each step's status for the progress line: running, not run, out of date, or ready."""
    chosen = state.get("chosen") or (neighborhoods[0] if neighborhoods else "")
    out = []
    for key in STEP_KEYS:
        result = state.get(key)
        meta = (result or {}).get("meta", {})
        made_for = meta.get("inputs", {}).get("neighborhood")
        if key == running:
            out.append(("running", "Researching…"))
        elif not result:
            out.append(("todo", "Not run yet"))
        elif stale_note(result, base) or (key in ("checklist", "expand") and made_for and made_for != chosen):
            out.append(("stale", "Out of date"))
        elif meta.get("sample"):
            out.append(("ready", "Sample data"))
        else:
            out.append(("ready", f"Ready · {len(meta.get('searches', []))} lookups"))
    return out


def draw_progress(running: str | None = None, detail: str = "") -> None:
    """The status strip (steps ready, out of date, latest news, activity log) and the
    progress line. Drawn at the top, redrawn while research runs and at the end of the page."""
    states = step_states(running)
    ready = sum(k == "ready" for k, _ in states)
    stale = sum(k == "stale" for k, _ in states)
    chips = [f'<span class="tp-chip ok">✓ {ready} of {len(states)} steps ready</span>']
    if stale:
        chips.append(f'<span class="tp-chip warn">! {stale} out of date</span>')
    if running:
        chips.append(f'<span class="tp-chip run">● Researching your {STEP_NAMES[running]}…</span>')
    log = state.get("activity", [])
    if running and detail:  # live progress at the top, so nobody has to scroll to the panel
        chips.append(f'<span class="tp-latest">{html.escape(detail)}</span>')
    elif log:
        last = log[0]
        chips.append(f'<span class="tp-latest">{last["icon"]} {html.escape(last["text"])} '
                     f'<small>{last["at"][:5]}</small></span>')
    with STATUS_BAR.container():
        left, right = st.columns([5, 1], vertical_alignment="center")
        left.markdown(f'<div class="tp-statusbar">{"".join(chips)}</div>', unsafe_allow_html=True)
        new = state.get("activity_count", 0) - state.get("activity_seen", 0)
        with right.popover(f"🔔 {new}" if new > 0 else "🔔", use_container_width=True,
                           help="What happened on this page"):
            st.markdown("**What happened on this page**")
            if not log:
                st.caption("Nothing yet. Research, ticks and warnings will show here.")
            for item in log:
                st.markdown(f"`{item['at'][:5]}` {item['icon']} {item['text']}")
    metro_line(STAGES, state["stage"], states=states, where=METRO)


def step_header(number: int, title: str, subtitle: str) -> None:
    """Eyebrow, serif title and one plain line saying what the step answers."""
    st.markdown(
        f'<div class="tp-step"><div class="eyebrow">Step {number} of {len(STAGES)}</div>'
        f"<h2>{html.escape(title)}</h2><p>{html.escape(subtitle)}</p></div>",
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
            "color": [196, 83, 47] if i == 1 else [61, 110, 143],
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
                "color": [63, 125, 88],
            }
        )
    if not pins:
        st.caption("No map: this result has no pin positions.")
        return
    view = pdk.ViewState(
        latitude=sum(p["lat"] for p in pins) / len(pins),
        longitude=sum(p["lon"] for p in pins) / len(pins),
        zoom=10,
    )
    layers = [
        pdk.Layer("ScatterplotLayer", pins, get_position="[lon, lat]", get_fill_color="color",
                  get_radius=450, pickable=True, opacity=0.85),
        pdk.Layer("TextLayer", pins, get_position="[lon, lat]", get_text="label", get_size=15,
                  get_color=[42, 31, 26], get_pixel_offset=[0, -22], background=True,
                  get_background_color=[255, 255, 255, 220]),
    ]
    st.pydeck_chart(pdk.Deck(layers=layers, initial_view_state=view, map_style="light",
                             tooltip={"text": "{label}"}))
    legend = "Terracotta: top pick with your weights. Blue: other candidates."
    if first_site:
        legend += " Green: your first site."  # sage pin
    st.caption(legend + " Pin positions are approximate neighborhood centers.")


def show_ranking(candidates: list[dict], weights: dict) -> list[dict]:
    """One card per neighborhood, best first, with a bar per criterion."""
    ranked = rank(candidates, weights)
    for col, (i, c) in zip(st.columns(len(ranked) or 1), enumerate(ranked, start=1)):
        with col.container(key=f"card-{'top-' if i == 1 else ''}rank-{i}"):
            badge = '<span class="tp-rank top">Top pick</span>' if i == 1 else f'<span class="tp-rank">#{i}</span>'
            st.markdown(
                f"{badge}<div style='font-weight:600;margin-top:.35rem'>{html.escape(c['name'])}</div>"
                f"<div class='tp-score'>{c['total']:.1f}<small> / 5</small></div>",
                unsafe_allow_html=True,
            )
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
    chosen = chosen_personas(cust)
    if chosen:
        lines.append("The owner chose to design for these customer groups:")
    lines += [f"{p['label']}: {p['who']} Wants: {p['wants']}" for p in chosen]
    return "\n".join(filter(None, lines))


def chosen_personas(cust: dict | None) -> list[dict]:
    """Personas the owner ticked in stage 1 (all of them until they untick one)."""
    personas = (cust or {}).get("personas", [])
    return [p for i, p in enumerate(personas) if state.get(f"persona-{i}", True)]


def preferences_text(budget: str, rent: int, seats: int, must: list[str], serve: str, notes: str) -> str:
    """The owner's priorities as plain lines for Claude's prompt. Empty if they gave none."""
    lines = []
    if budget != "Not sure yet":
        lines.append(f"Startup budget: {budget}")
    if rent:
        lines.append(f"Maximum monthly rent: ${rent:,}")
    if seats:
        lines.append(f"Seats wanted: about {seats}")
    if must:
        lines.append("Must have: " + ", ".join(must))
    if serve.strip():
        lines.append(f"Customers they most want to serve: {serve.strip()}")
    if notes.strip():
        lines.append(f"Other notes: {notes.strip()}")
    return "\n".join(lines)


def weight_controls() -> dict:
    """Sliders for what matters most, beside the ranking they change."""
    with st.expander("What matters most to you? Move a slider and the ranking updates with no new search", expanded=True):
        cols = [*st.columns(2), *st.columns(2)] if state["money_open"] else st.columns(len(CRITERIA))
        for col, (name, desc) in zip(cols, CRITERIA.items()):
            col.slider(name.title(), 0, 100, step=5, help=desc, key=f"w_{name}")
        st.button("Reset", help="Back to the default weights", on_click=lambda: state.update(
            {f"w_{name}": value for name, value in DEFAULT_WEIGHTS.items()}
        ))
        weights = {name: state[f"w_{name}"] for name in CRITERIA}
        total = sum(weights.values())
        if not total:
            st.warning("Raise at least one weight or press Reset to rank neighborhoods.")
            return weights
        st.caption("Share of the score: " + " · ".join(
            f"{name.title()} {100 * w / total:.0f}%" for name, w in weights.items()
        ))
    return weights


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
    return f"-${-n:,.0f}" if n < 0 else f"${n:,.0f}"


def check_limits(lines: list[dict], investment: float, rent_limit: int, budget_cap: int | None) -> None:
    """Compare the researched rent and the investment with the limits the owner gave."""
    rents = [l for l in lines if l["kind"] == "monthly" and "rent" in l["label"].lower()]
    if rent_limit and rents:
        low, high = min(l["low"] for l in rents), max(l["high"] for l in rents)
        span = f"Researched rent is {money(low)} to {money(high)} a month"
        if low > rent_limit:
            st.error(f"{span}, above your limit of {money(rent_limit)}. Look for a smaller space or a cheaper neighborhood.")
            say(state, "worried", f"Rent here starts at {money(low)} a month, above your {money(rent_limit)} limit.",
                toast=True, once="rent")
        elif high > rent_limit:
            st.warning(f"{span}. Only the cheaper spaces fit your limit of {money(rent_limit)}.")
        else:
            st.success(f"{span}, within your limit of {money(rent_limit)}.")
    elif rent_limit:
        st.caption(f"No researched rent figure to check against your limit of {money(rent_limit)}.")
    if budget_cap and investment > budget_cap:
        st.error(f"The start-up investment of {money(investment)} is over your budget of up to {money(budget_cap)}.")
        say(state, "worried", f"{money(investment)} to start is over your budget of {money(budget_cap)}.",
            toast=True, once="budget")
    elif budget_cap and investment:
        st.success(f"The start-up investment of {money(investment)} fits your budget of up to {money(budget_cap)}.")


def show_money(budget: dict, rent_limit: int = 0, budget_cap: int | None = None) -> None:
    """How much to invest and how long until it is earned back. Arithmetic is in scoring.py."""
    lines = budget.get("lines", []) if isinstance(budget, dict) else []
    totals = budget_totals(lines)
    start_low, start_high = totals["one_time"]
    researched_spend = budget.get("average_spend", 0) if isinstance(budget, dict) else 0

    compact = state["money_open"]
    if not compact:
        st.subheader("How much to invest, and when you earn it back")
    if not lines:
        st.caption("No researched cost figures in this result yet. Enter your own estimates.")
    if not researched_spend:
        st.caption("The initial $9 spend per visit is an assumption. Enter your own estimate.")
    state.setdefault("money-spend", float(researched_spend if researched_spend > 0 else 9.0))
    state.setdefault("money-customers", 220)
    state.setdefault("money-days", 26)
    state.setdefault("money-goods", 30)
    if compact:
        customers = st.slider("Customers per day", 20, 600, key="money-customers")
        controls = st.expander("Your assumptions")
        a = b = c = e = f = controls
    else:
        a, b, c = st.columns(3)
        d, e, f = st.columns(3)
        customers = d.slider("Customers per day", 20, 600, key="money-customers")
    investment = a.number_input("Start-up investment ($)", 0, step=10_000, key="money-investment")
    monthly_costs = b.number_input("Monthly running costs ($)", 0, step=1_000, key="money-monthly",
                                   help="Fixed costs only. Ingredients are deducted separately.")
    spend = c.number_input("Average spend per visit ($)", 0.01, step=0.5, key="money-spend")
    days = e.slider("Days open per month", 20, 31, key="money-days")
    goods = f.slider("Cost of ingredients (% of sales)", 15, 50, key="money-goods")

    result = payback(investment, customers, spend, days, goods, monthly_costs)
    target = result["break_even_per_day"]
    if target is None:
        st.warning("Enter monthly running costs to see break-even, profit and payback.")
    else:
        gap = customers - target
        status = st.success if gap > 0 else st.error if gap < 0 else st.info
        detail = (f"{gap:,} above target" if gap > 0 else
                  f"{-gap:,} below target" if gap < 0 else "right at the target")
        status(f"**You need {target:,} customers a day to break even.** "
               f"At {customers:,} a day, you’re {detail}.")

    state["page_money"] = {  # what the panel shows, so Quasong can talk about "my numbers"
        "startup_investment": investment, "monthly_running_costs": monthly_costs,
        "spend_per_visit": spend, "customers_per_day": customers, "days_open_per_month": days,
        "ingredients_pct_of_sales": goods, "monthly_revenue": round(result["revenue"]),
        "break_even_per_day": target,
        "monthly_profit": round(result["profit"]) if result["profit"] is not None else None,
        "months_to_earn_back": round(result["months"], 1) if result["months"] else (
            None if not monthly_costs or not investment else "never at these numbers"),
        "researched_startup_range": totals["one_time"], "researched_monthly_range": totals["monthly"],
        "owner_rent_limit": rent_limit, "owner_budget_cap": budget_cap,
    }
    if investment and result["profit"] is not None and not result["months"]:
        say(state, "worried", "At these numbers the café never earns back its investment. "
            "Try more customers per day or lower costs.", toast=True, once="payback")
    elif result["months"]:
        unsay(state, "payback")
        said = state.setdefault("quasong_said", {})
        if said.get("payback_months") not in (None, round(result["months"])):  # the owner moved a number
            say(state, "idle", f"At these numbers you earn the investment back in about "
                f"{result['months']:.0f} months.")
        said["payback_months"] = round(result["months"])
    if monthly_costs:
        m1, m2, m3, m4 = (*st.columns(2), *st.columns(2)) if compact else st.columns(4)
        m2.metric("Monthly profit", money(result["profit"]))
        if result["months"]:
            m3.metric("Earned back in", f"{result['months']:.0f} months",
                      f"{result['months'] / 12:.1f} years", delta_color="off")
        else:
            m3.metric("Earned back in", "—", "Add investment" if not investment else "No profit",
                      delta_color="off")
    else:
        m1, m4 = st.columns(2)
    m1.metric("To invest", money(investment))
    m4.metric("Visits a month" if compact else "In-person visits a month", f"{result['visits']:,.0f}")
    check_limits(lines, investment, rent_limit, budget_cap)
    st.caption(
        "Break-even covers monthly bills and ingredients. Payback also recovers the opening investment. "
        "Costs combine research midpoints with editable assumptions. Estimates only."
    )
    if lines:
        with st.expander(f"Where the cost figures come from ({len(lines)})"):
            if start_high:
                st.caption(f"Researched opening costs range from {money(start_low)} to {money(start_high)}.")
            for kind, title in (("one_time", "One-time"), ("monthly", "Monthly")):
                for line in (l for l in lines if l["kind"] == kind):
                    amount = money(line["low"])
                    if line["low"] != line["high"]:
                        amount += " to " + money(line["high"])
                    st.markdown(
                        f"- **{title} · {line['label']}:** {amount}. "
                        f"{line.get('basis', '')}{link(line.get('source', ''))}"
                    )
            if researched_spend:
                st.markdown(f"- **Average spend per visit:** ${researched_spend:,.2f}"
                            f"{link(budget.get('average_spend_source', ''))}")


# Amy's investment and payback side panel: cost categories, editor and supply chain.
COST_CATEGORIES = ["Build-out and equipment", "Permits and fees", "Rent", "Labor",
                   "Ingredients and materials", "Utilities", "Advertising", "Other"]
# Words in a researched cost line's label that place it in a category (first match wins).
CATEGORY_WORDS = [
    ("Rent", ("rent", "lease")),
    ("Labor", ("staff", "labor", "labour", "wage", "payroll", "hiring")),
    ("Utilities", ("utilit", "electric", "internet")),
    ("Advertising", ("advertis", "marketing", "launch", "promo")),
    ("Permits and fees", ("permit", "licen", "fee")),
    ("Ingredients and materials", ("ingredient", "suppl", "stock", "inventory", "material")),
    ("Build-out and equipment", ("build", "equip", "renovat", "furnit", "fixture")),
]
# Starting assumptions for a café of about 1,200 square feet, used only where the research
# found no figure. They are placeholders for the owner to replace, and are marked as such.
DEFAULT_COSTS = [
    ("Build-out and equipment", "Build-out", "One-time", 120_000),
    ("Build-out and equipment", "Espresso, ovens, refrigeration", "One-time", 60_000),
    ("Permits and fees", "Licenses, permits, plan review", "One-time", 5_000),
    ("Rent", "Lease deposit", "One-time", 12_000),
    ("Ingredients and materials", "Opening stock", "One-time", 8_000),
    ("Advertising", "Opening events and signs", "One-time", 4_000),
    ("Rent", "Rent", "Monthly", 5_500),
    ("Labor", "Staff wages and payroll taxes", "Monthly", 24_000),
    ("Utilities", "Power, water, internet", "Monthly", 1_500),
    ("Advertising", "Community events and local ads", "Monthly", 800),
    ("Other", "Insurance and software", "Monthly", 700),
]


def saved(step: str) -> dict:
    """This session's result for a step, else the last saved one, else nothing."""
    if state.get(step):
        return state[step]
    for folder in (DEMO, CACHE, SAMPLES):
        path = folder / f"{step}.json"
        if path.exists():
            return json.loads(path.read_text())
    return {}


CATEGORY_LOOK = {  # icon and bar color per cost category
    "Build-out and equipment": ("🛠️", "#E4572E"),
    "Permits and fees": ("📋", "#8E6C8A"),
    "Rent": ("🏠", "#2E86AB"),
    "Labor": ("👥", "#F2A541"),
    "Ingredients and materials": ("🥐", "#76B041"),
    "Utilities": ("💡", "#17BEBB"),
    "Advertising": ("📣", "#D7263D"),
    "Other": ("➕", "#7D8597"),
}
SUPPLY_ICONS = [("☕", ("coffee", "bean", "roast")), ("🌾", ("flour", "grain", "farm", "wheat")),
                ("🥛", ("milk", "dairy")), ("📦", ("packag", "cup", "bulk", "grocer")),
                ("🧊", ("refriger", "oven", "equipment", "espresso machine"))]


def cost_rows(budget: dict) -> list[dict]:
    """Researched cost lines sorted into categories, plus assumptions for what is missing."""
    rows = []
    for line in budget.get("lines", []) if isinstance(budget, dict) else []:
        label = line["label"].lower()
        category = next(  # match at the start of a word, so "coffee" is not read as "fee"
            (c for c, words in CATEGORY_WORDS if any(re.search(rf"\b{w}", label) for w in words)),
            "Other",
        )
        if category == "Ingredients and materials" and line["kind"] == "monthly":
            continue  # counted as a share of sales instead, so it grows with customers
        rows.append({
            "category": category,
            "item": line["label"],
            "when": "One-time" if line["kind"] == "one_time" else "Monthly",
            "amount": round((line["low"] + line["high"]) / 2),
            "source": line.get("source", ""),
            "assumed": False,
        })
    covered = {(r["category"], r["when"]) for r in rows}
    has_fixed = any(r["when"] == "Monthly" and r["amount"] > 0 for r in rows)
    for category, item, when, amount in DEFAULT_COSTS:
        if (category, when) not in covered:
            if when == "Monthly" and not has_fixed:
                amount = 0
            rows.append({"category": category, "item": item, "when": when, "amount": amount,
                         "source": "", "assumed": True})
    order = {c: i for i, c in enumerate(COST_CATEGORIES)}
    return sorted(rows, key=lambda r: (r["when"] != "One-time", order[r["category"]]))


def cost_bars(title: str, rows: list[dict]) -> None:
    """One colored bar per category, longest first, with the lines that make it up."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        if row["amount"] > 0:
            groups.setdefault(row["category"], []).append(row)
    totals = {c: sum(r["amount"] for r in lines) for c, lines in groups.items()}
    top = max(totals.values(), default=0) or 1
    parts = [
        f'<div style="display:flex;justify-content:space-between;font-weight:700;'
        f'margin:6px 0 8px"><span>{title}</span><span>{money(sum(totals.values()))}</span></div>'
    ]
    for category in sorted(totals, key=totals.get, reverse=True):
        icon, color = CATEGORY_LOOK[category]
        detail = " · ".join(
            f"{html.escape(r['item'])} {money(r['amount'])}"
            + (" <i>(assumption)</i>" if r.get("assumed") else "")
            for r in groups[category]
        )
        parts.append(
            f'<div style="margin-bottom:10px">'
            f'<div style="display:flex;justify-content:space-between">'
            f'<span>{icon} {category}</span><b>{money(totals[category])}</b></div>'
            f'<div style="background:rgba(128,128,128,0.18);border-radius:6px;height:10px;margin:3px 0">'
            f'<div style="width:{max(2, 100 * totals[category] / top):.0f}%;height:10px;'
            f'border-radius:6px;background:{color}"></div></div>'
            f'<div style="font-size:0.78rem;opacity:0.7">{detail}</div></div>'
        )
    st.markdown("".join(parts), unsafe_allow_html=True)


def money_panel() -> None:
    """Use one budget for the main calculator, the optional breakdown and Quasong."""
    plan = saved("checklist")
    meta = plan.get("meta", {})
    made_for = meta.get("inputs", {}).get("neighborhood")
    if state["money_open"]:
        title, close = st.columns([6, 1], vertical_alignment="center")
        title.subheader("Investment and payback")
        if close.button("✕", key="close-money", help="Close this panel"):
            state["money_open"] = False
            st.rerun()
        if made_for:
            st.caption(f"{made_for} · Estimates include editable assumptions.")
    first_site = state.get("chosen") or (chosen if stage >= 2 else None)
    if made_for and first_site and made_for != first_site:
        st.warning(f"These costs cover {made_for}. Select {made_for} or research the new site in step 3.")
        state.pop("page_money", None)
        return

    budget = plan.get("budget") or {}
    stamp = (meta.get("generated_at"), made_for, budget)
    if state.get("costs_for") != stamp:
        forget("money-")
        forget("cost-")
        state["costs"], state["costs_for"] = cost_rows(budget), stamp
    costs = state["costs"]
    added = state.pop("recalculate_costs", None)
    if added:
        state.pop("money-monthly" if added == "Monthly" else "money-investment", None)
    # Apply a line edit before drawing the calculator, including on the first rerun.
    for i, row in enumerate(costs):
        amount = state.get(f"cost-{i}", row["amount"])
        if amount != row["amount"]:
            row.update(amount=amount, assumed=False)
            state.pop("money-monthly" if row["when"] == "Monthly" else "money-investment", None)
    investment = sum(r["amount"] for r in costs if r["when"] == "One-time")
    fixed = sum(r["amount"] for r in costs if r["when"] == "Monthly")
    state.setdefault("money-investment", investment)
    state.setdefault("money-monthly", fixed)
    show_money(budget, rent_limit, BUDGETS[budget_choice])
    snapshot = state["page_money"]
    snapshot["cost_lines"] = [{k: v for k, v in row.items() if k != "source"} for row in costs[:40]]
    ingredients = snapshot["monthly_revenue"] * snapshot["ingredients_pct_of_sales"] / 100
    custom = (snapshot["startup_investment"], snapshot["monthly_running_costs"]) != (investment, fixed)
    title = "Where the money goes"
    if not custom and fixed:
        title += f" · {money(investment)} to open, {money(fixed + ingredients)} a month"
    with st.expander(title):
        if custom:
            st.caption("The calculator uses your custom totals. Editing a line below restores the "
                       "itemized total for that category.")
        cost_bars("To open", [r for r in costs if r["when"] == "One-time"])
        cost_bars("Every month", [r for r in costs if r["when"] == "Monthly"] + [{
            "category": "Ingredients and materials", "amount": round(ingredients),
            "item": f"{snapshot['ingredients_pct_of_sales']}% of sales",
        }])
        if any(r["assumed"] for r in costs):
            st.caption("Lines marked (assumption) are placeholders, not research. Replace them with your own quotes.")
        with st.popover("Edit costs or add your own", icon=":material/edit:", use_container_width=True):
            for i, row in enumerate(costs):
                row["amount"] = st.number_input(
                    f"{CATEGORY_LOOK[row['category']][0]} {row['item']} ({row['when'].lower()})",
                    0, 5_000_000, int(row["amount"]), step=500, key=f"cost-{i}")
            with st.form("add-cost", clear_on_submit=True, border=False):
                st.markdown("**Name your own cost**")
                name = st.text_input("Name", placeholder="e.g. Board games and books")
                c1, c2 = st.columns(2)
                amount = c1.number_input("Amount ($)", 0, 5_000_000, 0, step=100)
                when = c2.selectbox("When", ["Monthly", "One-time"])
                category = st.selectbox("Category", COST_CATEGORIES, index=len(COST_CATEGORIES) - 1)
                if st.form_submit_button("Add") and name.strip() and amount:
                    state["recalculate_costs"] = when
                    costs.append({"category": category, "item": name.strip(), "when": when,
                                  "amount": amount, "source": "", "assumed": False})
                    st.rerun()

    suppliers = [i for s in plan.get("sections", []) if "supplier" in s["stage"].lower()
                 for i in s["items"]]
    news = saved("expand").get("supplier_notes", [])
    if suppliers or news:
        with st.expander(f"Supply chain: where it comes from ({len(suppliers) + len(news)})"):
            for item in suppliers:
                text = item["text"].lower()
                icon = next((i for i, words in SUPPLY_ICONS if any(w in text for w in words)), "🚚")
                with st.container(border=True):
                    st.markdown(f"{icon} {item['text']}{link(item.get('source', ''), 'general guidance')}")
            if news:
                st.markdown("**Supplier cost news**")
                for item in news:
                    st.markdown(f"- {item['text']}{link(item.get('source', ''))}")
    st.caption("A simple estimate from cited figures and your own assumptions, not financial advice.")


# --------------------------------------------------------------------- inputs

with st.sidebar:
    st.header("Your business")
    business = st.text_input("Business type", "Café and bakery")
    concept = st.selectbox("What is it for? (use case)", list(USE_CASES), key="concept_pick")
    st.caption(USE_CASES[concept])
    city = st.text_input("City", "Seattle, WA")
    neighborhoods = st.multiselect(
        "Neighborhoods to compare (2 or 3)",
        SEATTLE_HOODS,
        default=["Capitol Hill", "Ballard", "Columbia City"],
        max_selections=3,
        accept_new_options=True,
        help="Pick from the list or type any neighborhood and press Enter.",
    )

    st.header("Your priorities")
    st.caption("Optional. Claude reads these in every step, and stage 3 checks the money against them.")
    budget_choice = st.selectbox("Startup budget", list(BUDGETS))
    rent_limit = st.number_input("Most you can pay in rent per month ($)", 0, 50_000, 0, step=500,
                                 help="0 means not sure yet.")
    seats = st.number_input("Seats you want", 0, 200, 0, step=5, help="0 means not sure yet.")
    must = st.multiselect("Must-haves for the site", MUST_HAVES)
    serve = st.text_input("Who do you most want to serve?",
                          placeholder="e.g. new parents, remote workers, seniors")
    notes = st.text_area("Anything else Claude should know?",
                         placeholder="e.g. gluten-free menu, open late, I live in Ballard",
                         height=80)
    preferences = preferences_text(budget_choice, rent_limit, seats, must, serve, notes)

    st.header("Mode")
    mode = st.radio(
        "Results",
        ["Live research", "Saved results"],
        index=0 if HAVE_KEYS and not PASSCODE else 1,
        help="Saved results replay a fixed Seattle demo. Live research uses your settings.",
    )
    live = mode == "Live research"
    if live and PASSCODE:
        if st.text_input("Passcode for live research", type="password") != PASSCODE:
            st.info("Live research is limited to the team and judges. Enter the passcode, or use Saved results.")
            live = False
            mode = "Saved results"
    if live and not HAVE_KEYS:
        st.error("Add ANTHROPIC_API_KEY and TAVILY_API_KEY to .env to run live.")

say(state, "idle" if live else "sleepy",
    "Live research is on. Click me to ask anything ♪" if live else
    "Saved demo mode, so I'm napping. Switch to Live research to chat with me.", once="mode")

base = {
    "business": business, "concept": concept, "city": city, "neighborhoods": neighborhoods,
    "preferences": preferences,
}
LIVE_HELP = "Live research takes about one to two minutes and uses API credits."


def announce_top(step: str, top: str) -> None:
    """Tell the owner when their slider weights change which neighborhood comes first."""
    key = f"quasong_top_{step}"
    before = state.get(key)
    if before and before != top:
        say(state, "celebrate", f"New top pick: {top} (was {before}). Your sliders flipped it.", toast=True)
    state[key] = top


def run_button(label: str, disabled: bool = False) -> bool:
    """The step's main button. Saved mode says it is replaying, not researching."""
    if not live:
        label += " (saved demo result)"
    return st.button(label, type="primary", disabled=disabled, help=LIVE_HELP if live else None)


def forget(prefix: str) -> None:
    """Clear ticks or picks that belonged to an older result."""
    for key in [k for k in state.keys() if str(k).startswith(prefix)]:
        del state[key]

mode_pill = ('<span class="tp-pill live">● Live research</span>' if live
             else '<span class="tp-pill saved">● Saved demo results</span>')
place = ", ".join(neighborhoods) or "no neighborhoods yet"
st.markdown(
    f"""<div class="tp-hero"><div class="tp-logo"><svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 8h1a4 4 0 0 1 0 8h-1"/><path d="M3 8h14v9a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4Z"/><path d="M6 2v2M10 2v2M14 2v2"/></svg></div><div>
    <h1>Third Place</h1>
    <p><b>Mission:</b> {html.escape(first_sentences(USE_CASES[concept]))}
    Every step is researched on the live web by Claude and Tavily, with sources you can open.</p>
    {mode_pill}<span class="tp-pill">{html.escape(business)} · {html.escape(concept)}</span>
    <span class="tp-pill">{html.escape(city)}: {html.escape(place)}</span>
    </div></div>""",
    unsafe_allow_html=True,
)
if not live:
    st.caption(
        "Saved demo results: each step replays earlier research for a community social café "
        "in Capitol Hill, Ballard and Columbia City. Switch to Live research in the sidebar to "
        "research your own inputs."
    )
if preferences:
    with st.expander("Personalized for your priorities"):
        st.text(preferences)

if state.get("mission_closed"):
    if st.button("Show mission", type="tertiary"):
        state["mission_closed"] = False
        st.rerun()
else:  # the mission banner: first thing on every stage, closable
    banner, close = st.columns([30, 1], vertical_alignment="center")
    banner.markdown(
        '<div style="background:#E4572E;color:#fff;border-radius:10px;padding:14px 20px">'
        '<div style="font-size:0.8rem;letter-spacing:0.08em;opacity:0.85">OUR MISSION</div>'
        '<div style="font-size:1.6rem;font-weight:700;line-height:1.3">Meet in person.</div>'
        f'<div style="margin-top:2px">{html.escape(first_sentences(USE_CASES[concept]))}</div>'
        "</div>",
        unsafe_allow_html=True,
    )
    if close.button("✕", help="Close the mission banner"):
        state["mission_closed"] = True
        st.rerun()

# Amy's investment and payback panel, drawn as a right-hand sidebar that mirrors the left one
# (pinned and styled in style.css). Open by default; a tab on the right edge reopens it.
state.setdefault("money_open", True)
main = st.container()
if not state["money_open"]:
    with st.container(key="money-tab"):
        if st.button("Payback", icon=":material/payments:", key="open-money",
                     help="Open the investment and payback panel"):
            state["money_open"] = True
            st.rerun()

with main:
    # -------------------------------------------------------------- progress line

    STATUS_BAR, METRO = st.empty(), st.empty()  # filled by draw_progress()
    draw_progress()
    st.divider()

    stage = state["stage"]
    STAGE_HINTS = [
        "Step 1: I'll narrate every search while I profile your customers.",
        "Step 2: move the sliders and I'll shout if your top pick changes.",
        "Step 3: tick tasks as you go and I'll cheer you on.",
        "Step 4: let's find your next spots.",
    ]
    say(state, "idle" if live else "sleepy", STAGE_HINTS[stage], once="stage")

    # ---------------------------------------------------------- 1 find customers

    if stage == 0:
        step_header(1, "Find your customers",
                    "Who will come, where they already gather, and what existing places fail to offer them.")
        if run_button("Profile my customers", disabled=not neighborhoods):
            result = get_result("customer", base, live)
            if result:
                state["customer"] = result
                forget("persona-")
        if state.get("customer"):
            cust = state["customer"]
            show_meta(cust, base)
            fit = cust["concept_fit"]
            left, right = st.columns([1, 3])
            left.metric("Mission fit", f"{fit['score']} / 5")
            with right:
                headline(cust["summary"], 2)
            better = cust.get("suggested_use_case")
            if better in USE_CASES and better != concept:
                with st.container(key="card-suggestion"):
                    st.markdown(f"**The evidence points to a different use case: {better}.** "
                                f"{first_sentences(cust['suggested_concept'])}")
                    st.button(f"Switch to {better}", on_click=lambda: state.update(concept_pick=better),
                              help="Changes the use case in the sidebar. Then run this step again.")
            personas = cust.get("personas", [])
            if personas:
                st.markdown("**Meet your customers. Tick the groups you want to design for.**")
                for i, (col, p) in enumerate(zip(st.columns(len(personas)), personas)):
                    with col.container(key=f"card-persona-{i}"):
                        st.markdown(f"#### {p['label']}")
                        state.setdefault(f"persona-{i}", True)
                        st.checkbox("Design for this group", key=f"persona-{i}")
                        st.markdown(first_sentences(p["who"]))
                        st.markdown(f"**Wants:** {first_sentences(p['wants'])}")
                        with st.expander("Where they gather and how to reach them"):
                            st.markdown(f"**Gathers now:** {p['gathers_now']}")
                            st.markdown(f"**How to reach them:** {p['reach']}{link(p.get('source', ''))}")
                st.caption(
                    "Composite portraits built from public, community-level sources, not real "
                    "individuals. Steps 2 and 4 score neighborhoods for the groups you tick."
                )
                if not chosen_personas(cust):
                    st.warning("No group ticked. The next steps will use the general customer summary.")
                    say(state, "worried", "No customer group ticked, so I'll plan for everyone in general.",
                        toast=True, once="personas")
                else:
                    unsay(state, "personas")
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
        step_header(2, "Find a site",
                    "Your neighborhoods on the map, scored on demand, competition, cost and ease of opening.")
        if not state.get("customer"):
            st.caption("No customer profile yet, so scoring will use your use case alone. Step 1 makes it sharper.")
        elif chosen_personas(state["customer"]):
            names = ", ".join(p["label"] for p in chosen_personas(state["customer"]))
            st.caption(f"Scoring for the customer groups you picked: {names}.")
        if run_button("Score my neighborhoods", disabled=len(neighborhoods) < 2):
            profile = customer_profile(state.get("customer"))
            result = get_result("site", {**base, "profile": profile}, live)
            if result:
                state["site"] = result
                forget("chosen_pick")
                state.pop("quasong_top_site", None)  # a new result is not a slider flip
        if len(neighborhoods) < 2:
            st.caption("Pick at least two neighborhoods in the sidebar to compare.")
        if state.get("site"):
            site = state["site"]
            show_meta(site, base)
            weights = weight_controls()
            ranked = rank(site["candidates"], weights)
            if ranked:
                st.success(f"Top pick with your weights: **{ranked[0]['name']}**")
                announce_top("site", ranked[0]["name"])
                show_map(ranked)
                show_ranking(site["candidates"], weights)
                headline(site["summary"], 2)
                names = [c["name"] for c in ranked]
                if state.get("chosen_pick") not in names:
                    state.pop("chosen_pick", None)
                state["chosen"] = st.selectbox(
                    "Where will you open your first site?", names, key="chosen_pick",
                    help="Steps 3 and 4 plan around this neighborhood.",
                )
                said = state.setdefault("quasong_said", {})
                if said.get("chosen") not in (None, state["chosen"]):
                    say(state, "celebrate", f"First site set to {state['chosen']}. Steps 3 and 4 plan around it.",
                        toast=True)
                said["chosen"] = state["chosen"]

    # ----------------------------------------------------------- 3 launch checklist

    elif stage == 2:
        chosen = state.get("chosen") or (neighborhoods[0] if neighborhoods else "")
        step_header(3, f"Open in {chosen}: money and checklist",
                    "What it costs, when you earn it back, and what to do from permits to opening day.")
        if not state.get("chosen"):
            st.caption(f"You have not picked a site in step 2, so this uses {chosen or 'your first neighborhood'}.")
        if run_button("Build my launch checklist", disabled=not chosen):
            result = get_result("checklist", {**base, "neighborhood": chosen}, live)
            if result:
                state["checklist"] = result
                forget("check-")
        if state.get("checklist"):
            plan = state["checklist"]
            show_meta(plan, base)
            made_for = plan.get("meta", {}).get("inputs", {}).get("neighborhood")
            if made_for and made_for != chosen:
                again = "Build it again." if live else "The saved demo only has this one."
                st.warning(f"This checklist covers {made_for}. You selected {chosen}. {again}")
                state.pop("page_money", None)
            elif not state["money_open"]:
                money_panel()
            st.subheader("What to do, in order")
            headline(plan["summary"], 1)
            keys = [f"check-{s}-{i}" for s, sec in enumerate(plan["sections"]) for i in range(len(sec["items"]))]
            done = sum(bool(state.get(k)) for k in keys)
            st.progress(done / (len(keys) or 1), text=f"{done} of {len(keys)} done")
            before = state.get("quasong_done")
            if before is not None and done > before and keys:
                if done == len(keys):
                    say(state, "celebrate", "Every launch task is ticked. Time to open the doors! 🎉", toast=True)
                    st.balloons()
                elif done in (1, len(keys) // 2) or done > before + 1:
                    say(state, "celebrate", f"Nice! {done} of {len(keys)} launch tasks done.", toast=True)
                else:
                    say(state, "celebrate", f"{done} of {len(keys)} done. Keep going!")
            state["quasong_done"] = done
            for s_i, section in enumerate(plan["sections"]):
                n_done = sum(bool(state.get(f"check-{s_i}-{i}")) for i in range(len(section["items"])))
                with st.expander(f"{s_i + 1}. {section['stage']} · {n_done}/{len(section['items'])} done"):
                    for i_i, item in enumerate(section["items"]):
                        label = item["text"] + link(item.get("source", ""), "general guidance")
                        st.checkbox(label, key=f"check-{s_i}-{i_i}")

    # ------------------------------------------------------------------- 4 expand

    else:
        chosen = state.get("chosen") or (neighborhoods[0] if neighborhoods else "")
        step_header(4, "Expand to more sites",
                    f"Where to open next after {chosen}, and what to share across sites.")
        if run_button("Plan my next locations", disabled=not chosen):
            profile = customer_profile(state.get("customer"))
            result = get_result("expand", {**base, "neighborhood": chosen, "profile": profile}, live)
            if result:
                state["expand"] = result
                state.pop("quasong_top_expand", None)
        if state.get("expand"):
            exp = state["expand"]
            show_meta(exp, base)
            made_for = exp.get("meta", {}).get("inputs", {}).get("neighborhood")
            if made_for and made_for != chosen:
                action = "Run this step again." if live else f"Select {made_for} in step 2 or switch to Live research."
                st.warning(f"This expansion plan starts in {made_for}. You selected {chosen}. {action}")
                ranked = []
            else:
                weights = weight_controls()
                ranked = rank(exp["candidates"], weights)
            if ranked:
                announce_top("expand", ranked[0]["name"])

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
    if stage < len(STAGES) - 1 and not state.get(STEP_KEYS[stage]):
        st.caption("You can skip ahead, but the next step uses this step's result.")
    back, forward = st.columns([1, 1.25])
    if stage > 0 and back.button(f"← {STAGES[stage - 1]}"):
        state["stage"] -= 1
        st.rerun()
    if stage < len(STAGES) - 1:
        if forward.button(f"Next: {STAGES[stage + 1]} →", type="primary"):
            state["stage"] += 1
            st.rerun()

    stale_steps = [STAGES[i] for i, (kind, _) in enumerate(step_states()) if kind == "stale"]
    if stale_steps:
        say(state, "worried", f"Your inputs changed, so {len(stale_steps)} step"
            f"{'s are' if len(stale_steps) > 1 else ' is'} out of date: {', '.join(stale_steps)}.",
            toast=True, once="stale-steps")
    else:
        unsay(state, "stale-steps")
    draw_progress()
    state["activity_seen"] = state.get("activity_count", 0)  # shown once as "new" in the bell


if state["money_open"]:
    with st.container(key="investment-panel"):
        money_panel()

# --------------------------------------------- companion: Quasong, a floating chat bubble

render_companion(state, base, live=live and HAVE_KEYS)
