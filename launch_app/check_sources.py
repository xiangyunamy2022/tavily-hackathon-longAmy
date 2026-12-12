"""Check that every cited page supports its claim: Tavily reads the page, Claude judges.

    uv run launch_app/check_sources.py              # all saved results in launch_app/cache/
    uv run launch_app/check_sources.py site expand  # only these steps
    uv run launch_app/check_sources.py --dir /some/other/cache

Prints one line per claim (supported / partly / not_supported / unreadable) and a support
rate per step. Exits with status 1 if any claim is not supported by its page.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv
from tavily import TavilyClient

from planner import MODEL, STEP_TASKS

HERE = Path(__file__).resolve().parent
VERDICTS = ["supported", "partly", "not_supported", "unreadable"]
JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "verdict": {"type": "string", "enum": VERDICTS},
                    "why": {"type": "string"},
                },
                "required": ["id", "verdict", "why"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["verdicts"],
    "additionalProperties": False,
}
JUDGE_PROMPT = """For each claim below, decide whether the passages from its cited page support it.
- supported: the page states the claim's facts (paraphrase is fine).
- partly: the page supports part of it, or the claim is stronger or more specific than the page.
- not_supported: the page is about something else, or contradicts the claim.
- unreadable: there are no passages (the page could not be read), so you cannot judge.
Judge only from the passages, not from what you know. Give a short reason for each.

{items}"""


def claims(node, where: str = ""):
    """Yield (where, claim, url) for every item that cites a source, at any depth."""
    if isinstance(node, dict):
        url = node.get("source")
        if isinstance(url, str) and url:
            text = node.get("reason") or node.get("text") or " ".join(
                str(node.get(k, "")) for k in ("label", "who", "wants", "gathers_now")
            )
            yield where, text.strip(), url
        for key, value in node.items():
            if key != "meta":
                yield from claims(value, f"{where}.{key}" if where else key)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            label = value.get("name") or value.get("stage") if isinstance(value, dict) else None
            yield from claims(value, f"{where}[{label or i}]")


def read_page(tavily: TavilyClient, url: str, claim: str, budget: int = 4000) -> str:
    """The paragraphs of `url` that share the most words with `claim`, or '' if unreadable.

    Reads the whole page with advanced extraction (basic depth misses the article body on
    some news and listing sites), then keeps the best-matching paragraphs locally.
    """
    try:
        found = tavily.extract(urls=[url], extract_depth="advanced", timeout=40)
    except Exception:
        return ""
    results = found.get("results", [])
    text = (results[0].get("raw_content") or "") if results else ""
    words = {w.strip(".,;:()'\"$").lower() for w in claim.split() if len(w) > 3}
    paragraphs = [p.strip() for p in text.split("\n") if len(p.strip()) > 40]
    ranked = sorted(
        paragraphs,
        key=lambda p: len(words & {w.strip(".,;:()'\"$").lower() for w in p.split()}),
        reverse=True,
    )
    picked, used = [], 0
    for p in ranked:
        if used + len(p) > budget:
            continue
        picked.append(p)
        used += len(p)
    return "\n".join(picked)


def judge(client: Anthropic, items: list[dict]) -> dict[int, dict]:
    listing = "\n\n".join(
        f"[{it['id']}] CLAIM: {it['claim']}\nPAGE: {it['url']}\nPASSAGES: {it['page'] or '(none)'}"
        for it in items
    )
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": JUDGE_SCHEMA}},
        messages=[{"role": "user", "content": JUDGE_PROMPT.format(items=listing)}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined to judge this batch.")
    text = next(b.text for b in response.content if b.type == "text")
    return {v["id"]: v for v in json.loads(text)["verdicts"]}


def main() -> int:
    args = sys.argv[1:]
    folder = Path(args[args.index("--dir") + 1]) if "--dir" in args else HERE / "cache"
    steps = [a for a in args if a in STEP_TASKS] or list(STEP_TASKS)
    load_dotenv(HERE.parent / ".env")
    tavily, client = TavilyClient(), Anthropic()

    totals = {v: 0 for v in VERDICTS}
    for step in steps:
        path = folder / f"{step}.json"
        if not path.exists():
            print(f"[{step}] no saved result in {folder}")
            continue
        items = [
            {"id": i, "where": w, "claim": c, "url": u}
            for i, (w, c, u) in enumerate(claims(json.loads(path.read_text())))
        ]
        with ThreadPoolExecutor(max_workers=8) as pool:
            pages = pool.map(lambda it: read_page(tavily, it["url"], it["claim"]), items)
        for it, page in zip(items, pages):
            it["page"] = page
        readable_items = [it for it in items if it["page"]]  # an empty page can't be judged
        verdicts = judge(client, readable_items) if readable_items else {}
        for it in items:
            if not it["page"]:
                verdicts[it["id"]] = {"verdict": "unreadable", "why": "Tavily could not read the page."}

        counts = {v: 0 for v in VERDICTS}
        print(f"\n[{step}] {len(items)} cited claims")
        for it in items:
            v = verdicts.get(it["id"], {"verdict": "unreadable", "why": "no verdict returned"})
            counts[v["verdict"]] += 1
            mark = {"supported": "ok ", "partly": "~  ", "not_supported": "XX ", "unreadable": "?  "}
            print(f"  {mark[v['verdict']]}{it['where']}: {v['why']}")
            if v["verdict"] == "not_supported":
                print(f"       claim: {it['claim']}\n       page:  {it['url']}")
        readable = len(items) - counts["unreadable"]
        rate = counts["supported"] / readable if readable else 0
        print(f"  => {counts} · supported {rate:.0%} of readable pages")
        for v in VERDICTS:
            totals[v] += counts[v]

    readable = sum(totals.values()) - totals["unreadable"]
    print(f"\nOVERALL {totals} · supported {totals['supported'] / max(readable, 1):.0%} of readable, "
          f"supported or partly {(totals['supported'] + totals['partly']) / max(readable, 1):.0%}")
    return 1 if totals["not_supported"] else 0


if __name__ == "__main__":
    sys.exit(main())
