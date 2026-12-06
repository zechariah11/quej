# Extraction eval

How well does Quej read a saved post? This folder holds labelled cases and the
numbers that answer that question. Run it before you change the prompt, the
model, the effort level or the parser, and compare.

```bash
cd server
uv run quej eval ../eval/cases                 # parser only: free, offline
uv run quej eval ../eval/cases --ai            # parser + Claude, as captures are read
uv run quej eval ../eval/cases --ai --min-dates 0.97   # fail below the Phase 0 bar
```

`--ai` needs `QUEJ_ANTHROPIC_API_KEY` and costs API credits: about one
extraction call per case.

## What's here

- `cases/text.json` has 22 made-up captions written to cover the shapes
  Seoul posts take: full and short dates, year rollover, "until" posts, ticket-open
  lines, lineups, split hours, closing days, prices, booking. The parser is
  tuned against them, so they are a regression check, **not** a measure of
  real accuracy.
- `cases/private/` is where your real cases go. Git ignores it, so
  screenshots of other people's posts stay on your machine.

## Adding real cases (the Phase 0 bar: 50+ real captures, ≥ 95 % dates)

1. Save the screenshot into `cases/private/`, e.g. `cases/private/jazz-1.jpg`.
2. Next to it, write `cases/private/jazz-1.json`:

   ```json
   {
     "id": "jazz-1",
     "captured_on": "2026-12-06",
     "images": ["jazz-1.jpg"],
     "text": "the caption, if you'd have shared it too",
     "expect": {
       "kind": "happening",
       "start": "2026-12-11",
       "end": "2026-12-13",
       "sessions": [{ "date": "2026-12-11", "start": "20:30" }],
       "venue": ["클럽 에반스", "Club Evans"],
       "price_krw": 15000
     }
   }
   ```

3. Label only what the post itself says. Leave a field out and it isn't
   scored. Use `null` for "the post gives no date".

### Fields

| Field | Example | Scored as |
|---|---|---|
| `kind` | `"happening"` or `"place"` | exact |
| `start`, `end` | `"2026-12-10"`, `null` | exact; **dates** = every labelled date in the case right |
| `hours` | `[{"days": "tue-sun", "open": "11:00", "close": "19:00"}]` | the real week: "11–21, closed Tue" equals "Wed–Mon 11–21"; `"02:00"` after `"19:00"` means past midnight |
| `closed` | `"mon"`, `"mon,tue"`, `"none"` | the set of weekly closing days |
| `venue` | `"DDP"` or a list of accepted names | either name contains the other, ignoring spaces and case |
| `price_krw`, `is_free` | `15000`, `true` | exact |
| `booking` | `"ticketed"`, `"reservation_required"`, `"first_come"`, … | exact |
| `sessions` | `[{"date": "2026-12-20", "start": "19:00"}]` | the set of start times |

`captured_on` matters: posts say "12.27" without a year, and the year is
worked out from the day you saved them.

Cases with images are skipped without `--ai`, since nothing else reads images.
