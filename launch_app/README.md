# Local business launch planner

Our Build Day project (track 2, Main Street). It guides a first-time owner through three
decisions: where to open, who the customers are, and where to expand next. Tavily gathers
live local evidence, Claude scores it, and the page ranks the options with the owner's own
weights. The full plan is in [`../PRD.md`](../PRD.md).

## Run

From the repo root, with `ANTHROPIC_API_KEY` and `TAVILY_API_KEY` in `.env`:

```bash
uv sync
uv run streamlit run launch_app/app.py     # the page
uv run launch_app/planner.py customer      # one step in the terminal: customer | site | checklist | expand
```

Without keys the page still opens in "Saved results" mode and shows made-up sample data, so
the page can be built before the live calls work.

## Files

| File | Owner | Purpose |
|---|---|---|
| `planner.py` | Long | Claude + Tavily research loop, prompts, and the result format (`RESULT_SCHEMAS`) |
| `scoring.py` | Long | Criteria, default weights, weighted ranking (no model calls) |
| `app.py` | Amy | Streamlit page |
| `sample_results/` | Amy | Made-up results in the agreed format, for building the page |
| `cache/` | | Last live result per step. Commit these as the demo backup |

## Demo backup

Run each step live once for the demo inputs. Each run saves `cache/<step>.json`. Switching
the sidebar to "Saved results" then replays them with no network.
