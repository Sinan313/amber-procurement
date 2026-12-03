"""Harder set: multi-page PDF bids, fine-print exclusions, priced options, unit mismatch."""
import json
from pathlib import Path

from kaya_agents.service import run_compliance, run_level_bids

D = "data/hard"
key = json.loads(Path("eval/answer_key_hard.json").read_text())
Path("output").mkdir(exist_ok=True)


def score(label, pairs):
    right = sum(got == want for _, got, want in pairs)
    print(f"{label}: {right}/{len(pairs)}")
    for name, got, want in pairs:
        if got != want:
            print(f"  {name}: got {got!r}, expected {want!r}")


bids = run_level_bids(f"{D}/scope.json", [f"{D}/{n}" for n in key["bids"]])
score("Base prices", [(b.file, b.base_price, key["bids"][b.file]["base"]) for b in bids.bids])
score("Scope status", [(f"{b.file} {s.scope_id}", s.status, key["bids"][b.file]["scope"][s.scope_id])
                       for b in bids.bids for s in b.scope])
score("Award", [("recommended", "Foxtrot" in (bids.recommended_bidder or ""), True)])
print("Status:", bids.status, "| vendor questions:", len(bids.questions_for_vendors))

comp = run_compliance(f"{D}/spec.txt", f"{D}/submittal.txt")
found = {str(f.spec_evidence.line): f.status for f in comp.findings if f.spec_evidence}
score("Compliance", [(f"spec line {n}", found.get(n), want)
                     for n, want in key["compliance_by_spec_line"].items()])
for label, run in (("Bid leveling", bids.run), ("Compliance", comp.run)):
    print(f"{label}: {run.model}, {run.calls} calls, {run.seconds}s, "
          f"list-price estimate ${run.estimated_cost_usd:.5f}")
Path("output/bids_hard.json").write_text(bids.model_dump_json(indent=2))
Path("output/compliance_hard.json").write_text(comp.model_dump_json(indent=2))
