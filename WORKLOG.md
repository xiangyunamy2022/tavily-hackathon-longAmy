# Work log

A shared, append-only record of what Amy and Long (and their Claude sessions) have done,
so each side knows the other's progress without asking.

## Rules

1. **Read this file before starting work**, after `git pull`.
2. **Append only.** Add a new entry at the bottom. Never edit, reorder or delete an
   existing entry, even to fix a typo. To correct something, add a new entry that says so.
3. **One entry per chunk of work**, written when you push. Keep it short.
4. **Pull before you append** (`git pull --rebase`), then commit and push the log together
   with the work it describes. If git reports a conflict in this file, keep both entries.
5. Never put API keys or other secrets here.

## Entry format

```
## YYYY-MM-DD HH:MM PT · Name (add "via Claude" if an agent did the work)
- Did: what changed, in one or two lines
- Files: the files touched
- Status: working / partly working / broken, and how it was checked
- Next: what this person will do next
- For the other person: anything they need to know or do (or "nothing")
```

---

## 2026-12-12 10:35 PT · Amy via Claude
- Did: chose track 2 (Main Street). Defined the product: an app that helps someone start a
  local business in three steps (find a site, find the customer profile, expand to more
  sites), with a café and bakery in Seattle as the demo case. Wrote the PRD, including the
  weighted scoring model and the Amy/Long task split.
- Files: PRD.md
- Status: plan only
- Next: first version of the code
- For the other person: Long, read PRD.md, especially "Team and task split". You own
  `launch_app/planner.py` and `launch_app/scoring.py`.

## 2026-12-12 10:44 PT · Amy via Claude
- Did: created the `launch-app` branch with a first version of the whole app: research
  loop (Claude + Tavily, one prompt per step, results returned through a `submit_result`
  tool), weighted ranking, Streamlit page, and made-up sample results. Added streamlit to
  the project dependencies.
- Files: launch_app/planner.py, launch_app/scoring.py, launch_app/app.py,
  launch_app/sample_results/*.json, launch_app/README.md, pyproject.toml, uv.lock
- Status: partly working. The page and ranking were tested with sample data, and the loop
  with stand-in clients. **No live Claude or Tavily call has been run yet** (no API keys
  in the session that wrote it).
- Next: Amy builds out the page and picks the three demo neighborhoods.
- For the other person: Long, please run `uv sync`, add both keys to `.env`, then
  `uv run launch_app/planner.py site`. Log whether it works and how long it takes. If
  criteria come back as "no evidence found", raise `MAX_TURNS` in planner.py.

## 2026-12-12 10:46 PT · Amy via Claude
- Did: added this work log and a rule in AGENTS.md telling coding agents to read and
  append to it.
- Files: WORKLOG.md, AGENTS.md, .gitattributes
- Status: working
- Next: as above
- For the other person: Long, add an entry here each time you push.

## 2026-12-12 11:00 PT · Amy via Claude
- Did: sharpened the product in the PRD. The demo case is now a community social café and
  bakery whose purpose is more in-person socializing in Seattle neighborhoods. Added an
  "Owner journey" of eleven stages, and the page grows from three steps to four: 1 find a
  site, 2 customer profile, 3 launch checklist (permits, space and menu, suppliers, budget,
  hiring, community launch), 4 expand.
- Files: PRD.md
- Status: PRD updated. **The code still has the old three steps**; the checklist step and
  the new use-case list are not built yet.
- Next: Amy via Claude adds the checklist step to planner.py and app.py.
- For the other person: Long, the step names in planner.py will become site, customer,
  checklist, expand. If you are editing planner.py now, log it here first so we do not
  collide.

## 2026-12-12 11:20 PT · Amy via Claude
- Did: rebuilt the page to match Amy's sketch: a progress line with a "Next step" button
  and one stage on screen at a time. Order is now 1 find customers, 2 find a site (with a
  map of the candidates), 3 launch checklist (six sections, tickable), 4 expand (site
  tracker plus map). Added the use-case list with "Community social café" first; its goal
  is passed to Claude. planner.py: new `checklist` step, `site` now takes the customer
  profile, candidates carry approximate lat/lon for the map, permits moved from `site` to
  `checklist`, MAX_TURNS raised from 6 to 8. Working name on the page: "Third Place".
- Files: launch_app/app.py, launch_app/planner.py, launch_app/sample_results/*.json,
  launch_app/README.md
- Status: partly working. All four stages tested with sample data. **Still no live Claude
  or Tavily run.** PRD.md still lists the old order (site before customers).
- Next: Amy adds API keys and runs stage 1 live.
- For the other person: Long, pull before touching planner.py; its steps and schemas
  changed. First live test is now `uv run launch_app/planner.py customer`.

## 2026-12-12 11:30 PT · Amy via Claude
- Did: Amy's front-end direction, applied. (1) The page is a step-by-step guide drawn as
  a metro line: one stop per stage, one stage on screen, "Next step" to move on. (2) Stage 1
  "Find customers" is personal: three composite persona cards plus "where the community
  already meets", built from public community-level sources (neighborhood associations,
  group and event listings, local news, public forums). It describes groups only and
  never collects any individual's name, username or posts. (3) Stage 2 "Find a site" shows
  a labelled map and one score card per neighborhood; the table is gone. (4) The expand
  stage shows the owner's sites as a small metro line.
- Files: launch_app/app.py, launch_app/planner.py (customer schema gained `personas` and
  `community_signals`; prompt updated), launch_app/sample_results/customer.json
- Status: partly working. All four stages pass with sample data. **Still no live run.**
- Next: Amy adds API keys to .env and runs stage 1 live.
- For the other person: Long, pull first. If you run `uv run launch_app/planner.py
  customer`, check that personas come back and that sources are community pages.

## 2026-12-12 11:14 PT · Amy via Claude
- Did: wrote down the backend data the page needs, for Long:
  `launch_app/DATA_CONTRACT.md`. It lists the inputs the page sends, the exact fields each
  of the four steps must return, and the four things the front end most needs from the
  backend now. Also synced PRD.md with the doc (customers first, personas, map, metro line).
- Correction: the three entries above stamped 11:00, 11:20 and 11:30 were written
  between about 10:57 and 11:13. Their order is right; their clock times are ahead.
- Files: launch_app/DATA_CONTRACT.md, PRD.md
- Status: working (documentation only)
- Next: Amy adds API keys and runs stage 1 live from the page.
- For the other person: Long, please read launch_app/DATA_CONTRACT.md, then do the four
  items under "What would help most from the backend now" and log the results here. If
  you change any field name, say so here so the page can follow.

## 2026-12-12 11:17 PT · Long via Claude
- Did: engine fixes for planner.py and scoring.py, rebased onto Amy's four-stage planner
  (her checklist step, personas, lat/lon and MAX_TURNS=8 are all kept):
  - sources are checked: any `source` anywhere in a result (scores, personas,
    community_signals, checklist items, supplier_notes…) that Tavily did not return in
    this run is set to "". A score without a real source becomes 3, evidence=false,
    reason prefixed "No evidence found."
  - permit, zoning, license and code searches are limited to seattle.gov, kingcounty.gov and
    wa.gov (named in the prompt, and applied in code if Claude forgets).
  - Claude's searches within a turn now run in parallel (about 3x faster per turn in tests).
  - prompt: `source` must be the page the reason's facts come from, about the place scored.
  - CRITERIA wording: cost = commercial rent in this neighborhood; feasibility = zoning
    and storefront availability in this neighborhood. Keys and weights are unchanged.
  - CLI: `uv run launch_app/planner.py [customer|site|checklist|expand|all] [--save]`;
    `all` chains every step, `--save` writes cache/<step>.json, and each step prints its
    time, Tavily calls and scores without evidence.
- Files: launch_app/planner.py, launch_app/scoring.py, WORKLOG.md
- Status: partly working. Offline tests pass (fake clients). One real live `site` run at
  11:16 on Long's machine (10 Tavily calls, 0 scores without evidence, all 3 permit
  queries limited to official domains, feasibility now differs by neighborhood) is in the
  untracked launch_app/cache/site.json. Found one bad citation (Columbia City cost cited a
  Mercer Island page) and fixed it in the prompt; not re-run yet. No live run of
  customer, checklist or expand yet.
- Next: live run of all four steps with timings, check 3 cited pages with Tavily extract.
- For the other person: Amy, this is on branch `notlongfen` (based on your latest
  launch-app). Merge it into launch-app when you're ready; it does not touch app.py, and
  the run_step contract and DATA_CONTRACT.md fields are unchanged. Two notes: (1)
  `planner.profile_text(cust)` covers what `customer_profile()` in app.py does, plus
  competitor gaps and the suggested concept, so the page could call it instead.
  (2) Slider demo: on the live site run, moving **cost** up only swaps 2nd and 3rd place,
  but moving **demand** from 35 to 50 or more changes the winner to Capitol Hill. Demo the demand slider.
