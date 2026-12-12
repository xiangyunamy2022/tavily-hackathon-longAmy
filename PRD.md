# Local business launch app: product requirements

Dec 12, 2026 · @Amy

## Summary

The app helps someone open a neighborhood café and bakery that brings Seattle residents together in person, at a time when much socializing has moved online. It guides the owner from choosing a use case through opening and on to a second location. Every recommendation is scored against live web evidence and links to its sources.

- **Track:** Main Street (helping locals build a business and compete locally)
- **Required stack:** Claude and Tavily
- **Deadline:** submission at 1:00 pm on Saturday, December 12
- **Demo case:** a community social café and bakery in Seattle
- **Deliverable:** a working one-page web app and a short live demo

## Users and the problem

The primary user is someone planning their first local business who has no analyst or consultant to call on. A secondary user is an owner with one working shop who is deciding whether and where to open a second.

The facts they need are public but scattered across commercial listings, city permit pages, review sites, and local news. Chains pay teams to assemble that picture. An independent owner usually decides on instinct, or spends weeks researching by hand.

The app closes that gap by gathering the evidence in minutes and turning it into a ranked, explained recommendation.

## Owner journey

Opening a café and bakery takes eleven stages. The demo researches four of them live and covers six in one cited launch checklist.

| Stage | What the owner decides | In the demo |
| --- | --- | --- |
| 1. Choose a use case | What the café is for: community social café, bookstore café, quick coffee and breakfast, or afternoon tea | Chosen in the sidebar, then checked against evidence in Step 1 |
| 2. Find a site | Which neighborhood to open in | Step 2 (map), live research |
| 3. Know the customers | Who will come, and what nearby places fail to offer them | Step 1 (personas), live research |
| 4. Licenses and permits | Which approvals are needed and in what order | Step 3 checklist |
| 5. Space and menu | Layout and menu that suit the use case, such as shared tables and room for events | Step 3 checklist |
| 6. Suppliers and equipment | Where ingredients and equipment come from | Step 3 checklist |
| 7. Budget and funding | Startup costs and how to pay for them | Step 3 checklist |
| 8. Hiring and training | Who to hire before opening | Step 3 checklist |
| 9. Opening and community launch | First events and partnerships with local groups | Step 3 checklist |
| 10. Run and improve | Weekly ordering and what to change | Roadmap |
| 11. Expand | Where to open next and what to share across sites | Step 4, live research |

## User flow

The owner works through four steps on one page. Each step uses the result of the one before it.

**Inputs, entered once**

- Business type, such as café and bakery
- Use case: community social café, bookstore café, quick coffee and breakfast, or afternoon tea
- City, and two or three candidate neighborhoods

**Steps**

1. **Find the customers.** The app describes who will come as three composite persona cards, shows where the community already meets, and lists what existing places are missing according to their reviews. It then says how well the owner's use case fits and suggests a better one if the evidence points elsewhere.
2. **Find a site.** Using that customer profile, the app scores each candidate neighborhood and shows them on a map, with one score card per neighborhood and the top pick marked. The owner chooses the first site.
3. **Get a launch checklist.** The app produces a cited, tickable checklist for stages 4 to 9 of the journey: permits, space and menu, suppliers, budget, hiring, and a community launch.
4. **Expand to more sites.** Using the first site's profile, the app ranks other neighborhoods that resemble it and have thinner competition, and shows the owner's sites as a line of stops. It also advises what to share across sites, such as central baking and pooled ordering, and notes current supplier cost news.

The page is a step-by-step guide drawn as a metro line: one stop per step, one step on screen at a time, and a "Next step" button to move on.

Personas describe groups, never real individuals. They are built from public, community-level sources such as neighborhood associations, group and event listings, local news, and public forums. The app does not collect any person's name, username, or posts.

## Decision model

The app uses a weighted scoring model computed fresh on each request. Nothing is trained, because no outcome data exists yet.

| Criterion | What it measures | Evidence Tavily gathers | Default weight |
| --- | --- | --- | --- |
| Demand | Foot traffic and customer fit | Nearby offices, campuses, transit, events, demographics | 35% |
| Competition | How crowded the area is and what is missing | Similar businesses nearby and their reviews | 25% |
| Cost | Rent level and supplier access | Commercial listings and rent reports | 25% |
| Feasibility | Zoning and permit difficulty | City and county permit pages | 15% |

**Rules**

- Claude scores each candidate from 1 to 5 on every criterion and gives a one-sentence reason with a source link.
- Application code, not Claude, multiplies the scores by the weights and ranks the candidates, so the ranking is reproducible.
- The owner can change the weights with sliders, and the ranking updates without a new search.
- A criterion with no evidence is scored 3 and flagged as "no evidence found" rather than guessed.
- Step 4 takes the first site's profile as input, which is how the app carries forward what worked.

For the community social café use case, Demand also counts evidence of unmet need for places to gather, such as few community spaces nearby or strong turnout at local events.

## How Claude and Tavily are used

Tavily gathers the live local facts and Claude turns them into a decision. Both are used in every step.

| Step | Tavily search | Tavily extract | Claude |
| --- | --- | --- | --- |
| Find a site | Listings and rents, nearby competitors, development and closure news | Full text of city zoning and permit pages | Scores each neighborhood and explains the trade-offs |
| Customer profile | Demographics, foot traffic drivers, local events | Competitor review pages | Describes the likely customer and judges concept fit |
| Expand | Similar neighborhoods, supplier and ingredient price news | Pages for the strongest candidate areas | Ranks next sites and advises what to centralize |

Permit and zoning searches are limited to official city, county, and state sites. Market searches are open. Each fact shown to the owner carries the link Tavily returned for it.

## Requirements

**Must have for the demo**

- One page with the inputs and four step buttons
- Step 1 returns a score table for two or three neighborhoods, a ranked result, and source links
- Steps 2, 3 and 4 return a short written result with source links
- Scores come back from Claude as JSON, and the weighted total is computed in code
- Saved results for the demo case, so the demo still runs if the network fails

**Add if time allows**

- Weight sliders that re-rank without a new search
- A side-by-side answer without Tavily, to show what live evidence adds
- A visible list of the searches the app ran

**Out of scope today**

- Accounts, saved history, and deployment to a public URL
- Maps and charts
- The owner's own sales data and any trained forecasting model
- Cities other than Seattle and business types other than the demo case, which may work but are untested

## Technical design

The app is built on `quickstart/claude.py` from the starter repo, with a Streamlit front end. It needs only `ANTHROPIC_API_KEY` and `TAVILY_API_KEY` in `.env`.

The code is in the `launch_app/` folder on the `launch-app` branch of `xiangyunamy2022/tavily-hackathon-longAmy`. Without API keys the page opens in "Saved results" mode with made-up sample data, so the page can be built before the live calls work.

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit page: inputs, step buttons, sliders, results |
| `planner.py` | The tool-calling loop from the starter, with one system prompt per step |
| `scoring.py` | Weighted totals and ranking |
| `cache/` | Saved JSON results for the demo case |

**How a request runs**

1. `app.py` sends the inputs and the chosen step to `planner.py`.
2. Claude calls `tavily_search` and `tavily_extract` until it has evidence for every criterion, up to the starter's limit of six turns.
3. Claude returns JSON: for each candidate, a score, a reason, and a source link per criterion, plus a short summary.
4. `scoring.py` applies the weights and `app.py` shows the table and summary.

**Setup notes**

- Streamlit is already added on the `launch-app` branch. Run the page from the repo root with `uv run streamlit run launch_app/app.py`.
- The starter's default model is `claude-sonnet-5-5`. Confirm with the hosts whether the challenge expects a specific model.
- Each step makes several searches and can take a minute or more, so the page shows progress while it waits.

## Plan for the last hour

The last hour goes to the two things that matter most to an owner: the mission, and the money. Everything else is cut.

| Item | Decision | Why |
| --- | --- | --- |
| Mission shown first on every stage, as a closable banner | Done | It is the point of the product: more in-person time between neighbors |
| Investment and payback panel, closable, on every stage | Done | Answers "how much do I invest, and when do I earn it back" with an editable cost breakdown and a supply chain list |
| Cited cost figures from Step 3 | Only if a fix takes under ten minutes | Two live runs returned no figures; the panel works without them on marked assumptions |
| Shorter pages: headline numbers first, detail on click | Do | The live results are rich but too long to present |
| Public URL on Streamlit Community Cloud | Only after the rehearsal | The laptop demo is the one that counts; a passcode protects live research |
| Federal, state, local tags on permits | Cut | Small gain, and it needs another live run |
| Foot-traffic heat map | Cut | Needs paid location data |
| iOS app | Cut | Not possible today; the URL opens in a phone browser |

**Mission banner**

- Every stage opens with a banner that reads "Meet in person." followed by the goal of the chosen use case.
- The owner can close it with ✕ and bring it back with "Show mission".

**Investment and payback panel**

- The panel sits on the right of every stage and can be closed with ✕ and reopened with one button. With the inputs sidebar and the mission banner, the page has three parts the owner can close as needed.
- Four numbers stay at the top: to invest, earned back in, monthly profit, and in-person visits a month. The last one ties the money back to the mission.
- The cost breakdown is an editable table grouped into build-out and equipment, permits and fees, rent, labor, ingredients and materials, utilities, advertising, and other. The owner can change any line and add named lines of their own.
- A bar chart shows where the money goes each month.
- A supply chain list shows where ingredients and equipment come from, using the suppliers researched in Step 3 and the supplier cost news from Step 4.
- Application code computes monthly profit and the months needed to earn back the investment. Claude does not do the arithmetic.
- **Known gap:** Step 3 is meant to return cited cost figures, but in two live runs on December 12 it returned none. Until that is fixed, every cost line is a starting assumption, marked as such in the table, for the owner to replace.
- The result is a simple estimate, not financial advice.

**Schedule to submission**

- **By 12:10:** pull the new code and run Step 3 live once, so the saved results include the budget.
- **12:10 to 12:30:** rehearse the demo twice. No new features after 12:30.
- **12:30 to 12:45:** record the backup video; deploy the URL if there is time.
- **12:45 to 1:00:** final README check and submission.

## Team and task split

The work is split by file so that Long and Amy never edit the same thing. The two halves meet at one agreed JSON format. Swap the roles if the other fit is better.

| Person | Owns | Tasks |
| --- | --- | --- |
| Long | The engine: `planner.py` and `scoring.py` | Get both API keys working and run the starter's smoke test. Build the Claude and Tavily loop with one prompt per step. Build the weighting and ranking. Tune prompts until all three steps return cited results. |
| Amy | The product: `app.py`, the demo, and the submission | Build the Streamlit page with inputs, step buttons, sliders, and the results table. Pick the three demo neighborhoods and check the results make sense. Save backup results, record the backup video, and write the README and submission. |

**The contract between the two halves**

`planner.py` returns JSON holding, for each neighborhood, a score, a reason, and a source link per criterion, plus a summary. Agree on this format before writing code. Amy builds the page against a hand-written sample of it, so the page is not blocked while the live calls are being built.

**Checkpoints**

- **11:00:** keys work, and the sample JSON shows on the page
- **11:45:** Step 1 runs live end to end, and the two halves are connected
- **12:15:** all four steps work
- **12:30:** no new features; Amy does the backup and submission while Long fixes bugs only

**Working in the repo**

- Use one shared branch in `xiangyunamy2022/tavily-hackathon-longAmy` and pull before each push.
- Keep `.env` out of commits.

## Build schedule

The plan leaves the last 30 minutes for the backup and the submission, with no new features after 12:30.

| Time | Work | Done when |
| --- | --- | --- |
| 10:40–11:00 | Set both API keys, run `uv sync`, run the starter's smoke test | The starter prints a cited answer |
| 11:00–11:45 | Step 1 end to end: prompt, JSON scores, weighted ranking, plain page | A ranked table appears for the demo case |
| 11:45–12:15 | Steps 2, 3 and 4, reusing the same loop with new prompts | All four steps return results |
| 12:15–12:30 | Sliders, source links, page cleanup | The page is presentable |
| 12:30–12:45 | Save results for the demo case and record a backup video | The demo runs with the network off |
| 12:45–1:00 | README and submission | Submitted |

If Step 1 is not working by 12:00, drop Step 4 and present a three-step app.

## Demo script and success criteria

The demo follows one owner from an idea to a second location in about three minutes.

1. Enter "café and bakery", the community social café use case, and three Seattle neighborhoods.
2. Run Step 1 and show the ranked table, then open one source link to prove the evidence is live.
3. Move the cost slider up and show the ranking change.
4. Run Step 2 and read the customer profile and the gap competitors leave.
5. Run Step 3 and show the launch checklist, then Step 4 for the recommended second neighborhood and what to centralize.
6. Close with the roadmap: connecting the owner's sales data so the app learns from results.

**The build succeeds if**

- All four steps return a result for the demo case
- Every score has a reason and a working source link
- The ranking changes when the weights change
- The demo runs from saved results without the network

## Risks and roadmap

| Risk | Mitigation |
| --- | --- |
| Rent and demographic figures on public pages are approximate or dated | Show the source and its date beside each figure, and present scores as estimates |
| Claude returns malformed JSON | Claude submits results through a tool with a fixed format, and the app fills any missing field |
| A step takes too long on stage | Use saved results and show the live run only for Step 1 |
| Venue network or API credits fail | Saved results and a recorded backup video |
| Judges ask where the training data came from | State plainly that this is evidence-based scoring, with learning on the roadmap |

**After the hackathon**

- Connect the owner's sales data so recommendations use real volumes.
- Update demand estimates as sales arrive, and treat site and stocking choices as a contextual bandit once enough outcomes exist.
- Add a weekly ordering brief driven by events, weather, closures, and supplier prices.
- Add supplier sourcing for multi-site owners, including coffee bean prices and shipping risk.

**Open questions**

- What are the judging criteria and the submission format?
- What is the app's name?
- Which three neighborhoods make the best demo case?
