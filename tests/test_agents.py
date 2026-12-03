"""Offline tests of the verification and decision logic, using a scripted model."""
import pytest

from kaya_agents.bid_leveling import level_bids
from kaya_agents.compliance import check_compliance
from kaya_agents.documents import Document, cite
from kaya_agents.schemas import (RawBid, RawCondition, RawFinding, RawFindings,
                                 RawRequirement, RawRequirements, RawScopeLine,
                                 RunStats, ScopeItem)
from kaya_agents.service import resolve


class Scripted:
    def __init__(self, *replies):
        self.replies, self.stats = list(replies), RunStats(model="scripted")

    def generate(self, prompt, schema):
        reply = self.replies.pop(0)
        assert isinstance(reply, schema)
        return reply


SCOPE = [ScopeItem(id="S1", description="Freight")]


def bid(name, price, status="included", quote="Freight is included.", adder=None):
    text = f"Vendor {name}\nTotal price: USD {price:,}\nFreight is included.\nFreight excluded, add USD 500."
    raw = RawBid(
        bidder=name, bidder_quote=f"Vendor {name}", currency="USD", base_price=price,
        base_price_quote=f"Total price: USD {price:,}", conditions=[],
        scope=[RawScopeLine(scope_id="S1", status=status, quote=quote, confidence=0.95,
                            adder_price=adder,
                            adder_quote="Freight excluded, add USD 500." if adder else None)])
    return Document(f"{name}.txt", [text]), raw


def run(*bids):
    return level_bids([d for d, _ in bids], SCOPE, Scripted(*[r for _, r in bids]))


def test_citation_gives_line_and_rejects_partial_numbers():
    doc = Document("d", ["a\nRating: 650 kA here"])
    assert cite(doc, "Rating: 650 kA").line == 2
    assert cite(doc, "Rating: 65") is None
    assert cite(doc, "Rating: 700 kA") is None


def test_adder_changes_the_winner():
    result = run(bid("Aaa", 1000, "excluded", "Freight excluded, add USD 500.", 500),
                 bid("Bbb", 1200))
    assert result.bids[0].leveled_total == 1500
    assert result.recommended_bidder == "Bbb"


def test_invented_quote_is_not_trusted():
    result = run(bid("Aaa", 1000, quote="Freight is free of charge."), bid("Bbb", 1200))
    assert result.bids[0].scope[0].status == "unclear"
    assert result.recommended_bidder is None
    assert result.status == "needs_human_review"
    assert result.questions_for_vendors


def test_wrong_price_is_rejected():
    doc, raw = bid("Aaa", 1000)
    raw.base_price = 100
    result = run((doc, raw), bid("Bbb", 1200))
    assert result.bids[0].base_price is None and result.recommended_bidder is None


def test_unverified_condition_forces_review():
    doc, raw = bid("Aaa", 1000)
    raw.conditions = [RawCondition(summary="x", quote="Not in the document")]
    result = run((doc, raw), bid("Bbb", 1200))
    assert result.status == "needs_human_review"


@pytest.mark.parametrize("claimed,expected", [("deviates", "deviates"), ("complies", "unclear")])
def test_numeric_check_overrules_model(claimed, expected):
    spec = Document("s", ["Rating shall be minimum 65 kA."])
    sub = Document("p", ["Rating offered: 50 kA"])
    llm = Scripted(
        RawRequirements(requirements=[RawRequirement(
            id="R1", text="rating", quote="Rating shall be minimum 65 kA.",
            operator=">=", value=65, unit="kA")]),
        RawFindings(findings=[RawFinding(
            requirement_id="R1", status=claimed, quote="Rating offered: 50 kA",
            value=50, unit="kA", explanation="e", confidence=0.9)]))
    assert check_compliance(spec, sub, llm).findings[0].status == expected


def test_skipped_requirement_is_reported():
    spec = Document("s", ["Bus shall be copper."])
    result = check_compliance(spec, Document("p", ["Nothing relevant"]),
                              Scripted(RawRequirements(requirements=[])))
    assert result.uncovered_spec_lines and result.status == "needs_human_review"


def test_path_escape_blocked(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_ROOT", str(tmp_path))
    with pytest.raises(ValueError, match="outside"):
        resolve("../secret.txt")
