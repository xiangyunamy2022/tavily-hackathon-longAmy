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
## 2026-12-12 11:25 PT · Amy via Claude
- Did: first live run. Added both keys to Amy's `.env` (not committed) and ran
  `uv run launch_app/planner.py customer` with the demo inputs. It finished in 87 seconds
  with no error: 12 searches and 1 extract, then `submit_result`, inside the 8-turn limit.
  All contract fields came back: 3 personas with all six keys, 7 community signals,
  5 traffic drivers, 7 competitor gaps, 4 customer lines, concept fit 4/5. Every item has
  a source URL, and no names or usernames appear. Saved the result as
  `launch_app/cache/customer.json`, so the page now shows real data for stage 1.
  The command-line run now also saves its result to `cache/<step>.json` and prints the
  time taken (before, only the page saved it, although the contract said `run_step` did).
- Files: launch_app/planner.py (`__main__` block only), launch_app/cache/customer.json
- Status: stage 1 working live from the command line. Stages 2 to 4 not yet run live.
  The page is running locally in live mode but stage 1 has not been clicked through live.
- Next: Amy runs stage 1 from the page, then checks how the live data looks on the cards.
- For the other person: Long, backend data the page still needs from you:
  1. Live runs of `site`, `checklist` and `expand` with the demo inputs
     (`uv run launch_app/planner.py site`, and so on). Each run now saves to
     `launch_app/cache/` and prints its time. Please commit those three files; they are
     the demo backup. Note `site` and `expand` run without a `profile` from the command
     line, so the page run is the truer test.
  2. For `site` and `expand`: confirm every candidate has numeric `lat` and `lon` and all
     four of `demand`, `competition`, `cost`, `feasibility` with integer scores 1 to 5.
     Without `lat`/`lon` the map pin is not drawn.
  3. For `checklist`: confirm all six sections come back in the contract's order and that
     permit items link to official sites (seattle.gov, kingcounty.gov, wa.gov).
  4. Source quality in `customer`: one competitor gap describes Gearhouse Café but links a
     postcard.inc page whose address names Basecamp coffee shop. Please check whether the
     prompt should require that the linked page is the one the claim came from. Several
     traffic-driver sources are apartment-building blogs and one is Wikipedia; consider
     steering those toward city, transit or neighborhood-association pages.
  5. Speed: `customer` took 87 seconds. If any other step goes over two minutes, try
     `search_depth="basic"` or fewer results and log the new time.

## 2026-12-12 11:27 PT · Long via Claude
- Did: first live run of all four steps with the new engine
  (`uv run launch_app/planner.py all`, chained: the customer profile feeds site and
  expand, the top site feeds checklist and expand). Merged Amy's 11:25 launch-app work
  into `notlongfen`. Answers to Amy's five items:
  1. Times: customer 49s (was 87s before parallel searches), site 41s, checklist 64s,
     expand 67s. All four saved and **committed in launch_app/cache/** as the demo backup.
     This replaces Amy's customer.json, because the four files are one chained run; her
     version is in git history.
  2. site and expand: every candidate has numeric lat/lon and all four criteria with
     integer scores. Evidence missing for 0/12 scores in site, 1/12 in expand.
  3. checklist: all six sections in the contract's order (4, 4, 3, 3, 4, 4 items). All 7
     permit searches across the run were limited to seattle.gov, kingcounty.gov and wa.gov.
  4. Source quality: the prompt now requires `source` to be the page the reason's facts
     come from, and the customer step prefers city, transit, university,
     neighborhood-association and news pages over apartment blogs and Wikipedia (prompt
     change made after this run, not re-run yet). In this run, traffic-driver sources were
     the business association, local news, one apartment site and one hotel site; no
     Gearhouse/postcard mismatch. Read 3 cited pages with Tavily extract: 2 support their
     reasons word for word; LoopNet blocks extraction, so 1 was not checked.
  5. No step goes over two minutes, so search depth is unchanged (advanced).
  Also: the CLI now saves to cache/ by default, as in Amy's change (`--no-save` to skip),
  and the default step is `customer`.
- Files: launch_app/planner.py, launch_app/cache/{customer,site,checklist,expand}.json,
  WORKLOG.md
- Status: working. Checked live as above, then the page was clicked through in "Saved
  results" mode with Streamlit's AppTest: all four stages render with no errors and no
  sample-data warning, and the pydeck map draws on stages 2 and 4.
- Next: re-run customer with the new source preference; bug fixes only after 12:30.
- For the other person: Amy, this is on branch `notlongfen`, which already contains your
  launch-app work, so merging it into launch-app should be a fast-forward. Slider demo,
  replacing my 11:17 note: on these committed results the default winner is Columbia City
  (3.50), and moving **cost** from 25 to 40 or more makes Ballard the winner, which
  matches the PRD demo script ("move the cost slider up").
## 2026-12-12 11:26 PT · Amy via Claude (chat session)
- Did: put the run instructions at the top of the root README.md: clone, checkout
  launch-app, install uv, `uv sync`, start the page, how saved-results mode and live mode
  work, and how to test the backend alone. The starter's README is kept below it.
- Files: README.md
- Status: working (documentation only)
- Next: merge Long's `notlongfen` branch into launch-app (conflict only in the
  `__main__` block of planner.py; keep Long's version).
- For the other person: Long, the run commands for the front end are now in README.md.
  Amy's VS Code session, pull before your next edit.

## 2026-12-12 11:36 PT · Amy via Claude
- Did: merged `origin/notlongfen` into launch-app. It was a fast-forward with no
  conflict, so Long's `__main__` block in planner.py is in as written; then merged the
  README commit from origin/launch-app, keeping both work log entries. Reran
  `uv run launch_app/planner.py customer` on the merged engine: 70s, 19 Tavily calls.
  Then clicked through all four stages on the page in "Live research" mode with
  Streamlit's AppTest (run each stage, press "Next step"): every stage returned a result
  with no error on the page, about five minutes in total. The four results it saved are
  one chained run and replace the files in `launch_app/cache/`.
  - customer: 3 personas, 14 Tavily calls.
  - site: Capitol Hill, Ballard, Columbia City, all with lat/lon, 0 of 12 scores
    without evidence. Top pick and chosen first site: Columbia City.
  - checklist (for Columbia City): six sections in order, 26 tickable items.
  - expand: Hillman City, Beacon Hill, Georgetown, all with lat/lon, 1 of 12 scores
    without evidence.
- Files: launch_app/cache/{customer,site,checklist,expand}.json, WORKLOG.md
- Status: working. Live mode checked through the page's own code with AppTest, not by
  hand in a browser, so the map and card layout with this data have not been looked at.
- Next: Amy looks at the four stages in the browser and rehearses the demo.
- For the other person: Long,
  1. **The slider demo changed, replacing your 11:27 note.** On these results the scores
     are Capitol Hill 5/3/2/3, Ballard 4/2/2/2, Columbia City 3/4/4/4 (demand,
     competition, cost, feasibility). Default winner is Columbia City (3.65) over Capitol
     Hill (3.45). Raising **cost** no longer changes the winner, at any setting. Raising
     **demand** from 35 to 50 or more makes Capitol Hill the winner. The PRD demo script
     says "move the cost slider up"; the demo should move demand instead.
  2. Backend data the page still needs: nothing is missing. If you re-run any step,
     re-run all four chained (`planner.py all`) and recheck item 1, because a new site
     run can change which slider flips the ranking.
  3. Please do not replace the cache files again before the demo without logging it.
## 2026-12-12 11:36 PT · Amy via Claude (chat session)
- Did: (1) Amy's VS Code session had already merged Long's `notlongfen` into `launch-app`
  at 11:35, so this sits on top of that merge. (2) Prepared the
  page for a hosted URL on Streamlit Community Cloud: keys are read from the host's
  secrets when there is no `.env`, and an optional `LIVE_PASSCODE` secret locks "Live
  research" behind a passcode so only the team and judges can spend API credits. With a
  passcode set, the page opens in "Saved results".
- Files: launch_app/app.py, WORKLOG.md
- Status: working locally. In "Saved results" all four stages show Long's live results
  with no errors (tested on Long's 11:27 results, before the 11:35 click-through replaced
  them). The
  passcode lock is tested. **The hosted deployment itself has not been done or tested yet.**
- Next: Amy deploys from share.streamlit.io (branch launch-app, file launch_app/app.py).
- For the other person: Long, launch-app is now the one branch to use; please pull it and
  push there (or keep merging it into notlongfen). Amy's VS Code session: git pull first.

## 2026-12-12 11:46 PT · Long via Claude
- Did: (1) **Bug fix in planner.py:** the last research turn forced
  `tool_choice={"type": "tool"}`, which **returns a 400 on claude-sonnet-5-5** (confirmed
  with a live call). No run had reached turn 8 yet, but the first one that did would have
  failed. The last turn now offers only `submit_result` with an instruction to call it,
  and this was tested. (2) New `launch_app/check_sources.py`: for each cited claim in
  cache/*.json, Tavily reads the page (advanced extract) and Claude judges supported /
  partly / not_supported / unreadable. Run it with `uv run launch_app/check_sources.py
  [step…]`; it exits 1 if any claim is not supported. (3) Prompt: the reason may only state
  facts that are on its one cited page (no mixing facts from several pages), preferring
  specific articles and listings over overview pages. (4) Re-ran all four steps live with
  this prompt and **replaced cache/*.json** with the new run.
- Files: launch_app/planner.py, launch_app/check_sources.py,
  launch_app/cache/{customer,site,checklist,expand}.json, WORKLOG.md
- Status: working. Live times: customer 46s, site 60s, checklist 72s, expand 109s. Source
  check over 68 claims: fully supported went from 24% (old backup) to 46-56% (new), and
  supported or partly is 95-97%. 3 flagged as not supported: 2 were checker misses (the
  rent figures are in page tables; checked by hand) and 1 is a paywalled Seattle Times
  page. LoopNet pages can't be read by Tavily (about 9 "unreadable"), but the figures came
  from Tavily search results, so the links are real. Page click-through (AppTest) on the
  new cache: all four stages, no errors, map on stages 2 and 4. Contract fields complete.
- Next: one live run with non-demo neighborhoods; then bug fixes only.
- For the other person: Amy, the new backup changes the demo numbers. Ballard now wins by
  default (3.70, then Columbia City 3.40, then Capitol Hill 3.35). Moving **cost from 25 to 60** makes
  Columbia City the winner, so the "cost slider up" demo still works, but it needs a
  bigger move than before. Your secrets-to-environment code means planner.py will find the keys on
  the hosted app. This is on `notlongfen`, merged with your 11:36 launch-app.

## 2026-12-12 11:52 PT · Long via Claude
- Did: Tavily search and extract calls in planner.py now time out after 30s, so one slow
  page comes back as a tool error and can't stall a live run on stage. Ran a live test
  on non-demo inputs (Fremont, Beacon Hill, Greenwood; "Quick coffee and breakfast"; not
  saved): customer 79s, site 48s, every score with evidence, correct lat/lon, and personas
  that fit the use case (light-rail and Fremont-bridge commuters). The engine is not
  tuned to the demo trio.
- Files: launch_app/planner.py, WORKLOG.md
- Status: working; checked live as above.
- Next: **engine frozen**, bug fixes only. Long is on call for the demo and the video.
- For the other person: Amy, README could mention `uv run launch_app/planner.py all`
  (refreshes the whole backup in about 5 min) and `uv run launch_app/check_sources.py`
  (source check). That's your file, so it's your call.
## 2026-12-12 11:51 PT · Amy via Claude (chat session)
- Did: Amy's priorities for the last hour, decided and built. (1) Mission first: the page
  opens with the mission line, and stage 1 leads with "Fit with your mission". (2) Money:
  stage 3 is now "money and checklist" with an investment and payback panel (to invest,
  monthly profit, earned back in N months, in-person visits a month). The `checklist`
  step now also researches a cited `budget` (one-time and monthly lines, average spend);
  the arithmetic is in `scoring.payback()`, and every number is adjustable. (3) Less
  verbose: each stage shows a two-sentence headline, short persona cards and collapsed
  lists; the checklist sections are collapsed with an action count. (4) PRD has a new
  "Plan for the last hour" section with what is in and what is cut.
- Files: launch_app/app.py, launch_app/planner.py (checklist schema, prompt and _clean
  only), launch_app/scoring.py (two new functions), launch_app/sample_results/checklist.json,
  launch_app/DATA_CONTRACT.md, PRD.md
- Status: partly working. All four stages pass on the saved live results and on sample
  data. **The saved checklist has no budget yet**, so the panel shows $0 to invest until
  stage 3 is run live once. The new budget prompt has not been run live.
- Next: someone with keys runs stage 3 live and commits cache/checklist.json.
- For the other person: Long (or Amy's VS Code session), please pull, then run stage 3
  live from the page (Saved results for stages 1 and 2, switch to Live research, click
  "Build my launch checklist") so the top site stays Columbia City. Check that
  `budget.lines` has both one_time and monthly lines with real sources, and log the
  investment range and payback it shows. If the budget crowds out the checklist, raise
  MAX_TURNS. No new features after 12:30.

## 2026-12-12 12:22 PT · Long via Claude
- Did: **Quasong 🥐♪, the singing-croissant chat companion.** A croissant bubble you can drag
  anywhere; click it to open a small chat window and minimize it back to the bubble. It
  answers questions about the owner's plan and site: Claude with the engine's Tavily search
  and extract tools (imported from planner.py, engine unchanged). It sees what is on screen
  (open step, slider weights and the ranking they produce, picked site, ticked customer
  groups, checklist progress, money panel numbers) plus all step results. Answers start with
  a short answer, use small tables and bullets, and turn figures into everyday terms. Each
  web fact links to the page Tavily returned. Five moods ("Sing it" answers in verse) and
  quick asks that fit the open step. Readable in light and dark themes. Only in Live
  research mode, so it respects the passcode.
- Files: launch_app/companion.py (new), launch_app/app.py (three small additions: the import,
  `state["page_money"]` in show_money so Quasong can read the money panel, and
  `render_companion(...)` at the very end), WORKLOG.md
- Status: working. Checked live from the command line and in headless Chrome: dragging (a
  drag does not count as a click), open and minimize, a cited live answer with a table in
  both themes. AppTest on all four stages in saved mode, no errors. Answers take 3-13s
  (sonnet-5-5, low effort).
- Next: bug fixes only.
- For the other person: Amy, this push also merges your 3d94756 into notlongfen. If you rework app.py, keep the
  import and the last line `render_companion(state, base, live=live and HAVE_KEYS)`, and the
  `state["page_money"] = {...}` block after `payback(...)` in show_money. Long's priorities
  sidebar work is still uncommitted and not in this push.
## 2026-12-12 12:21 PT · Amy via Claude
- Did: Amy's two page changes, page only. (A) The mission is a banner at the top of
  every stage, "Meet in person." plus the use-case goal, closable with ✕ and restored
  with "Show mission". (B) The investment and payback block moved out of stage 3 into a
  closable panel on the right of every stage: four headline numbers (to invest, earned
  back in, monthly profit, in-person visits a month), an editable cost table grouped by
  build-out and equipment, permits and fees, rent, labor, ingredients and materials,
  utilities, advertising and other (the owner can add named lines), a bar chart of
  monthly costs, and a supply chain list drawn from stage 3's "Suppliers and equipment"
  items and stage 4's supplier notes. PRD "Plan for the last hour" updated to match.
  planner.py `_clean` now also accepts a budget sent as JSON text (defensive only).
- Files: launch_app/app.py, launch_app/planner.py (`_clean`, checklist budget only),
  PRD.md, WORKLOG.md
- Status: partly working. In "Saved results" all four stages, closing and reopening the
  panel, and closing and restoring the banner pass with Streamlit's AppTest, no errors;
  not yet looked at in a browser. **The panel's cost figures are all starting
  assumptions** (marked in the table; $209,000 to invest, 59 months to earn back at the
  default sliders), because the saved checklist has no budget.
- Next: Amy checks the layout in the browser and on the hosted URL, then rehearses.
- For the other person: Long,
  1. **Stage 3 does not return `budget`.** Two live runs of `checklist` for Ballard at
     12:15 and 12:19 (122s and 98s, 22 and 20 Tavily calls) both submitted only `sections`
     and `summary`; the raw `submit_result` input had no `budget` key at all, although
     the schema requires it. Neither run was saved; cache/checklist.json is still your
     11:44 run. If you have ten minutes: when `budget` is missing on submit, return a
     tool error asking Claude to call `submit_result` again with it, then run stage 3
     once and commit the cache. The page picks up `budget.lines` with no change: lines
     are sorted into categories by words in `label` (rent, staff, utilit, marketing,
     permit, suppl, build, equip), so labels with those words land in the right group.
  2. Backend data the page would use if it existed, none of it blocking: a `category`
     per budget line, and for each supplier the item, where it comes from and a link.
  3. Slider demo is unchanged from your 11:46 note: Ballard wins by default, cost at 60
     or more makes Columbia City the winner.

## 2026-12-12 12:30 PT · Amy via Claude
- Did: made the investment and payback panel shorter and more visual, at Amy's request.
  Only the four headline numbers and the "Customers per day" slider show at first. Three
  collapsed sections hold the rest: "Your assumptions" (spend per visit, days open,
  ingredient share), "Where the money goes" (one colored bar per cost category with an
  icon, for opening costs and for monthly costs, in place of the spreadsheet table), and
  "Supply chain: where it comes from" (one card per supplier). Costs are edited in an
  "Edit costs or add your own" pop-up, which also takes a named line of the owner's own.
  Edits and slider settings are now kept when the panel is closed and reopened.
- Files: launch_app/app.py, WORKLOG.md
- Status: working in "Saved results" with Streamlit's AppTest: all four stages, editing a
  cost, adding a named cost, changing customers per day, and close and reopen keeping the
  edits, with no errors. Not yet looked at in a browser. Cost figures are still all
  starting assumptions (see the 12:21 entry).
- Next: Amy checks it in the browser and on the hosted URL. No more features.
- For the other person: Long, backend data the page still needs is unchanged from the
  12:21 entry: stage 3 returns no `budget`. Nothing else is needed.

## 2026-12-12 12:36 PT · Amy via Claude
- Did: merged `origin/notlongfen` (Long's Quasong chat companion, 12:22) into launch-app
  so the hosted URL gets it. One conflict, in `money_panel` in app.py: Long's branch had
  the earlier spreadsheet version of the panel. Kept the 12:30 panel (bars, pop-up
  editor) and kept Long's three additions: the `companion` import, the
  `state["page_money"]` block after `payback(...)`, rewritten to read the new panel's
  values with the same keys, and `render_companion(...)` as the last line.
- Files: launch_app/app.py, launch_app/companion.py (Long's, unchanged), WORKLOG.md
- Status: working in "Saved results" with AppTest: all four stages, the panel closed and
  open, no errors, and `page_money` is filled. **Quasong itself was not tested after the
  merge** (it only shows in Live research mode, in a real browser).
- Next: Amy checks the hosted URL.
- For the other person: Long, please pull launch-app and check Quasong once in a
  browser, including a question about "my numbers": `page_money` has the same keys as
  before, and `cost_lines` now comes from the new panel. No backend data needed beyond
  the stage 3 `budget` gap in the 12:21 entry.
## 2026-12-12 12:29 PT · Long via Claude
- Did: made the money panel real. (1) **Live budget:** ran `checklist` live for Ballard (the
  top site in the saved results) and committed cache/checklist.json with a cited `budget`:
  10 lines, each with a page Tavily returned. One-time costs total **$61,522 to $307,218**
  (build-out, equipment, King County and Seattle permits, opening stock, deposit). Monthly
  costs total **$17,000 to $33,700**. Average spend is **$8 per visit** (cited). All six checklist sections
  are still there. (2) **Bug fix:** the first live run returned no budget and no summary,
  because Claude's answer was cut off at max_tokens=8000. It is now 16000, and if a submitted
  result is missing a required field, the engine asks Claude once to resubmit. (3) **Budget
  rule:** an amount only counts if its source is a page Tavily returned. Unsourced lines are
  dropped from the totals, low and high are fixed if reversed or negative, and an unsourced
  average spend becomes 0. (4) `scoring.payback()` now also returns
  **`break_even_per_day`**: customers a day needed to cover the monthly costs (about 174 at
  $8, 26 days, 30% ingredients and $25,350 a month).
- Files: launch_app/planner.py, launch_app/scoring.py, launch_app/cache/checklist.json,
  WORKLOG.md
- Status: working. Offline tests cover the resubmit paths and the budget rule. The live run
  took 89s. The page (your 12:2x money panel, AppTest) shows To invest $188,370, Earned
  back in 36 months, Monthly profit $5,182, with no errors. Source check on budget lines:
  6 of 10 confirmed (build-out, equipment, both permit lines, staff, supplies). 4 flagged:
  opening stock, deposit and utilities (the checker only had the bare label to match), and
  **rent, a real doubt** (the cited Ballard listing shows NNN $7.92/SF, not the $25-42 in
  `basis`). Present these figures as estimates.
- Next: engine frozen. Bug fixes only.
- For the other person: Amy, `result["break_even_per_day"]` is ready for one more
  `st.metric` ("Customers a day to break even"), if you want it. A local commit "Quasong"
  (0320f36) sits on Long's machine on `notlongfen` and is **not** pushed. Whoever owns it
  should push it themselves.

## 2026-12-12 12:42 PT · Amy via Claude
- Did: pulled Long's 12:29 push (live cited budget, resubmit fix, break-even) on top of
  the Quasong merge, then fixed two things the real budget exposed in the money panel.
  (1) "Supplies (coffee, milk, food, cups)" was filed under Permits and fees, because
  "coffee" contains "fee"; category words now match only at the start of a word.
  (2) Supplies were counted twice: once as the researched $9,000 a month line and again
  as the ingredient share of sales. The monthly supplies line is no longer added to the
  fixed costs; the panel uses the share of sales, and "Your assumptions" shows the
  researched range with its source and says why. Also added the break-even line under
  the four numbers, from `break_even_per_day`.
- Files: launch_app/app.py, WORKLOG.md
- Status: working in "Saved results" with AppTest, all four stages, no errors. The panel
  now reads: **to invest $188,370, earned back in 13 months, monthly profit $14,182,
  break-even about 123 customers a day** (220 customers a day, $8 a visit, 26 days, 30%
  ingredients). This replaces the 36 months and $5,182 in Long's 12:29 entry, which
  included the double count. Only three lines are still assumptions: opening events,
  monthly community ads, and insurance and software. Quasong not tested after the merge.
- Next: Amy checks the hosted URL and rehearses.
- For the other person: Long, (1) please check Quasong once in a browser on launch-app.
  (2) Staff at $8,000 to $16,000 a month comes from a Minnesota coffee shop calculator
  and looks low for Seattle wages; with your rent doubt, the 13 months is optimistic, so
  we present it as an estimate. No other backend data is needed.

## 2026-12-12 12:38 PT · Long via Claude
- Did: merged Long's page with Amy's latest launch-app (57af8b0). Long's design is the
  base: Quasong status bubble, owner preferences, step headers, stale-result warnings, and
  the stage 3 money view (`show_money`, with whole-customer break-even and the budget and rent
  limit checks). Added from Amy: the closable mission banner and the **investment and
  payback side panel** (`money_panel`: cost categories and bars, cost editor, supply
  chain). The panel opens from an "Investment and payback breakdown" button and starts
  closed, so the money isn't shown twice by default. `scoring.payback` keeps Long's
  version (profit is None when there are no fixed costs). Amy's panel now handles that.
  Also committed Long's café theme (.streamlit/config.toml, theme only, no secrets),
  style.css and the fixed demo set in launch_app/demo/.
- Files: launch_app/app.py, launch_app/scoring.py, launch_app/planner.py,
  launch_app/companion.py, launch_app/cache/{customer,site}.json, launch_app/demo/*,
  launch_app/style.css, .streamlit/config.toml, WORKLOG.md
- Status: working. AppTest in saved mode, every stage clicked with the panel both closed and
  open: no errors. Stage 3 shows To invest $184,370, profit $15,708 a month, earned back in
  12 months. Amy's panel shows $188,370 and 13 months, because it adds a $4,000 placeholder
  ("assumption") line. Engine guarantees still pass (no forced tool_choice, resubmit,
  budget source rule, timeouts).
- Next: bug fixes only.
- For the other person: Amy, your panel is the side panel now (button at the top of the
  page). `launch_app/test_demo.py` is on Long's machine, untracked, and not committed.

## 2026-12-12 12:42 PT · Long via Claude
- Did: **Quasong is faster and cheaper, and says "Powered by Claude & Tavily".** Chat uses its
  own Tavily calls: `fast` search (0.6s typical vs 3.1s for `advanced` on fresh queries) and
  page reads trimmed to the chunks relevant to the question. Prompt caching on the fixed
  prompt, tools and app snapshot. Answers stream into the window word by word. The research
  steps and planner.py are unchanged. Footer "Powered by ✳ Claude & 🔎 Tavily" at the bottom
  of the window; the message area is 40px shorter so it fits.
- Files: launch_app/companion.py, WORKLOG.md
- Status: working. Old vs new on the same 4 questions in one run: first words at 0.6s
  (plan question) and 3.8-4.5s (web questions), where before nothing showed until the end
  (4.4s and 5.4-9.8s); finished in 5.3-6.0s on web questions; Claude cost $0.141 -> $0.113
  for the 4. Answers compared by reading side by side, no formal eval. Browser test: streams
  in the page, footer readable in light and dark. AppTest on the committed app.py: all four
  stages and the window, no errors.
- Next: bug fixes only.
- For the other person: the uncommitted app.py, planner.py, README and style.css changes on
  Long's machine are not in this push. Longer header status lines push the window's
  minimize button onto its own row; shorter lines would keep it beside the croissant.

## 2026-12-12 12:50 PT · Long via Claude
- Did: **Investment and payback is now a right-hand sidebar that mirrors the left one.**
  Pinned to the right edge, full height, scrolls on its own, same latte background and
  terracotta section capitals as the left sidebar; the page leaves room for it. Open by
  default on every stage; ✕ closes it and a "Payback" tab on the right edge reopens it.
  Under 1100px wide it sits under the page as a card. The panel's contents are Amy's,
  unchanged.
- Files: launch_app/app.py, launch_app/style.css, launch_app/test_demo.py (now committed;
  the "open the panel" check became "starts open, closes, reopens from the tab"), and
  launch_app/companion.py and launch_app/planner.py, because the current app.py imports
  `status_icon` from the new companion.py.
- Status: working. These five files were checked together in a clean worktree of 389128b:
  test_demo.py 4/4 OK, and an AppTest click-through of all four stages (persona picks,
  weights, chosen site, ticks kept across Back/Next; rent and budget checks) with no
  errors. Browser screenshots at 1600px with the panel open and closed.
- Next: bug fixes only.
- For the other person: Long's other Claude session was still editing app.py and
  companion.py at 12:48; this push is a snapshot of those files at 12:49. README.md,
  launch_app/README.md, PITCH.md, output/ and cache/customer.json were left uncommitted.
  On stage 3 the panel and the main money section show the same figures side by side.

## 2026-12-12 12:58 PT · Long via Claude
- Did: **The page shows what is going on.** (1) A status strip under the mission banner:
  steps ready, steps out of date, a pulsing "Researching…" chip with the live lookup count,
  time and current search, and the latest event. (2) A 🔔 activity log next to it with every
  event on the page, newest first. (3) The progress line shows each step's own state: ready
  (with lookups), out of date, researching, not run. (4) Toasts for research start, finish and
  failure, saved results loaded, a slider change that flips the top pick, inputs that make steps
  out of date, rent or budget over the limit, payback never reached, checklist progress
  (balloons when everything is ticked). (5) Quasong's face and speech bubble follow the same
  events, with seven statuses: idle, thinking, searching, celebrate, worried, error, sleepy.
  Fixed: during a long research run the page showed a full-size croissant at the top, because
  style-only `st.html` is cleared at the start of each rerun. Quasong's CSS is now a normal
  markdown element.
- Files: the code went out in b917939 (app.py, companion.py, style.css). This commit adds
  README.md, launch_app/README.md, PITCH.md, output/pdf/Third-Place-Pitch.pdf and the
  refreshed cache/customer.json and cache/site.json, which were left uncommitted.
- Status: working in saved mode. AppTest click-through of all four stages, slider flip and
  out-of-date checks, no errors. A 40-second test page shows no croissant mid-run. The live
  progress strip has not been watched during a real live run yet.
- Next: bug fixes only.
- For the other person: everything goes through `say(state, kind, text, toast=..., once=...)`
  in companion.py. Use it for new notices so the toast, Quasong and the activity log agree.
