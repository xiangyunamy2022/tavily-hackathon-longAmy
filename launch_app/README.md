# Local business launch planner

Our Build Day project (track 2, Main Street). Third Place helps a first-time owner find customers,
choose a site, budget for opening and plan a second location. Tavily gathers
live local evidence, Claude scores it, and the page ranks the options with the owner's own
weights. The full plan is in [`../PRD.md`](../PRD.md).

## Run

From the repo root, with `ANTHROPIC_API_KEY` and `TAVILY_API_KEY` in `.env`:

```bash
uv sync
uv run streamlit run launch_app/app.py     # the page
uv run launch_app/planner.py customer      # one step in the terminal: customer | site | checklist | expand
```

Without keys the page opens in "Saved results" mode with the Seattle café demo.
Run `uv run python -m unittest discover -s launch_app` for the offline regression tests.

## Files

| File | Owner | Purpose |
|---|---|---|
| `planner.py` | Long | Claude + Tavily research loop, prompts, and the result format (`RESULT_SCHEMAS`) |
| `scoring.py` | Long | Criteria, default weights, weighted ranking (no model calls) |
| `app.py` | Amy | Streamlit page |
| `sample_results/` | Amy | Made-up results in the agreed format, for building the page |
| `companion.py` | Long | Quasong, the in-app guide and live chat |
| `cache/` | | Latest live result per step |
| `demo/` | | Fixed Seattle research for the presentation |

## Demo backup

Saved results loads each step from `demo/`, falling back to `cache/` and then
`sample_results/` if a file is missing. Live runs only update `cache/`. Map tiles and
external sources may need a connection. The demo uses the team's research from
`08e3e34`, with Ballard rent based on the saved TenantBase neighborhood average.
The calculator charges ingredients once as a percentage of sales, so monthly costs
include only the fixed bills in the estimate. Adjust them for expenses the sources omit.

## Three-minute walkthrough

1. **0:00–0:45** Choose Saved results. Profile the café customers and open a community source.
2. **0:45–1:15** Score neighborhoods. Raise Cost from 25 to 60 to switch the top pick from
   Ballard to Columbia City. Reset and keep Ballard as the first site.
3. **1:15–1:45** Build the checklist. The saved estimates need 123 customers a day.
   Move from 120 to 130 to cross break-even. The estimate includes $1,500 a month in
   editable assumptions for local ads, community events, insurance and software.
   For the alternative scenario, set monthly running costs to $24,000.
   Use $10 spend, 26 days and 30% ingredients. The target becomes
   132. Moving from 130 to 140 changes a $340 monthly loss to a $1,480 profit.
4. **1:45–2:35** Open the permit checklist and tick an action. Optionally switch to
   Live research for Quasong's “Roast my plan” prompt, then return to Saved results.
5. **2:35–3:00** Show Lake City on the expansion map and close with the café's mission.
