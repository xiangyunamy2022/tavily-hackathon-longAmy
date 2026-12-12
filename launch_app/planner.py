"""The engine: Claude researches with Tavily, then submits a structured result.

One function matters to the rest of the app:

    run_step(step, inputs, on_event=print) -> dict

`step` is "customer", "site", "checklist" or "expand". The returned dict follows RESULT_SCHEMAS[step]
plus a "meta" entry (inputs, model, the searches that were run, timestamp).

Try it from the repo root:
    uv run launch_app/planner.py site
"""

from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from anthropic import Anthropic
from tavily import TavilyClient

from scoring import CRITERIA

MODEL = os.getenv("LAUNCH_APP_MODEL", "claude-sonnet-5-5")
MAX_TURNS = 8  # research turns; the last one is reserved for submitting the result
MAX_PAGE_CHARS = 6000  # per extracted page, to keep requests small and fast
OFFICIAL_DOMAINS = ["seattle.gov", "kingcounty.gov", "wa.gov"]  # permit and zoning searches
_OFFICIAL_WORDS = ("permit", "zoning", "license", "licence", "code")


def _norm(url: str) -> str:
    """Compare URLs loosely: drop the fragment, trailing slash and http/https difference."""
    url = (url or "").strip().split("#")[0].rstrip("/")
    return url.split("://", 1)[-1].lower().removeprefix("www.")

# Use case -> what the owner is trying to achieve. Shown in the page and given to Claude.
USE_CASES = {
    "Community social café": (
        "Bring neighbors together in person instead of online. Value evidence of unmet need "
        "for places to gather: few community spaces, strong turnout at local events, "
        "reviews asking for room to sit and talk."
    ),
    "Bookstore café": "A quiet place to read, browse and linger over coffee.",
    "Quick coffee and breakfast": "Fast, high-volume morning service for commuters.",
    "Afternoon tea": "A sit-down afternoon destination built around tea and pastry.",
}

# ---------------------------------------------------------------- tools

RESEARCH_TOOLS = [
    {
        "name": "tavily_search",
        "description": (
            "Search the live web for current local facts: listings, rents, competitors, "
            "reviews, news, permits. Supports recency and domain filters."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Focused search query (keep concise)."},
                "time_range": {
                    "type": "string",
                    "enum": ["day", "week", "month", "year"],
                    "description": "Optional recency filter.",
                },
                "include_domains": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional domains to restrict to, e.g. official city sites.",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "tavily_extract",
        "description": "Read the content of specific URLs, e.g. a permit page or a review page.",
        "input_schema": {
            "type": "object",
            "properties": {
                "urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "URLs to read (max 5).",
                },
            },
            "required": ["urls"],
        },
    },
]

_SCORE = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "minimum": 1, "maximum": 5},
        "reason": {"type": "string", "description": "One plain sentence."},
        "source": {"type": "string", "description": "URL you retrieved that supports it, or ''."},
        "evidence": {"type": "boolean", "description": "False if you found no evidence."},
    },
    "required": ["score", "reason", "source", "evidence"],
}
_CANDIDATE = {
    "type": "object",
    "properties": {
        "name": {"type": "string", "description": "Neighborhood name."},
        "lat": {"type": "number", "description": "Approximate latitude of its centre, from your own knowledge. Only used to place a map pin."},
        "lon": {"type": "number", "description": "Approximate longitude of its centre."},
        "scores": {
            "type": "object",
            "properties": {c: _SCORE for c in CRITERIA},
            "required": list(CRITERIA),
        },
    },
    "required": ["name", "scores"],
}
_CITED = {
    "type": "object",
    "properties": {
        "text": {"type": "string"},
        "source": {"type": "string", "description": "URL you retrieved, or ''."},
    },
    "required": ["text", "source"],
}
_SUMMARY = {"type": "string", "description": "Three or four plain sentences for the owner."}

RESULT_SCHEMAS = {
    "site": {
        "type": "object",
        "properties": {
            "candidates": {"type": "array", "items": _CANDIDATE},
            "summary": _SUMMARY,
        },
        "required": ["candidates", "summary"],
    },
    "checklist": {
        "type": "object",
        "properties": {
            "sections": {
                "type": "array",
                "description": "One per stage, in the order given in the task.",
                "items": {
                    "type": "object",
                    "properties": {
                        "stage": {"type": "string"},
                        "items": {
                            "type": "array",
                            "items": _CITED,
                            "description": "Two to four actions, one sentence each.",
                        },
                    },
                    "required": ["stage", "items"],
                },
            },
            "budget": {
                "type": "object",
                "description": "What it costs to open and run, as cited lines. Never guess an amount.",
                "properties": {
                    "lines": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "label": {"type": "string", "description": "e.g. 'Build-out', 'Rent'."},
                                "kind": {"type": "string", "enum": ["one_time", "monthly"]},
                                "low": {"type": "number", "description": "US dollars, low end."},
                                "high": {"type": "number", "description": "US dollars, high end."},
                                "basis": {"type": "string", "description": "How the figure was derived, in a few words."},
                                "source": {"type": "string", "description": "URL you retrieved with the figure."},
                            },
                            "required": ["label", "kind", "low", "high", "basis", "source"],
                        },
                    },
                    "average_spend": {
                        "type": "number",
                        "description": "Typical spend per customer visit at a café, US dollars, from a page you retrieved. 0 if not found.",
                    },
                    "average_spend_source": {"type": "string"},
                },
                "required": ["lines", "average_spend", "average_spend_source"],
            },
            "summary": _SUMMARY,
        },
        "required": ["sections", "budget", "summary"],
    },
    "customer": {
        "type": "object",
        "properties": {
            "customers": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Two to four likely customer groups, one line each.",
            },
            "personas": {
                "type": "array",
                "description": (
                    "Three composite customer portraits. Each describes a group, never a "
                    "real individual: no personal names, usernames or account details."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string", "description": "e.g. 'The remote worker'."},
                        "who": {"type": "string", "description": "One sentence on this group."},
                        "wants": {"type": "string", "description": "What they want from a place like this."},
                        "gathers_now": {"type": "string", "description": "Where this group meets today, in person or online."},
                        "reach": {"type": "string", "description": "How the owner can reach them."},
                        "source": {"type": "string", "description": "URL you retrieved that supports it, or ''."},
                    },
                    "required": ["label", "who", "wants", "gathers_now", "reach", "source"],
                },
            },
            "community_signals": {
                "type": "array",
                "items": _CITED,
                "description": "Public community groups, events and forums that show where locals already meet.",
            },
            "traffic_drivers": {"type": "array", "items": _CITED},
            "competitor_gaps": {
                "type": "array",
                "items": _CITED,
                "description": "What nearby competitors lack, according to reviews.",
            },
            "concept_fit": {
                "type": "object",
                "properties": {
                    "score": {"type": "integer", "minimum": 1, "maximum": 5},
                    "reason": {"type": "string"},
                },
                "required": ["score", "reason"],
            },
            "suggested_concept": {
                "type": "string",
                "description": "The owner's concept if it fits, otherwise a better one.",
            },
            "suggested_use_case": {
                "type": "string",
                "enum": list(USE_CASES),
                "description": "Which of the listed use cases fits these customers best.",
            },
            "summary": _SUMMARY,
        },
        "required": [
            "customers",
            "personas",
            "community_signals",
            "traffic_drivers",
            "competitor_gaps",
            "concept_fit",
            "suggested_concept",
            "suggested_use_case",
            "summary",
        ],
    },
    "expand": {
        "type": "object",
        "properties": {
            "candidates": {"type": "array", "items": _CANDIDATE},
            "centralize": {
                "type": "array",
                "items": {"type": "string"},
                "description": "What to share across sites, one line each.",
            },
            "supplier_notes": {
                "type": "array",
                "items": _CITED,
                "description": "Current supplier or ingredient cost news.",
            },
            "summary": _SUMMARY,
        },
        "required": ["candidates", "centralize", "supplier_notes", "summary"],
    },
}

# -------------------------------------------------------------- prompts

SYSTEM = """Today is {today}. You are a research analyst helping someone start a local business.

Business: {business}
Use case: {concept}
What the owner wants it to achieve: {goal}
City: {city}
The owner's own priorities and constraints (respect these when scoring and advising):
{preferences}

Use tavily_search and tavily_extract to gather current evidence, then call submit_result once.

Rules:
- Every score and finding must rest on a page you retrieved. Put that page's URL in `source`.
  The owner will open that link, so the reason may only state facts that are on that one
  page, about the place being scored. Do not combine facts from several pages into one
  reason: pick the strongest page and say only what it says. Prefer a specific article or
  listing over a general overview page, and prefer pages you have read over search snippets.
- Never invent figures, addresses, business names or URLs.
- If you found no evidence for something, say so: for a score use 3 with evidence=false and
  source=''; for a finding, leave it out.
- For permits and zoning, restrict searches to official sites with
  include_domains={official_domains}.
- You have at most {turns} research turns, so issue several searches in one turn.
- Write for a first-time owner: plain words, one sentence per reason.

Scoring criteria, each from 1 (bad for the owner) to 5 (good for the owner):
{criteria}
"""

STEP_TASKS = {
    "customer": (
        "Stage 1, find the customers. For this use case in {city}, looking at these "
        "candidate neighborhoods: {neighborhoods}. Describe the likely customer groups, "
        "what draws people to these areas (offices, campuses, transit, events, community "
        "groups), and what existing cafés and gathering places are missing according to "
        "their reviews. For what draws people, prefer city, transit agency, university and "
        "neighborhood-association pages or local news over apartment-marketing blogs and "
        "Wikipedia. Make it personal: write three composite customer portraits "
        "(personas). Ground them in public, community-level sources such as neighborhood "
        "associations, community-group and event listings, local news and public "
        "neighborhood forums. Describe groups only: never record any individual's name, "
        "username, post or personal details, and do not look up individual people. Then "
        "judge how well the owner's use case fits these customers, and suggest a better "
        "one only if the evidence points elsewhere."
    ),
    "site": (
        "Stage 2, find a site. The customers the owner wants to reach:\n{profile}\n\n"
        "Score each of these candidate neighborhoods on all four criteria: {neighborhoods}. "
        "In the summary, say what separates the neighborhoods; do not name a winner, "
        "because the app ranks them with the owner's own weights."
    ),
    "checklist": (
        "Stage 3, the launch checklist for opening in {neighborhood}. Give one section for "
        "each of these stages, in this order: Licenses and permits; Space and menu; "
        "Suppliers and equipment; Budget and funding; Hiring and training; Opening and "
        "community launch. Each item is one concrete action. Research the local specifics "
        "(official permit pages, local suppliers, typical local costs, community groups and "
        "events to partner with) and cite them. An item of general advice that rests on no "
        "page you retrieved is allowed, with source ''. Shape Space and menu and the "
        "community launch around what the owner wants the place to achieve."
        "\n\nAlso fill `budget`, so the owner can see how much to invest and how long it "
        "takes to earn it back. One-time lines: build-out, equipment, permits and fees, "
        "opening stock, lease deposit. Monthly lines: rent (a space of about 1,200 square "
        "feet at the rents listed in {neighborhood}), staff, utilities and other fixed "
        "expenses only. Exclude recurring ingredients, food, packaging and other costs "
        "of goods sold because the app deducts those as a percentage of sales. Give "
        "each line a low and a high dollar amount from a page you retrieved: local listings "
        "for rent, official pages for fees, published café or coffee-shop start-up cost "
        "guides for build-out, equipment and staffing. Say in `basis` how you got the "
        "figure. Leave out any line you found no figure for. Also find a typical spend per "
        "customer visit at a café. Spend about two of your research turns on the budget."
    ),
    "expand": (
        "Stage 4, expand to more sites. The first site is in {neighborhood}. What worked "
        "there:\n{profile}\n\nPick three other neighborhoods in {city} that resemble it and "
        "may have thinner competition (not any of: {neighborhoods}), and score each on all "
        "four criteria; start each demand reason with why it resembles the first site. "
        "Advise what to share across sites, such as central production and "
        "pooled ordering. Add current cost news for this business's main supplies."
    ),
}

# ---------------------------------------------------------------- loop


def _run_tool(tavily: TavilyClient, name: str, args: dict, seen: set[str]) -> dict:
    """Call Tavily and keep only what Claude needs, so requests stay small.

    Every URL Tavily returns is added to `seen`; only those may be cited.
    """
    if name == "tavily_search":
        kwargs: dict = {"query": args["query"], "search_depth": "advanced", "max_results": 5, "timeout": 30}
        for key in ("time_range", "include_domains"):
            if args.get(key):
                kwargs[key] = args[key]
        if "include_domains" not in kwargs and any(
            w in args["query"].lower() for w in _OFFICIAL_WORDS
        ):
            kwargs["include_domains"] = OFFICIAL_DOMAINS
        found = tavily.search(**kwargs)
        results = [
            {"title": r.get("title"), "url": r.get("url"), "content": r.get("content")}
            for r in found.get("results", [])
        ]
    elif name == "tavily_extract":
        urls = args["urls"]
        urls = [urls] if isinstance(urls, str) else urls[:5]
        found = tavily.extract(urls=urls, timeout=30)  # a slow page fails fast, as a tool error
        results = [
            {"url": r.get("url"), "content": (r.get("raw_content") or "")[:MAX_PAGE_CHARS]}
            for r in found.get("results", [])
        ]
    else:
        return {"error": f"Unknown tool: {name}"}
    seen.update(_norm(r["url"]) for r in results if r.get("url"))
    output: dict = {"results": results}
    if name == "tavily_extract":
        output["failed"] = [f.get("url") for f in found.get("failed_results", [])]
    return output


def _clean(step: str, result: dict, seen: set[str] | None = None) -> dict:
    """Fill gaps so the page never crashes, and drop sources Tavily never returned.

    With `seen` given, any source not among the URLs Tavily returned is removed, and the
    score it backed becomes "no evidence found" (3). A score without evidence is always 3.
    """

    def real(url: str) -> str:
        return url if url and (seen is None or _norm(url) in seen) else ""

    for key, spec in RESULT_SCHEMAS[step]["properties"].items():
        result.setdefault(key, [] if spec["type"] == "array" else "")
    for cand in result.get("candidates", []):
        for key in ("lat", "lon"):  # map pins are optional
            if not isinstance(cand.get(key), (int, float)):
                cand[key] = None
        scores = cand.setdefault("scores", {})
        for c in CRITERIA:
            s = scores.setdefault(c, {})
            if not isinstance(s.get("score"), int):
                s.update(score=3, evidence=False)
            s.setdefault("reason", "No evidence found.")
            s["source"] = real(s.get("source", ""))
            s["evidence"] = bool(s.get("evidence", True) and s["source"])
            s["score"] = max(1, min(5, s["score"])) if s["evidence"] else 3
            s["source"] = s["source"] if s["evidence"] else ""
            if not s["evidence"] and not s["reason"].startswith("No evidence"):
                s["reason"] = f"No evidence found. {s['reason']}"
    def check_sources(node) -> None:  # every other `source`, at any depth (personas, sections…)
        if isinstance(node, dict):
            if isinstance(node.get("source"), str):
                node["source"] = real(node["source"])
            for value in node.values():
                check_sources(value)
        elif isinstance(node, list):
            for value in node:
                check_sources(value)

    if step == "checklist":
        budget = result.get("budget")
        if isinstance(budget, str):  # the model sometimes sends the nested object as JSON text
            try:
                budget = json.loads(budget)
            except ValueError:
                budget = {}
        if not isinstance(budget, dict):
            budget = {}
        if isinstance(budget.get("lines"), str):
            try:
                budget["lines"] = json.loads(budget["lines"])
            except ValueError:
                budget["lines"] = []
        budget["lines"] = [line for line in budget.get("lines") or [] if isinstance(line, dict)]
        budget["lines"] = [
            line for line in budget.get("lines", [])
            if isinstance(line.get("low"), (int, float)) and isinstance(line.get("high"), (int, float))
            and line.get("kind") in ("one_time", "monthly")
        ]
        if not isinstance(budget.get("average_spend"), (int, float)):
            budget["average_spend"] = 0
        result["budget"] = budget
    check_sources(result)
    if step == "checklist":  # an amount only counts if its source is a page Tavily returned
        budget = result["budget"]
        lines = []
        for line in budget["lines"]:
            if not line.get("source"):
                continue
            low, high = max(0, line["low"]), max(0, line["high"])
            line["low"], line["high"] = min(low, high), max(low, high)
            lines.append(line)
        budget["lines"] = lines
        budget["average_spend_source"] = real(budget.get("average_spend_source") or "")
        if not budget["average_spend_source"]:
            budget["average_spend"] = 0
    if step == "customer" and not isinstance(result["concept_fit"], dict):
        result["concept_fit"] = {"score": 3, "reason": "No evidence found."}
    return result


def run_step(step: str, inputs: dict, on_event: Callable[[str], None] | None = None) -> dict:
    """Research one step and return its structured result.

    inputs: business, concept, city, neighborhoods (list), and for steps 2 and 3
    neighborhood (str); step 3 also takes profile (str).
    """
    if step not in STEP_TASKS:
        raise ValueError(f"Unknown step: {step}")
    say = on_event or (lambda _msg: None)
    client, tavily = Anthropic(), TavilyClient()

    fields = {
        "business": inputs["business"],
        "concept": inputs["concept"],
        "goal": USE_CASES.get(inputs["concept"], "Not stated."),
        "city": inputs["city"],
        "neighborhoods": ", ".join(inputs.get("neighborhoods", [])),
        "neighborhood": inputs.get("neighborhood", ""),
        "profile": inputs.get("profile") or "(no profile yet; infer from the concept)",
        "preferences": inputs.get("preferences") or "None given.",
    }
    system = SYSTEM.format(
        today=time.strftime("%Y-%m-%d"),
        turns=MAX_TURNS - 1,
        official_domains=json.dumps(OFFICIAL_DOMAINS),
        criteria="\n".join(f"- {name}: {desc}" for name, desc in CRITERIA.items()),
        **fields,
    )
    submit = {
        "name": "submit_result",
        "description": "Submit the final result. Call exactly once, when research is done.",
        "input_schema": RESULT_SCHEMAS[step],
    }
    messages: list = [{"role": "user", "content": STEP_TASKS[step].format(**fields)}]
    log: list = []
    seen: set[str] = set()  # every URL Tavily returned; the only ones that may be cited
    retried = False  # one chance to resubmit an incomplete result

    for turn in range(MAX_TURNS):
        last = turn == MAX_TURNS - 1
        if last and turn > 0:
            # Forced tool_choice ("tool"/"any") returns a 400 on Claude Sonnet 5.5, so on the
            # last turn offer only submit_result and say so in the (not yet sent) user turn.
            nudge = "Research time is up. Call submit_result now with what you have found."
            content = messages[-1]["content"]
            messages[-1]["content"] = (
                content + [{"type": "text", "text": nudge}]
                if isinstance(content, list)
                else f"{content}\n\n{nudge}"
            )
        response = client.messages.create(
            model=MODEL,
            max_tokens=16000,  # the checklist with its budget is long; 8000 cut it off
            system=system,
            messages=messages,
            tools=[submit] if last else RESEARCH_TOOLS + [submit],
        )
        messages.append({"role": "assistant", "content": response.content})
        tool_uses = [b for b in response.content if b.type == "tool_use"]
        resubmit = False

        for block in tool_uses:
            if block.name == "submit_result":
                missing = [k for k in RESULT_SCHEMAS[step]["required"] if k not in block.input]
                if missing and not retried and not last:  # cut off or incomplete: ask once more
                    retried = resubmit = True
                    messages.append({"role": "user", "content": [
                        {"type": "tool_result", "tool_use_id": b.id, "is_error": True,
                         "content": (f"Missing required fields: {', '.join(missing)}. Call "
                                     "submit_result again with every field, keeping it concise.")
                         if b.id == block.id else "Skipped: resubmit the result first."}
                        for b in tool_uses
                    ]})
                    break
                result = _clean(step, dict(block.input), seen)
                result["meta"] = {
                    "step": step,
                    "inputs": inputs,
                    "model": MODEL,
                    "searches": log,
                    "generated_at": time.strftime("%Y-%m-%d %H:%M"),
                }
                return result
        if resubmit:  # asked Claude to send the full result again
            continue

        if not tool_uses:  # Claude answered in prose; ask for the structured result
            messages.append({"role": "user", "content": "Now call submit_result."})
            continue

        for block in tool_uses:  # progress messages stay on the main thread (Streamlit needs that)
            detail = block.input.get("query") or ", ".join(block.input.get("urls", []))
            say(f"{block.name.replace('tavily_', '')}: {detail}")
            log.append({"tool": block.name, "input": block.input})

        def call(block) -> tuple[dict, set[str], bool]:
            found: set[str] = set()
            try:
                return _run_tool(tavily, block.name, block.input, found), found, False
            except Exception as exc:  # one failed search should not end the run
                return {"error": str(exc)}, found, True

        with ThreadPoolExecutor(max_workers=8) as pool:  # Claude's searches run in parallel
            outcomes = list(pool.map(call, tool_uses))
        tool_results = []
        for block, (output, found, failed) in zip(tool_uses, outcomes):
            seen.update(found)
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(output),
                    "is_error": failed,
                }
            )
        messages.append({"role": "user", "content": tool_results})

    raise RuntimeError("Claude did not submit a result. Try again.")


DEMO_INPUTS = {
    "business": "Café and bakery",
    "concept": "Community social café",
    "city": "Seattle, WA",
    "neighborhoods": ["Capitol Hill", "Ballard", "Columbia City"],
    "neighborhood": "Capitol Hill",
}

def profile_text(customer: dict) -> str:
    """Condense a `customer` result into the profile that `site` and `expand` build on."""
    customer = customer or {}
    fit = customer.get("concept_fit") or {}
    lines = [
        customer.get("summary", ""),
        *(f"Customer: {c}" for c in customer.get("customers", [])),
        *(
            f"{p.get('label', '')}: {p.get('who', '')} Wants: {p.get('wants', '')}"
            for p in customer.get("personas", [])
        ),
        *(f"Gap competitors leave: {g.get('text', '')}" for g in customer.get("competitor_gaps", [])),
        f"Best concept: {customer.get('suggested_concept', '')} (fit {fit.get('score', '?')}/5)",
    ]
    return "\n".join(line for line in lines if line.strip())


if __name__ == "__main__":
    # uv run launch_app/planner.py [customer|site|checklist|expand|all] [--no-save]
    # Each result is saved to launch_app/cache/<step>.json, the page's demo backup.
    # `all` chains the steps: the customer profile feeds site and expand, the top site feeds the rest.
    from pathlib import Path

    from dotenv import load_dotenv

    from scoring import rank

    here = Path(__file__).resolve().parent
    load_dotenv(here.parent / ".env")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    save = "--no-save" not in sys.argv  # saved by default: cache/ is the demo backup
    which = args[0] if args else "customer"
    steps = list(STEP_TASKS) if which == "all" else [which]  # picks up new steps automatically

    inputs = dict(DEMO_INPUTS)
    for step in steps:
        started = time.time()
        result = run_step(step, inputs, on_event=print)
        print(json.dumps(result, indent=2))
        missing = sum(
            not s["evidence"] for c in result.get("candidates", []) for s in c["scores"].values()
        )
        print(f"\n[{step}] {time.time() - started:.0f}s, {len(result['meta']['searches'])} "
              f"Tavily calls, {missing} scores with no evidence\n", flush=True)
        if save:
            (here / "cache").mkdir(exist_ok=True)
            (here / "cache" / f"{step}.json").write_text(json.dumps(result, indent=2))
        if step == "site" and result["candidates"]:  # carry the top site forward
            inputs["neighborhood"] = rank(result["candidates"])[0]["name"]
        if step == "customer":
            inputs["profile"] = profile_text(result)
