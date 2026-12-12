# Backend data the page needs

For Long. The page (`app.py`) calls one function and draws whatever it returns:

```python
run_step(step, inputs, on_event=None) -> dict      # in planner.py
```

If a field below is missing or has the wrong shape, the page breaks or shows a blank, so
please keep these names. The exact schemas are `RESULT_SCHEMAS` in `planner.py`, and
`sample_results/*.json` has one made-up example of each.

## Inputs the page sends

| Key | Sent to | Example |
|---|---|---|
| `business` | all steps | "Café and bakery" |
| `concept` | all steps | "Community social café" (a key of `USE_CASES`) |
| `city` | all steps | "Seattle, WA" |
| `neighborhoods` | all steps | ["Capitol Hill", "Ballard", "Columbia City"] |
| `profile` | site, expand | text summary of the customer step's result |
| `neighborhood` | checklist, expand | the first site the owner chose |

## What each step must return

### 1. `customer` (drawn as persona cards and lists)

- `summary`: 3-4 sentences
- `personas`: 3 items, each `label`, `who`, `wants`, `gathers_now`, `reach`, `source`.
  Groups only, never a real individual: no names, usernames or posts.
- `community_signals`: list of `{text, source}`; where locals already meet
- `traffic_drivers`: list of `{text, source}`
- `competitor_gaps`: list of `{text, source}`
- `customers`: 2-4 one-line strings (fallback if personas are empty)
- `concept_fit`: `{score 1-5, reason}`
- `suggested_concept`: string

### 2. `site` (drawn as a labelled map and one card per neighborhood)

- `candidates`: one per neighborhood, each
  - `name`
  - `lat`, `lon`: numbers, approximate centre. **Without these the pin is not drawn.**
  - `scores`: all four of `demand`, `competition`, `cost`, `feasibility`, each
    `{score 1-5 integer, reason, source, evidence}`. 5 is always good for the owner.
    No evidence means `score: 3, evidence: false, source: ""`.
- `summary`: what separates the neighborhoods. No winner; the page ranks with the sliders.

### 3. `checklist` (drawn as tickable sections)

- `sections`: six, in this order, each `{stage, items}`: Licenses and permits; Space and
  menu; Suppliers and equipment; Budget and funding; Hiring and training; Opening and
  community launch. `items` is a list of `{text, source}`; `source: ""` shows as
  "general guidance".
- `budget`: `{lines, average_spend, average_spend_source}`. Each line is
  `{label, kind: "one_time" | "monthly", low, high, basis, source}` in US dollars. Lines
  with no researched figure are left out. The page sums them and computes payback in
  `scoring.payback()`; the owner can change every number.
- `summary`

### 4. `expand` (drawn as a site line, a map and cards)

- `candidates`: three new neighborhoods, same shape as in `site`, including `lat`/`lon`
- `centralize`: list of one-line strings
- `supplier_notes`: list of `{text, source}`
- `summary`

## Added to every result by `run_step`

`meta`: `{step, inputs, model, searches: [{tool, input}], generated_at}`. The page shows
the search list and the inputs. Each live result is also saved to `cache/<step>.json`.

## Rules the page relies on

- Every `source` is a URL that Tavily actually returned, or `""`. The page links it as is.
- `on_event(text)` is called once per search so the page can show progress.
- `run_step` raises an exception on failure; the page shows the message.

## What would help most from the backend now

1. One live run of each step with the demo inputs, with the time it took.
2. Whether 8 turns (`MAX_TURNS`) is enough to cover every criterion and all six sections.
3. Whether sources come back as real, relevant pages (official sites for permits).
4. Speed: if a step takes over two minutes, try `search_depth="basic"` or fewer results.
