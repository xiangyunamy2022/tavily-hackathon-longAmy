"""Quasong, the singing croissant (croissant + song): ask anything about your site and get a live, cited answer.

Claude answers in chat and uses the same Tavily tools as the engine (search and extract)
whenever a question needs fresh facts. It also sees a snapshot of what the four steps
found, so "why did Ballard win?" and "anything new near my site this week?" both work.

    from companion import quasong_status_slot, render_companion, say
    quasong_status_slot(state)          # near the top: Quasong's face and speech bubble
    say(state, "searching", "Looking up rents…", toast=True)  # face, bubble text, notification
    render_companion(state, base, live=True)  # at the very end: the bubble and chat window

Statuses (each has its own face and animation): idle, thinking, searching, celebrate,
worried, error, sleepy.

Try it without the page (from the repo root):
    uv run launch_app/companion.py "What's opening in Ballard this month?"
"""

from __future__ import annotations

import base64
import html
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from anthropic import Anthropic
from tavily import TavilyClient

from planner import MODEL, OFFICIAL_DOMAINS, RESEARCH_TOOLS, _OFFICIAL_WORDS, _norm
from scoring import CRITERIA, DEFAULT_WEIGHTS, rank

MAX_TURNS = 5  # research turns per question; the last one must answer
# Chat is tuned for speed: Tavily's "fast" depth returns short snippets reranked for the query,
# and page reads return only the chunks relevant to the question, not whole pages.
SEARCH_DEPTH = "fast"
CHUNKS = 3  # snippets per source, max 500 characters each
TAVILY_TIMEOUT = 15  # seconds; a slow page comes back as a tool error instead of stalling chat
# Same tools as the engine; inputs stream as they are generated (validated before use).
CHAT_TOOLS = [{**tool, "eager_input_streaming": True} for tool in RESEARCH_TOOLS]
RESULTS_CHARS = 16000  # cap on the step results passed to Claude
SCREEN_CHARS = 6000  # cap on the on-screen view
STEP_KEYS = ["customer", "site", "checklist", "expand"]

MOODS = {
    "☕ Cheerful barista": "Warm and upbeat. One gentle pastry or coffee pun per answer, at most.",
    "🔥 Brutally honest": (
        "A friendly roast. Lead with the weakest point in the owner's plan or the evidence, "
        "then what to do about it. Never mean, never vague."
    ),
    "🕵️ Noir detective": (
        "Narrate like a 1940s gumshoe working the Seattle café beat, in short punchy lines. "
        "The facts and links stay exact."
    ),
    "🎤 Sing it": (
        "You are a singing croissant, so sing: answer as a short catchy verse in rhyming "
        "couplets (4 to 8 lines), then one plain line that sums it up. The facts and links stay exact."
    ),
    "🏴‍☠️ Pirate": "Talk like a cheerful pirate. The facts and links stay exact.",
}

# Frozen: the per-question context (screen, step results, mood, time) goes in the user turn
# instead, so the conversation stays append-only and earlier thinking blocks stay valid.
SYSTEM = """You are Quasong 🥐♪, a cheerful singing croissant and the sidekick inside "Third Place", \
an app that helps someone open a neighborhood café and bakery that brings people together in person.

The owner asks about their plan and their site while they use the app. You can see the app:
- <on_screen> is what the owner is looking at right now: the open step, their slider weights and \
the ranking those weights produce, the site they picked, the customer groups they ticked, \
checklist progress, and the numbers in the money panel. "This", "here", "it", "the top one", \
"my numbers" refer to what is on screen. Trust it over older messages; it is resent whenever it changes.
- <step_results> holds everything the app's research steps found, with sources.
- <mood> sets your voice.

Getting real data:
- Questions about the plan itself ("why is Ballard first?", "is my payback realistic?") are \
answered from on_screen and step_results; quote the actual numbers.
- For anything current (news, openings, closures, events, rents, listings, permits, prices, \
foot traffic), search with tavily_search first, using time_range "week" or "month" for news and \
events, and read a page with tavily_extract when the snippet lacks the figure. Never guess a \
current fact. Prefer pages with concrete numbers and dates.
- Cite every web fact inline as a markdown link to a URL a tool returned, e.g. \
[Seattle Times](https://...), with its date when known: "(Nov 25)". Never invent a URL. If \
you found nothing recent, say so plainly.

Format, for a busy owner reading in a small chat window:
- First line: **Short answer:** one plain sentence that answers the question.
- Then the easiest shape for the content:
  - comparing places or options: a small markdown table, at most 4 columns, short cells;
  - steps to take: a numbered list;
  - facts: bullets that start with an emoji and put the key figure in bold, e.g. \
"💰 **$32 per sq ft a year** for retail on Ballard Ave ([LoopNet](https://...), Dec 3)".
- Translate numbers into everyday terms: "$32 per sq ft a year is about **$3,200 a month** for \
1,200 sq ft". Plain words, no jargon; explain any term the owner may not know.
- Last line: 👉 **Next:** one concrete thing to do or ask next.
- Under 180 words unless asked for more. No headings.

Personas and customers are groups, never real individuals; never look up or name private \
people. Stay on the owner's café plan and local business questions; for anything else, steer \
back with a joke.
"""

STAGES = ["1. Find customers", "2. Find a site", "3. Money and launch checklist", "4. Expand to more sites"]


# ---------------------------------------------------------------- engine


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "…(cut)"


def results_snapshot(state, base: dict) -> str:
    """Everything the research steps found, as compact JSON."""
    data: dict = {}
    for key in STEP_KEYS:
        result = state.get(key)
        if result:
            meta = result.get("meta", {})
            data[key] = {k: v for k, v in result.items() if k != "meta"}
            data[key]["researched_at"] = meta.get("generated_at", "unknown")
            data[key]["researched_for"] = meta.get("inputs", {})
    if not data:
        return "No step has been run yet."
    return _clip(json.dumps(data, ensure_ascii=False, separators=(",", ":")), RESULTS_CHARS)


def _ranking(candidates: list[dict], weights: dict) -> list[dict]:
    return [
        {"rank": i, "name": c["name"], "weighted_score": round(c["total"], 2),
         **{k: v["score"] for k, v in c["scores"].items()}}
        for i, c in enumerate(rank(candidates, weights), start=1)
    ]


def screen_snapshot(state, base: dict) -> str:
    """What the owner sees right now: the open step and every choice they made on the page."""
    stage = state.get("stage", 0)
    weights = {c: state.get(f"w_{c}", DEFAULT_WEIGHTS[c]) for c in CRITERIA}
    total = sum(weights.values()) or 1
    view: dict = {
        "open_step": STAGES[stage] if 0 <= stage < len(STAGES) else stage,
        "owner_inputs": base,
        "first_site_picked": state.get("chosen") or "not picked yet",
        "slider_weights_percent": {c: round(100 * w / total) for c, w in weights.items()},
        "steps_done": [k for k in STEP_KEYS if state.get(k)],
    }
    personas = (state.get("customer") or {}).get("personas", [])
    if personas:
        view["customer_groups_ticked"] = [
            p.get("label") for i, p in enumerate(personas) if state.get(f"persona-{i}", True)
        ]
    if state.get("site"):
        view["site_ranking_with_current_weights"] = _ranking(state["site"]["candidates"], weights)
    if state.get("expand"):
        view["next_site_ranking_with_current_weights"] = _ranking(state["expand"]["candidates"], weights)
    if state.get("checklist"):
        sections = state["checklist"].get("sections", [])
        done, todo = [], []
        for s_i, sec in enumerate(sections):
            for i_i, item in enumerate(sec.get("items", [])):
                (done if state.get(f"check-{s_i}-{i_i}") else todo).append(f"{sec.get('stage')}: {item.get('text')}")
        view["checklist_progress"] = {"done": len(done), "total": len(done) + len(todo),
                                      "ticked": done, "next_up": todo[:5]}
    if state.get("page_money"):
        view["money_panel"] = state["page_money"]
    return _clip(json.dumps(view, ensure_ascii=False, separators=(",", ":"), default=str), SCREEN_CHARS)


def _valid(name: str, args) -> bool:
    """Tool inputs stream in as they are generated, so check them before calling Tavily."""
    if not isinstance(args, dict):
        return False
    if name == "tavily_search":
        return isinstance(args.get("query"), str) and bool(args["query"].strip())
    if name == "tavily_extract":
        urls = args.get("urls")
        return isinstance(urls, str) or (isinstance(urls, list) and bool(urls) and all(isinstance(u, str) for u in urls))
    return False


def _chat_tool(tavily: TavilyClient, name: str, args: dict, question: str, seen: set[str]) -> dict:
    """Call Tavily for chat: fast search, and page reads trimmed to what the question needs.
    Every URL Tavily returns goes into `seen`; only those count as receipts."""
    if name == "tavily_search":
        kwargs: dict = {"query": args["query"], "search_depth": SEARCH_DEPTH, "max_results": 5,
                        "chunks_per_source": CHUNKS, "timeout": TAVILY_TIMEOUT}
        for key in ("time_range", "include_domains"):
            if args.get(key):
                kwargs[key] = args[key]
        if "include_domains" not in kwargs and any(w in args["query"].lower() for w in _OFFICIAL_WORDS):
            kwargs["include_domains"] = OFFICIAL_DOMAINS  # permits and zoning: official sites only
        found = tavily.search(**kwargs)
        results = [{"title": r.get("title"), "url": r.get("url"), "content": r.get("content")}
                   for r in found.get("results", [])]
        output: dict = {"results": results}
    else:
        urls = args["urls"]
        urls = [urls] if isinstance(urls, str) else urls[:3]
        found = tavily.extract(urls=urls, query=question, chunks_per_source=CHUNKS, timeout=TAVILY_TIMEOUT)
        results = [{"url": r.get("url"), "content": r.get("raw_content") or ""} for r in found.get("results", [])]
        output = {"results": results, "failed": [f.get("url") for f in found.get("failed_results", [])]}
    seen.update(_norm(r["url"]) for r in results if r.get("url"))
    return output


def ask(
    client: Anthropic,
    tavily: TavilyClient,
    history: list,
    question: str,
    context: list[tuple[str, str]],
    mood: str,
    on_event=lambda _msg: None,
    on_text=lambda _text: None,
) -> dict:
    """Answer one question. Appends to `history` (the API messages) and returns
    {"text", "sources", "searches", "seconds"}. On error, `history` is left as it was.

    The answer streams: `on_text` gets the text written so far, and "" when a turn turns out
    to be a tool call after all (clear whatever was shown)."""
    started = time.time()
    keep = len(history)
    parts = []
    for tag, text in context:  # only the blocks that changed since the last question
        parts.append({"type": "text", "text": f"<{tag}>{text}</{tag}>"})
    parts.append({
        "type": "text",
        "text": (
            f"<now>{time.strftime('%A %Y-%m-%d %H:%M')}</now>\n"
            f"<mood>{MOODS.get(mood, '')}</mood>\n\n{question}"
        ),
    })
    history.append({"role": "user", "content": parts})
    seen: set[str] = set()
    searches: list[str] = []
    try:
        for turn in range(MAX_TURNS):
            last = turn == MAX_TURNS - 1
            with client.beta.messages.stream(
                model=MODEL,
                max_tokens=4000,
                system=SYSTEM,
                messages=history,
                tools=CHAT_TOOLS,
                # Same tools every turn (keeps the prefix stable); "none" makes the last turn answer.
                tool_choice={"type": "none"} if last else {"type": "auto"},
                output_config={"effort": "low"},  # chat: quick answers, few tool calls
                # Caches the prompt, tools and app snapshot, so the next call (and the next
                # question) reads them from cache instead of processing them again.
                cache_control={"type": "ephemeral"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",  # if a safety check declines, the API retries on a fallback model
            ) as stream:
                shown = ""
                for chunk in stream.text_stream:
                    shown += chunk
                    on_text(shown)
                response = stream.get_final_message()
            history.append({"role": "assistant", "content": response.content})
            if response.stop_reason == "refusal":
                text = "Quasong can't help with that one. Ask me about your café plan instead! 🥐"
                on_text(text)
                break
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if not tool_uses:
                text = "".join(b.text for b in response.content if b.type == "text").strip()
                break
            if shown:
                on_text("")  # that text was a preamble to a tool call, not the answer
            for block in tool_uses:
                args = block.input if isinstance(block.input, dict) else {}
                urls = args.get("urls") or []
                detail = args.get("query") or (urls if isinstance(urls, str) else ", ".join(map(str, urls)))
                when = f" ({args['time_range']})" if args.get("time_range") else ""
                label = "🔎 Searching" if block.name == "tavily_search" else "📖 Reading"
                searches.append(f"{label}: {detail}{when}")
                on_event(searches[-1])

            def call(block):
                found: set[str] = set()
                if not _valid(block.name, block.input):
                    return {"error": "Invalid or incomplete tool input. Call the tool again."}, found, True
                try:
                    return _chat_tool(tavily, block.name, block.input, question, found), found, False
                except Exception as exc:  # one slow or failed page should not end the answer
                    return {"error": str(exc)}, found, True

            with ThreadPoolExecutor(max_workers=6) as pool:
                outcomes = list(pool.map(call, tool_uses))
            results = []
            for block, (output, found, failed) in zip(tool_uses, outcomes):
                seen.update(found)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(output),
                    "is_error": failed,
                })
            history.append({"role": "user", "content": results})
        else:  # unreachable: the last turn cannot call tools
            text = ""
    except Exception:
        del history[keep:]  # never leave a tool call without its result in the history
        raise

    # Receipts: only links Tavily actually returned during this answer.
    sources, shown = [], set()
    for title, url in re.findall(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", text):
        if _norm(url) in seen and _norm(url) not in shown:
            shown.add(_norm(url))
            sources.append({"title": title, "url": url})
    return {
        "text": text or "Hmm, my oven timer went off before I finished. Try asking again?",
        "sources": sources,
        "searches": searches,
        "seconds": round(time.time() - started),
        "fetched_at": time.strftime("%H:%M:%S") if searches else "",
    }


# ---------------------------------------------------------------- page


def quick_asks(state, base: dict) -> list[str]:
    """Suggestions that fit the step the owner has open."""
    hoods = base.get("neighborhoods") or ["my neighborhood"]
    site = state.get("chosen") or hoods[0]
    city = (base.get("city") or "Seattle").split(",")[0]
    by_step = {
        0: ["👥 Explain my customers in plain words", f"🥊 Who are my café rivals in {site}?",
            f"🎉 What's on in {site} this weekend?"],
        1: ["🏆 Why is my top pick first? Show a table", "🎚️ Which slider change would flip the ranking?",
            f"🏠 What does retail space rent for in {site} now?"],
        2: ["💸 Is my payback realistic?", "✅ What should I do first on my checklist?",
            f"🧾 What permits do I need in {city}, in order?"],
        3: ["📊 Compare my next sites in a table", f"📰 Café openings or closures in {city} this month?",
            "☕ What are coffee bean prices doing lately?"],
    }
    general = [f"📰 Café news in {site} this month?", "🔥 Roast my plan"]
    return by_step.get(state.get("stage", 0), []) + general


# A singing croissant: Qua(croissant) + song. Drawn by hand so it needs no image file.
# One body, and a face plus a prop for each status, so the picture shows what is going on.
_BODY = """<defs><linearGradient id="qg" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="#FCD98A"/><stop offset=".55" stop-color="#EFA845"/><stop offset="1" stop-color="#C9731F"/></linearGradient></defs>
<g stroke="#7A3F0E" stroke-width="2" stroke-linejoin="round" fill="url(#qg)">
<path d="M3 52 C1 45 5 38 12 37 L17 46 C12 51 7 54 3 52 Z"/>
<path d="M61 52 C63 45 59 38 52 37 L47 46 C52 51 57 54 61 52 Z"/>
<path d="M9 37 C10 29 17 24 24 25 L26 46 C19 49 12 47 9 37 Z"/>
<path d="M55 37 C54 29 47 24 40 25 L38 46 C45 49 52 47 55 37 Z"/>
<path d="M19 30 C19 21 25 16 32 16 C39 16 45 21 45 30 C45 42 40 49 32 49 C24 49 19 42 19 30 Z"/>
</g>
<g stroke="#A85A17" stroke-width="1.5" fill="none" stroke-linecap="round" opacity=".75">
<path d="M23 22 Q32 18 41 22"/><path d="M13 32 Q16 38 15 44"/><path d="M51 32 Q48 38 49 44"/>
<path d="M7 42 Q9 46 8 50"/><path d="M57 42 Q55 46 56 50"/></g>
<ellipse cx="27" cy="20.5" rx="3.5" ry="1.4" fill="#fff" opacity=".5"/>"""
_INK = 'stroke="#3B1F07" stroke-width="1.8" fill="none" stroke-linecap="round"'
_PARTS = {
    "eyes_happy": f'<path d="M25 31 q2.5 -2.5 5 0" {_INK}/><path d="M34 31 q2.5 -2.5 5 0" {_INK}/>',
    "eyes_open": ('<circle cx="27.5" cy="30" r="2.3" fill="#3B1F07"/><circle cx="36.5" cy="30" r="2.3" fill="#3B1F07"/>'
                  '<circle cx="28.3" cy="29.2" r=".8" fill="#fff"/><circle cx="37.3" cy="29.2" r=".8" fill="#fff"/>'),
    "eyes_up": ('<circle cx="28.3" cy="29" r="2.3" fill="#3B1F07"/><circle cx="37.3" cy="29" r="2.3" fill="#3B1F07"/>'
                '<circle cx="29.2" cy="28" r=".8" fill="#fff"/><circle cx="38.2" cy="28" r=".8" fill="#fff"/>'),
    "eyes_shut": f'<path d="M25 31 q2.5 1.8 5 0" {_INK}/><path d="M34 31 q2.5 1.8 5 0" {_INK}/>',
    "eyes_x": f'<path d="M25.5 28.5 l4 4 m0 -4 l-4 4 M34.5 28.5 l4 4 m0 -4 l-4 4" {_INK}/>',
    "brows_worry": f'<path d="M24.5 26 L29.5 24 M39.5 26 L34.5 24" {_INK}/>',
    "cheeks": ('<ellipse cx="24.5" cy="36" rx="2.4" ry="1.4" fill="#F28B82" opacity=".85"/>'
               '<ellipse cx="39.5" cy="36" rx="2.4" ry="1.4" fill="#F28B82" opacity=".85"/>'),
    "mouth_sing": ('<ellipse cx="32" cy="38.5" rx="3" ry="3.6" fill="#7A2E10" stroke="#3B1F07" stroke-width="1.2"/>'
                   '<ellipse cx="32" cy="40" rx="1.8" ry="1.3" fill="#F07A6A"/>'),
    "mouth_grin": ('<path d="M26.5 36 Q32 45 37.5 36 Z" fill="#7A2E10" stroke="#3B1F07" stroke-width="1.2" stroke-linejoin="round"/>'
                   '<ellipse cx="32" cy="40.3" rx="2.4" ry="1.2" fill="#F07A6A"/>'),
    "mouth_o": '<ellipse cx="33" cy="38.5" rx="1.7" ry="2" fill="#7A2E10" stroke="#3B1F07" stroke-width="1"/>',
    "mouth_smile": f'<path d="M29 37.5 Q32 40 35 37.5" {_INK}/>',
    "mouth_wavy": f'<path d="M27 39 q1.25 -1.6 2.5 0 t2.5 0 t2.5 0 t2.5 0" {_INK}/>',
    "mouth_frown": ('<path d="M28 41 Q32 35.5 36 41 Z" fill="#7A2E10" stroke="#3B1F07" stroke-width="1.2" '
                    'stroke-linejoin="round"/>'),
    "notes": ('<g fill="#7A3F0E" stroke="#7A3F0E" stroke-linecap="round">'
              '<line x1="54" y1="3" x2="54" y2="14" stroke-width="1.8"/>'
              '<path d="M54 3 q6 1.5 6.5 7" fill="none" stroke-width="1.8"/>'
              '<ellipse cx="51.6" cy="14.3" rx="3" ry="2.2" transform="rotate(-20 51.6 14.3)"/>'
              '<line x1="45" y1="7" x2="45" y2="14" stroke-width="1.5"/>'
              '<ellipse cx="43.2" cy="14.2" rx="2.2" ry="1.6" transform="rotate(-20 43.2 14.2)"/></g>'),
    "thought": ('<g fill="#fff" stroke="#7A3F0E" stroke-width="1.3"><circle cx="46" cy="15" r="1.6"/>'
                '<circle cx="51" cy="10" r="2.3"/><ellipse cx="57.5" cy="4.5" rx="5" ry="3.6"/></g>'
                '<g fill="#7A3F0E"><circle cx="55.3" cy="4.6" r=".7"/><circle cx="57.5" cy="4.6" r=".7"/>'
                '<circle cx="59.7" cy="4.6" r=".7"/></g>'),
    "magnifier": ('<line x1="55" y1="14" x2="61" y2="20" stroke="#3B1F07" stroke-width="3.4" stroke-linecap="round"/>'
                  '<circle cx="50.5" cy="9.5" r="6.2" fill="#DDF1FF" fill-opacity=".75" stroke="#3B1F07" stroke-width="2.2"/>'
                  '<path d="M47.5 7.5 q1.5 -2 4 -2" stroke="#fff" stroke-width="1.4" fill="none" stroke-linecap="round"/>'),
    "sparkles": "".join(
        f'<path d="M{x} {y - r} L{x + r / 4} {y - r / 4} L{x + r} {y} L{x + r / 4} {y + r / 4} L{x} {y + r} '
        f'L{x - r / 4} {y + r / 4} L{x - r} {y} L{x - r / 4} {y - r / 4} Z" fill="#FFC83D" stroke="#B7791F" stroke-width=".8"/>'
        for x, y, r in ((8, 11, 5), (54, 8, 6), (60, 22, 3.5), (15, 3.5, 3))
    ),
    "sweat": ('<path d="M45 18 q-3 4.5 0 6.5 q3 -2 0 -6.5 Z" fill="#8FD3FF" stroke="#2F7FB5" stroke-width="1"/>'),
    "zzz": ('<g fill="#7A3F0E" font-family="Georgia, serif" font-weight="700">'
            '<text x="44" y="15" font-size="8">z</text><text x="50" y="10" font-size="10.5">z</text>'
            '<text x="56.5" y="5.5" font-size="13">Z</text></g>'),
}
# status: (face parts, speech-bubble emoji, toast icon, accent color, croissant animation)
STATUSES = {
    "idle": ("eyes_happy cheeks mouth_sing notes", "♪", "🥐", "#E9A23B", "qs-bob 3.2s ease-in-out infinite"),
    "thinking": ("eyes_up cheeks mouth_o thought", "💭", "💭", "#9C7BD1", "qs-tilt 1.4s ease-in-out infinite"),
    "searching": ("eyes_open cheeks mouth_o magnifier", "🔎", "🔎", "#3D6E8F", "qs-scan 1s ease-in-out infinite"),
    "celebrate": ("eyes_happy cheeks mouth_grin sparkles", "🎉", "🎉", "#3F7D58", "qs-hop .7s ease-out infinite"),
    "worried": ("brows_worry eyes_open mouth_wavy sweat", "😬", "⚠️", "#D98A2B", "qs-shiver 2.4s ease-in-out infinite"),
    "error": ("eyes_x mouth_frown sweat", "🫠", "🚨", "#B83A2E", "qs-shake .5s ease-in-out 3"),
    "sleepy": ("eyes_shut cheeks mouth_smile zzz", "💤", "💤", "#8C7B6B", "qs-breathe 4s ease-in-out infinite"),
}


def face_uri(status: str = "idle") -> str:
    """The croissant drawn for one status, as a data URI for <img> and chat avatars."""
    parts = "".join(_PARTS[p] for p in STATUSES.get(status, STATUSES["idle"])[0].split())
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">{_BODY}{parts}</svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


LOGO_URI = face_uri("idle")

STYLE = """<style>
:root { --qs-x: calc(100vw - 112px); --qs-y: calc(100vh - 120px); }
.st-key-quasong_bubble, .st-key-quasong_window { position: fixed !important; z-index: 1000001; }
.st-key-quasong_bubble {
  left: clamp(8px, var(--qs-x), calc(100vw - 92px)); top: clamp(30px, var(--qs-y), calc(100vh - 92px));
  width: 84px !important; touch-action: none; cursor: grab;
}
.st-key-quasong_bubble button {
  width: 84px; height: 84px; min-height: 0; padding: 0; border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #FFFDF7, #FFE9C2) ; border: 3px solid var(--qs-c, #E9A23B);
  box-shadow: 0 10px 24px rgba(120, 60, 10, .35); transition: transform .15s, border-color .3s;
}
.st-key-quasong_bubble button:hover { transform: scale(1.07); }
.st-key-quasong_bubble button p { font-size: 0; }
/* The status layer sits on the bubble: the croissant for the current status and what it says.
   It ignores the pointer, so clicks and drags reach the bubble underneath. */
.st-key-quasong_status {
  position: fixed !important; z-index: 1000002; pointer-events: none; width: 84px !important; height: 84px;
  left: clamp(8px, var(--qs-x), calc(100vw - 92px)); top: clamp(30px, var(--qs-y), calc(100vh - 92px));
}
body:has(.st-key-quasong_window) .st-key-quasong_status,
body:not(:has(.st-key-quasong_bubble)) .st-key-quasong_status { display: none; }
.st-key-quasong_status * { pointer-events: none; }
.qs-face { position: absolute; left: 9px; top: 9px; width: 66px; height: 66px; animation: var(--qs-anim); }
body:has(.st-key-quasong_bubble button:hover) .qs-face { scale: 1.1; rotate: -8deg; }
.qs-say {
  position: absolute; top: -10px; translate: 0 -100%; right: -4px; width: max-content; max-width: 240px;
  background: #FFFDF7; color: #2B1A0E; border: 2px solid var(--qs-c, #E9A23B); border-radius: 14px;
  padding: 6px 10px; font: 500 12.5px/1.35 Inter, sans-serif; box-shadow: 0 6px 16px rgba(90, 45, 5, .22);
  animation: qs-say-in .25s ease-out;
}
.qs-say b { color: var(--qs-c, #8A4B12); }
.qs-say::after {
  content: ""; position: absolute; top: 100%; right: 34px; border: 7px solid transparent;
  border-top-color: var(--qs-c, #E9A23B);
}
html.qs-left .qs-say { right: auto; left: -4px; }
html.qs-left .qs-say::after { right: auto; left: 34px; }
html.qs-top .qs-say { top: 94px; translate: none; }
html.qs-top .qs-say::after { top: auto; bottom: 100%; border-top-color: transparent; border-bottom-color: var(--qs-c, #E9A23B); }
@keyframes qs-say-in { from { opacity: 0; } }
@keyframes qs-bob { 0%, 100% { translate: 0 0; } 50% { translate: 0 -5px; } }
@keyframes qs-tilt { 0%, 100% { rotate: -6deg; } 50% { rotate: 6deg; } }
@keyframes qs-scan { 0%, 100% { translate: -3px 0; rotate: -4deg; } 50% { translate: 3px -2px; rotate: 4deg; } }
@keyframes qs-hop { 0%, 100% { translate: 0 0; scale: 1; } 40% { translate: 0 -9px; scale: 1.06; } }
@keyframes qs-shiver { 0%, 80%, 100% { translate: 0 0; } 84%, 92% { translate: -1.5px 0; } 88%, 96% { translate: 1.5px 0; } }
@keyframes qs-shake { 0%, 100% { rotate: 0deg; } 25% { rotate: -12deg; } 75% { rotate: 12deg; } }
@keyframes qs-breathe { 0%, 100% { scale: 1; } 50% { scale: .94; translate: 0 2px; } }
.st-key-quasong_window {
  left: clamp(8px, var(--qs-x), calc(100vw - 488px)); top: clamp(8px, var(--qs-y), calc(100vh - 668px));
  width: 480px !important; max-height: min(660px, calc(100vh - 16px)); overflow: hidden auto;
  background: #FBF1E1; color: #2B1A0E; border: 2px solid #E9A23B; border-radius: 20px; padding: 0 14px 12px;
  box-shadow: 0 20px 50px rgba(90, 45, 5, .35); animation: qs-open .18s ease-out;
}
@keyframes qs-open { from { opacity: 0; transform: scale(.92); } }
.st-key-quasong_head {
  margin: 0 -14px; width: calc(100% + 28px) !important; max-width: none !important; padding: 8px 10px 8px 14px; cursor: grab; touch-action: none; user-select: none;
  background: linear-gradient(100deg, #FBD37A, #E9A23B); border-radius: 18px 18px 0 0;
}
.st-key-quasong_window table { font-size: 13px; }
.st-key-quasong_window th, .st-key-quasong_window td { padding: 3px 7px !important; }
/* Readable in both light and dark app themes: the window sets its own colors. */
.st-key-quasong_window [data-testid="stChatMessage"] {
  background: #FFFFFF; border: 1px solid #EAD6B5; border-radius: 14px; padding: 10px 12px;
}
.st-key-quasong_window [data-testid="stChatMessage"] *,
.st-key-quasong_window [data-testid="stMarkdownContainer"] *,
.st-key-quasong_window [data-testid="stExpander"] * { color: #2B1A0E !important; }
.st-key-quasong_window [data-testid="stCaptionContainer"],
.st-key-quasong_window [data-testid="stCaptionContainer"] * { color: #5A4632 !important; }
.st-key-quasong_window [data-testid="stChatMessage"] a,
.st-key-quasong_window [data-testid="stChatMessage"] a *,
.st-key-quasong_window [data-testid="stExpander"] a {
  color: #9C3D0B !important; font-weight: 600; text-decoration: underline;
}
.st-key-quasong_window [data-testid="stExpander"] details {
  background: #FFF8EC !important; border-color: #EAD6B5 !important;
}
.st-key-quasong_window table { border-collapse: collapse; background: #FFFFFF; }
.st-key-quasong_window th { background: #F7DFB0 !important; }
.st-key-quasong_window th, .st-key-quasong_window td { border: 1px solid #E3C89A !important; }
.st-key-quasong_window code { background: #F6E6C8 !important; }
.st-key-quasong_window [data-testid="stSelectbox"] [role="group"],
.st-key-quasong_window [data-testid="stChatInput"],
.st-key-quasong_window [data-testid="stChatInput"] > div,
.st-key-quasong_window [data-testid="stButtonGroup"] button,
.st-key-quasong_window [data-testid="stBaseButton-secondary"] {
  background: #FFFFFF !important; border-color: #E3C89A !important;
}
.st-key-quasong_window [data-testid="stSelectbox"] [role="group"] *, .st-key-quasong_window textarea,
.st-key-quasong_window [data-testid="stButtonGroup"] button *,
.st-key-quasong_window [data-testid="stBaseButton-secondary"] * { color: #2B1A0E !important; }
.st-key-quasong_window textarea::placeholder { color: #7A6650 !important; }
.st-key-quasong_window [data-testid="stButtonGroup"] button:hover { background: #FFF1D6 !important; }
.st-key-quasong_window [data-testid="stChatMessage"]:not(:has([data-testid="stChatMessageAvatarImage"])) { background: #FFF1D6; }
.st-key-quasong_window .qs-powered {
  display: flex; justify-content: center; align-items: center; gap: 6px; margin-top: -4px;
  font: 500 11.5px/1 Inter, sans-serif; color: #5A4632 !important; letter-spacing: .2px;
}
.st-key-quasong_window .qs-powered span.qs-chip {
  display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border-radius: 10px;
  background: #FFFFFF; border: 1px solid #E3C89A; color: #2B1A0E !important; font-weight: 700;
}
.qs-brand { display: flex; align-items: center; gap: 10px; }
.qs-brand img { width: 46px; height: 46px; filter: drop-shadow(0 2px 2px rgba(0,0,0,.2)); }
.qs-brand b { font: 800 22px/1 Georgia, serif; color: #4A2306; letter-spacing: .5px; }
.qs-brand small { display: block; color: #3B1F07; font-size: 12.5px; font-weight: 500; margin-top: 3px; }
.st-key-quasong_head button, .st-key-quasong_head button * { color: #3B1F07 !important; }
.st-key-quasong_head button:hover { background: rgba(255, 255, 255, .35) !important; }
body.qs-dragging, body.qs-dragging * { cursor: grabbing !important; user-select: none !important; }
</style>"""

# Footer of the chat window: the two services every answer comes from.
POWERED_BY = (
    '<div class="qs-powered">Powered by'
    '<span class="qs-chip">✳ Claude</span>&amp;<span class="qs-chip">🔎 Tavily</span></div>'
)

# Drag the bubble or the window's header. A drag never counts as a click, so dropping the
# bubble does not open it. The spot is remembered in this browser.
DRAG_JS = """<script>
(() => {
  if (window.__quasong) return; window.__quasong = true;
  const root = document.documentElement, KEY = "quasong-pos";
  const put = (x, y) => {
    root.style.setProperty("--qs-x", x + "px"); root.style.setProperty("--qs-y", y + "px");
    root.classList.toggle("qs-left", x < innerWidth / 2); root.classList.toggle("qs-top", y < 160);
  };
  try { const p = JSON.parse(localStorage.getItem(KEY)); if (p) put(p.x, p.y); } catch (e) {}
  let drag = null, lastDrag = 0;
  document.addEventListener("pointerdown", (e) => {
    const handle = e.target.closest(".st-key-quasong_bubble, .st-key-quasong_head");
    if (!handle || e.button !== 0) return;
    if (handle.matches(".st-key-quasong_head") && e.target.closest("button, input, [data-baseweb]")) return;
    const box = handle.closest(".st-key-quasong_bubble, .st-key-quasong_window");
    const r = box.getBoundingClientRect();
    drag = { box, dx: e.clientX - r.left, dy: e.clientY - r.top, sx: e.clientX, sy: e.clientY, moved: false };
  }, true);
  document.addEventListener("pointermove", (e) => {
    if (!drag) return;
    if (!drag.moved && Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) < 6) return;
    drag.moved = true; document.body.classList.add("qs-dragging"); e.preventDefault();
    const r = drag.box.getBoundingClientRect();
    drag.x = Math.round(Math.min(Math.max(8, e.clientX - drag.dx), innerWidth - r.width - 8));
    drag.y = Math.round(Math.min(Math.max(8, e.clientY - drag.dy), innerHeight - r.height - 8));
    put(drag.x, drag.y);
  });
  document.addEventListener("pointerup", () => {
    if (!drag) return;
    if (drag.moved) { lastDrag = Date.now(); localStorage.setItem(KEY, JSON.stringify({ x: drag.x, y: drag.y })); }
    document.body.classList.remove("qs-dragging"); drag = null;
  }, true);
  document.addEventListener("click", (e) => {
    if (Date.now() - lastDrag < 400 && e.target.closest(".st-key-quasong_bubble")) {
      e.stopPropagation(); e.preventDefault();
    }
  }, true);
})();
</script>"""


def _show_answer(msg: dict) -> None:
    st.markdown(msg["text"])
    if msg.get("sources"):
        st.markdown("🧾 **Receipts:** " + " · ".join(f"[{s['title']}]({s['url']})" for s in msg["sources"]))
    if msg.get("searches"):
        fresh = f"🔥 fresh from the web at {msg['fetched_at']}" if msg.get("fetched_at") else ""
        with st.expander(f"{fresh} · {len(msg['searches'])} lookups · {msg['seconds']}s"):
            for line in msg["searches"]:
                st.caption(line)
    elif msg.get("seconds") is not None:
        st.caption(f"Answered from the app's research in {msg['seconds']}s, no new lookups.")


def render_companion(state, base: dict, live: bool) -> None:
    """Draw Quasong: a draggable croissant bubble that opens into a small chat window."""
    if not state.get("_quasong_styled"):  # quasong_status_slot() already drew the CSS this run
        st.markdown(STYLE, unsafe_allow_html=True)
    st.html(DRAG_JS, unsafe_allow_javascript=True)
    _companion(state, base, live)


# ---------------------------------------------------------------- status and notifications

DEFAULT_STATUS = {"kind": "idle", "text": "Click me to ask anything about your café ♪"}


def _status_html(status: dict) -> str:
    kind = status["kind"] if status["kind"] in STATUSES else "idle"
    _, emoji, _, color, anim = STATUSES[kind]
    return (
        f"<style>:root {{ --qs-c: {color}; --qs-anim: {anim}; }}</style>"
        f'<img class="qs-face" src="{face_uri(kind)}" width="66" height="66" alt="Quasong is {kind}">'
        f'<div class="qs-say">{emoji} {html.escape(status["text"])}</div>'
    )


def quasong_status_slot(state) -> None:
    """Draw Quasong's face and speech bubble. Call once near the top of the page, before any
    say(), so live research can update it while it runs."""
    # The CSS goes in a normal markdown element, not st.html: Streamlit sends style-only st.html
    # to a container that is cleared at the start of each rerun, so during a long research run
    # the page would lose Quasong's styles and show a full-size croissant at the top.
    with st.container(key="quasong_status"):
        st.markdown(STYLE, unsafe_allow_html=True)
        state["_quasong_slot"] = st.empty()
    state["_quasong_styled"] = True
    state["_quasong_slot"].markdown(_status_html(state.get("quasong_status", DEFAULT_STATUS)),
                                    unsafe_allow_html=True)


def say(state, kind: str, text: str, toast: bool = False, once: str | None = None) -> None:
    """Tell the owner what is going on: Quasong's face and speech bubble change to `kind`,
    and with toast=True a notification pops up too.

    once="key": only speak when the text for that key changed since last time, so a
    condition that holds on every rerun (stale results, over budget) speaks up once."""
    said = state.setdefault("quasong_said", {})
    if once is not None:
        if said.get(once) == text:
            return
        said[once] = text
    state["quasong_status"] = {"kind": kind, "text": text}
    slot = state.get("_quasong_slot")
    if slot is not None:
        try:
            slot.markdown(_status_html(state["quasong_status"]), unsafe_allow_html=True)
        except Exception:  # e.g. called from a fragment rerun; the next full run draws it
            pass
    if toast:
        st.toast(text, icon=STATUSES.get(kind, STATUSES["idle"])[2])
    if toast or kind in ("celebrate", "worried", "error"):  # worth keeping in the page's activity log
        log = state.setdefault("activity", [])
        log.insert(0, {"kind": kind, "text": text, "icon": status_icon(kind), "at": time.strftime("%H:%M:%S")})
        state["activity_count"] = state.get("activity_count", 0) + 1
        del log[ACTIVITY_LIMIT:]


ACTIVITY_LIMIT = 30


def status_icon(kind: str) -> str:
    """The emoji the page uses for a status in notifications and the activity log."""
    return STATUSES.get(kind, STATUSES["idle"])[2]


def unsay(state, once: str) -> None:
    """The condition behind a once= message is gone, so it may speak up again later."""
    state.setdefault("quasong_said", {}).pop(once, None)


def _brand(kind: str, text: str) -> str:
    return (f'<div class="qs-brand"><img src="{face_uri(kind)}" alt=""><div><b>Quasong</b>'
            f"<small>{html.escape(text)}</small></div></div>")


try:
    import streamlit as st
except ImportError:  # running from the command line without Streamlit
    st = None

if st is not None:

    def _set_open(value: bool) -> None:
        st.session_state["quasong_open"] = value

    def _new_chat() -> None:
        st.session_state.update(quasong_chat=[], quasong_api=[], quasong_sent={})

    @st.fragment
    def _companion(state, base: dict, live: bool) -> None:
        """Interactions here rerun only this part of the page."""
        state.setdefault("quasong_open", False)
        state.setdefault("quasong_chat", [])  # what the window shows
        state.setdefault("quasong_api", [])  # what Claude sees (append-only)
        state.setdefault("quasong_sent", {})  # last context block of each kind sent to Claude

        if not state["quasong_open"]:
            st.button("Open Quasong", key="quasong_bubble", on_click=_set_open, args=(True,))
            return

        with st.container(key="quasong_window", gap="small"):
            with st.container(key="quasong_head", horizontal=True, vertical_alignment="center"):
                now = state.get("quasong_status", DEFAULT_STATUS)
                head = st.empty()  # shows what Quasong is doing, with the matching face
                head.markdown(_brand(now["kind"], now["text"]), unsafe_allow_html=True)
                st.button("", icon=":material/close_fullscreen:", key="quasong_min", type="tertiary",
                          on_click=_set_open, args=(False,), help="Back to a bubble")
            mood_col, new_col = st.columns([5, 1], vertical_alignment="center")
            mood = mood_col.selectbox("Mood", list(MOODS), key="quasong_mood", label_visibility="collapsed")
            new_col.button("", icon=":material/restart_alt:", key="quasong_new", on_click=_new_chat,
                           help="New chat")

            if not live:
                st.info(
                    "Quasong bakes every answer fresh from the web, so it only works in **Live "
                    "research** mode (with API keys, and the passcode if one is set)."
                )
                st.markdown(POWERED_BY, unsafe_allow_html=True)
                return

            chat = state["quasong_chat"]
            msgs = st.container(height=260, border=False, autoscroll=True)
            with msgs:
                if not chat:
                    with st.chat_message("assistant", avatar=LOGO_URI):
                        st.markdown(
                            "Bonjour! I'm **Quasong** 🥐♪ Ask me anything about your café plan or "
                            "your site. I check the live web and bring receipts."
                        )
                for msg in chat:
                    is_bot = msg["role"] == "assistant"
                    with st.chat_message(msg["role"], avatar=LOGO_URI if is_bot else "🧑‍🍳"):
                        if is_bot:
                            _show_answer(msg)
                        else:
                            st.markdown(msg["text"])

            asks = quick_asks(state, base)
            shown = [asks[(len(chat) // 2 + i) % len(asks)] for i in range(3)]  # rotates after each answer
            picked = st.pills("Quick asks", shown, key=f"quasong_pick_{len(chat)}", label_visibility="collapsed")
            typed = st.chat_input("Ask Quasong about your site…", key="quasong_input")
            st.markdown(POWERED_BY, unsafe_allow_html=True)
            question = typed or picked
            if not question:
                return

            with msgs:
                with st.chat_message("user", avatar="🧑‍🍳"):
                    st.markdown(question)
                current = {"on_screen": screen_snapshot(state, base),
                           "step_results": results_snapshot(state, base)}
                sent = state["quasong_sent"]
                send = [(tag, text) for tag, text in current.items() if sent.get(tag) != text]
                head.markdown(_brand("thinking", "Thinking about your question…"), unsafe_allow_html=True)

                def lookup(line: str) -> None:
                    status.write(line)
                    head.markdown(_brand("searching", line), unsafe_allow_html=True)

                with st.chat_message("assistant", avatar=face_uri("thinking")):
                    status = st.status("Quasong is warming up the oven… 🔥", expanded=True)
                    reply = st.empty()  # the answer appears here word by word as it streams
                    writing = []

                    def write(text: str) -> None:
                        if text and not writing:
                            writing.append(True)
                            status.update(label="Writing your answer… ✍️", expanded=False)
                        reply.markdown(text)

                    try:
                        answer = ask(Anthropic(), TavilyClient(), state["quasong_api"], question,
                                     send, mood, on_event=lookup, on_text=write)
                    except Exception as exc:
                        status.update(label="Quasong dropped the tray 🫠", state="error")
                        st.error(f"{type(exc).__name__}: {exc}")
                        state["quasong_status"] = {"kind": "error",
                                                   "text": "I dropped the tray on that one. Try again?"}
                        head.markdown(_brand("error", "I dropped the tray on that one. Try again?"),
                                      unsafe_allow_html=True)
                        return
                    status.update(label="Fresh out of the oven 🥐", state="complete", expanded=False)
                n = len(answer["searches"])
                state["quasong_status"] = {
                    "kind": "celebrate",
                    "text": f"Answered in {answer['seconds']}s" + (f" with {n} live lookups" if n else "") + ".",
                }
            state["quasong_sent"] = current
            chat.append({"role": "user", "text": question})
            chat.append({"role": "assistant", **answer})
            st.rerun(scope="fragment")  # draws the answer in place and clears the quick ask


if __name__ == "__main__":
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    q = " ".join(sys.argv[1:]) or "What's opening in Ballard this month?"
    demo = {"business": "Café and bakery", "concept": "Community social café", "city": "Seattle, WA",
            "neighborhoods": ["Capitol Hill", "Ballard", "Columbia City"]}
    ctx = [("on_screen", screen_snapshot({}, demo)), ("step_results", results_snapshot({}, demo))]
    out = ask(Anthropic(), TavilyClient(), [], q, ctx, "☕ Cheerful barista", on_event=print)
    print("\n" + out["text"])
    for s in out["sources"]:
        print(f"  🧾 {s['title']}: {s['url']}")
    print(f"({out['seconds']}s)")
