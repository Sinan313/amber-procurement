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
`.env.example` lists the settings; the code reads environment variables and does not load `.env` itself.

## Run
```bash
pytest                       # offline, no key needed
python -m kaya_agents level --scope data/sample/scope.json data/sample/bid_a.txt data/sample/bid_b.txt data/sample/bid_c.txt
python -m kaya_agents comply --spec data/sample/spec.txt --submittal data/sample/submittal.txt
python eval/evaluate.py      # accuracy, time and cost on the sample set
```

## Connect over MCP (stdio)
```json
{"mcpServers": {"amber-procurement": {
  "command": "/absolute/path/to/.venv/bin/python",
  "args": ["-m", "kaya_agents.mcp_server"],
  "env": {"GEMINI_API_KEY": "your-key", "DATA_ROOT": "/absolute/path/to/amber-procurement"}
}}}
```

## Models, cost, speed
- Default model: `gemini-3.5-flash-lite` (change with `GEMINI_MODEL`).
- Calls per run: one per bid; two per compliance check.
- Each result reports tokens, seconds and an estimated list-price cost. The default prices
  ($0.30 / $2.50 per million input / output tokens) come from third-party listings:
  confirm them on https://ai.google.dev/gemini-api/docs/pricing before submitting.
- Measured results: **TODO, paste the output of `python eval/evaluate.py`.**

## Data
`data/sample/` is synthetic, written for this project. Vendors are fictional placeholders and
values are not from any real product or project. The free API tier may use prompts to improve
Google's products, so never send confidential client data.

## Limitations
- No OCR: scanned PDFs are rejected. Complex PDF tables may extract poorly.
- A verified quote proves the text exists, not that the model read it correctly.
- Confidence is a heuristic (model self-rating, capped when checks fail), not calibrated.
- Conditions the model overlooks are not detected; a person should read the bids before award.
- The sample set is small and written by the authors; it does not show real-world accuracy.
