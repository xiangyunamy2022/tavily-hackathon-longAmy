"""The engine: Claude researches with Tavily, then submits a structured result.

One function matters to the rest of the app:

    run_step(step, inputs, on_event=print) -> dict

`step` is "site", "customer" or "expand". The returned dict follows RESULT_SCHEMAS[step]
plus a "meta" entry (inputs, model, the searches that were run, timestamp).

Try it from the repo root:
    uv run launch_app/planner.py site
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Callable

from anthropic import Anthropic
from tavily import TavilyClient

from scoring import CRITERIA

MODEL = os.getenv("LAUNCH_APP_MODEL", "claude-sonnet-5-5")
MAX_TURNS = 6  # research turns; the last one is reserved for submitting the result
MAX_PAGE_CHARS = 6000  # per extracted page, to keep requests small and fast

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
            "permits": {
                "type": "array",
                "items": _CITED,
                "description": "Licenses and permits this business needs, one per item.",
            },
            "summary": _SUMMARY,
        },
        "required": ["candidates", "permits", "summary"],
    },
    "customer": {
        "type": "object",
        "properties": {
            "customers": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Two to four likely customer groups, one line each.",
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
            "summary": _SUMMARY,
        },
        "required": [
            "customers",
            "traffic_drivers",
            "competitor_gaps",
            "concept_fit",
            "suggested_concept",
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
Concept: {concept}
City: {city}

Use tavily_search and tavily_extract to gather current evidence, then call submit_result once.

Rules:
- Every score and finding must rest on a page you retrieved. Put that page's URL in `source`.
- Never invent figures, addresses, business names or URLs.
- If you found no evidence for something, say so: for a score use 3 with evidence=false and
  source=''; for a finding, leave it out.
- For permits and zoning, restrict searches to the official city, county and state sites
  with include_domains.
- You have at most {turns} research turns, so issue several searches in one turn.
- Write for a first-time owner: plain words, one sentence per reason.

Scoring criteria, each from 1 (bad for the owner) to 5 (good for the owner):
{criteria}
"""

STEP_TASKS = {
    "site": (
        "Step 1, find a site. Score each of these candidate neighborhoods on all four "
        "criteria: {neighborhoods}. Also list the licenses and permits this business needs "
        "to open in {city}. In the summary, say what separates the neighborhoods; do not "
        "name a winner, because the app ranks them with the owner's own weights."
    ),
    "customer": (
        "Step 2, find the customer profile for {neighborhood}. Describe the likely customer "
        "groups, what draws people to the area (offices, campuses, transit, events), and "
        "what nearby competitors are missing according to their reviews. Then judge how "
        "well the owner's concept fits, and suggest a better one only if the evidence "
        "points elsewhere."
    ),
    "expand": (
        "Step 3, expand to more sites. The first site is in {neighborhood}. What worked "
        "there:\n{profile}\n\nPick three other neighborhoods in {city} that resemble it and "
        "may have thinner competition (not any of: {neighborhoods}), and score each on all "
        "four criteria. Advise what to share across sites, such as central production and "
        "pooled ordering. Add current cost news for this business's main supplies."
    ),
}

# ---------------------------------------------------------------- loop


def _run_tool(tavily: TavilyClient, name: str, args: dict) -> dict:
    """Call Tavily and keep only what Claude needs, so requests stay small."""
    if name == "tavily_search":
        kwargs: dict = {"query": args["query"], "search_depth": "advanced", "max_results": 5}
        for key in ("time_range", "include_domains"):
            if args.get(key):
                kwargs[key] = args[key]
        found = tavily.search(**kwargs)
        return {
            "results": [
                {"title": r.get("title"), "url": r.get("url"), "content": r.get("content")}
                for r in found.get("results", [])
            ]
        }
    if name == "tavily_extract":
        urls = args["urls"]
        urls = [urls] if isinstance(urls, str) else urls[:5]
        found = tavily.extract(urls=urls)
        return {
            "results": [
                {"url": r.get("url"), "content": (r.get("raw_content") or "")[:MAX_PAGE_CHARS]}
                for r in found.get("results", [])
            ],
            "failed": [f.get("url") for f in found.get("failed_results", [])],
        }
    return {"error": f"Unknown tool: {name}"}


def _clean(step: str, result: dict) -> dict:
    """Fill gaps so the page never crashes on a missing field."""
    for key, spec in RESULT_SCHEMAS[step]["properties"].items():
        result.setdefault(key, [] if spec["type"] == "array" else "")
    for cand in result.get("candidates", []):
        scores = cand.setdefault("scores", {})
        for c in CRITERIA:
            s = scores.setdefault(c, {})
            if not isinstance(s.get("score"), int):
                s.update(score=3, evidence=False)
            s["score"] = max(1, min(5, s["score"]))
            s.setdefault("reason", "No evidence found.")
            s.setdefault("source", "")
            s.setdefault("evidence", bool(s["source"]))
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
        "city": inputs["city"],
        "neighborhoods": ", ".join(inputs.get("neighborhoods", [])),
        "neighborhood": inputs.get("neighborhood", ""),
        "profile": inputs.get("profile") or "(no profile yet; infer from the concept)",
    }
    system = SYSTEM.format(
        today=time.strftime("%Y-%m-%d"),
        turns=MAX_TURNS - 1,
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

    for turn in range(MAX_TURNS):
        last = turn == MAX_TURNS - 1
        response = client.messages.create(
            model=MODEL,
            max_tokens=8000,
            system=system,
            messages=messages,
            tools=[submit] if last else RESEARCH_TOOLS + [submit],
            **({"tool_choice": {"type": "tool", "name": "submit_result"}} if last else {}),
        )
        messages.append({"role": "assistant", "content": response.content})
        tool_uses = [b for b in response.content if b.type == "tool_use"]

        for block in tool_uses:
            if block.name == "submit_result":
                result = _clean(step, dict(block.input))
                result["meta"] = {
                    "step": step,
                    "inputs": inputs,
                    "model": MODEL,
                    "searches": log,
                    "generated_at": time.strftime("%Y-%m-%d %H:%M"),
                }
                return result

        if not tool_uses:  # Claude answered in prose; ask for the structured result
            messages.append({"role": "user", "content": "Now call submit_result."})
            continue

        tool_results = []
        for block in tool_uses:
            detail = block.input.get("query") or ", ".join(block.input.get("urls", []))
            say(f"{block.name.replace('tavily_', '')}: {detail}")
            log.append({"tool": block.name, "input": block.input})
            try:
                output, failed = _run_tool(tavily, block.name, block.input), False
            except Exception as exc:  # one failed search should not end the run
                output, failed = {"error": str(exc)}, True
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
    "concept": "Bookstore café",
    "city": "Seattle, WA",
    "neighborhoods": ["Capitol Hill", "Ballard", "Columbia City"],
    "neighborhood": "Capitol Hill",
}

if __name__ == "__main__":
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    which = sys.argv[1] if len(sys.argv) > 1 else "site"
    print(json.dumps(run_step(which, DEMO_INPUTS, on_event=print), indent=2))
