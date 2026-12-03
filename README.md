# Amber Procurement Specialists

Kaya AI Grand Challenge, Track 03 (Vertical Agents). Two specialists, callable over MCP.

| Agent | Input | Output |
|---|---|---|
| `level_bids` | scope list (JSON), vendor bids (PDF/TXT/MD/CSV) | leveled totals, exclusions, conditions, vendor questions, award recommendation or hand-off |
| `check_compliance` | spec, submittal | complies / deviates / missing / unclear per requirement, citing both |

## How it avoids made-up answers
- Every quote is searched for in the source file. Page and line numbers are computed by code.
- Prices must appear inside their quote. Totals and the award rule are plain Python.
- Single numeric limits are re-checked in code; disagreement with the model goes to a person.
- Spec lines with "shall", "must", etc. that were never extracted are listed.
- Unpriced scope is never estimated. Buyers may supply allowances, marked `adder_source: "user"`.

## Setup (Python 3.11+)
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
export GEMINI_API_KEY=your-key                      # PowerShell: $env:GEMINI_API_KEY="your-key"
```
Or copy `.env.example` to `.env` and put your key after `GEMINI_API_KEY=` (no quotes).
`.env` is git-ignored and overrides keys already set in the shell.

Windows PowerShell: use `.venv\Scripts\Activate.ps1` and run each command on its own line
(no `&&`). If `pip` is blocked, use `python -m pip install -e ".[dev]"`.

## Run
```bash
pytest                       # offline, no key needed
python -m kaya_agents level --scope data/sample/scope.json data/sample/bid_a.txt data/sample/bid_b.txt data/sample/bid_c.txt
python -m kaya_agents comply --spec data/sample/spec.txt --submittal data/sample/submittal.txt
python eval/evaluate.py      # easy sample set
python eval/evaluate_hard.py # harder set: PDF bids, fine print, priced options, unit mismatch
```

## Connect over MCP (stdio)
```json
{"mcpServers": {"amber-procurement": {
  "command": "/absolute/path/to/.venv/bin/python",
  "args": ["-m", "kaya_agents.mcp_server"],
  "env": {"GEMINI_API_KEY": "your-key", "DATA_ROOT": "/absolute/path/to/amber-procurement"}
}}}
```
On Windows use the full path to `.venv\Scripts\python.exe`.

## Models, cost, speed
- Model: `gemini-3.5-flash-lite` (change with `GEMINI_MODEL`).
- Calls per run: one per bid; two per compliance check.
- Each result reports tokens, seconds and an estimated list-price cost. The default prices
  ($0.30 / $2.50 per million input / output tokens) come from third-party listings:
  confirm them on https://ai.google.dev/gemini-api/docs/pricing before relying on them.
- Measured results: see below.

## Measured results
Model: `gemini-3.5-flash-lite` (free tier). Both sets are small, synthetic and written by the
authors; the answer keys were written before running and not tuned afterwards.

| Set | Base prices | Scope status | Award | Compliance |
|---|---|---|---|---|
| Easy (3 text bids, 8-line spec) | 3/3 | 16/18 | correct (no forced award) | 8/8 |
| Hard (3 PDF bids, 12-line spec) | 3/3 | 23/24 | correct (Foxtrot) | 12/12 |

Misses: all 3 are scope lines where the model's answer differed from the key. Two ("unclear"
for freight at cost, startup at day rates) are arguable and safe. One is a real error: a capped
inclusion (one crane lift, extra at cost) was read as "included". The result was still routed
to a person.

Time and cost per run: bid leveling 6 to 66 s for 3 bids (free-tier rate limits vary),
compliance 3 to 7 s. List-price estimate about $0.005 per run (free on the free tier).
Reproduce with `python eval/evaluate.py` and `python eval/evaluate_hard.py`.

## Data
`data/sample/` and `data/hard/` are synthetic, written for this project. Vendors are fictional
placeholders and values are not from any real product or project. The hard-set PDFs were
generated with a script. The free API tier may use prompts to improve Google's products, so
never send confidential client data.

## Limitations
- No OCR: scanned PDFs are rejected. Complex PDF tables may extract poorly.
- A verified quote proves the text exists, not that the model read it correctly.
- Confidence is a heuristic (model self-rating, capped when checks fail), not calibrated.
- Conditions the model overlooks are not detected; a person should read the bids before award.
- The sample sets are small and written by the authors; they do not show real-world accuracy.