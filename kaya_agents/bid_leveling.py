"""Bid leveling: the model reads each bid; Python verifies and does the maths."""
from __future__ import annotations

import json

from .documents import Document, cite, number_is_quoted
from .llm import LLM
from .schemas import (BidLevelingResult, Condition, LeveledBid, RawBid, ScopeItem,
                      ScopeResult)

REVIEW_THRESHOLD = 0.7
UNVERIFIED_CAP = 0.3


def _prompt(bid: Document, scope: list[ScopeItem]) -> str:
    items = json.dumps([s.model_dump() for s in scope], indent=2)
    return f"""Read one vendor bid against the common scope list.

For EVERY scope id return one line:
- included: the bid says it is in the base price
- excluded: the bid says it is excluded, by others, or priced separately
- unclear: wording is conditional or ambiguous
- not_found: the bid does not mention it
Give the exact supporting quote. If a separate price is stated for that item, give
adder_price and a quote containing that number.
Also return the bidder name, currency, base price (each with a quote), and every
condition, assumption or qualification that could change price, schedule or risk.

Scope list:
{items}

{bid.as_prompt()}"""


def level_bid(doc: Document, scope: list[ScopeItem], llm: LLM,
              plugs: dict[str, float] | None = None) -> LeveledBid:
    plugs = plugs or {}
    raw = llm.generate(_prompt(doc, scope), RawBid)
    reasons: list[str] = []

    name_ev = cite(doc, raw.bidder_quote)
    if not name_ev or raw.bidder.casefold() not in name_ev.quote.casefold():
        name_ev = None
        reasons.append("Bidder name could not be verified in the document")

    price_ev = cite(doc, raw.base_price_quote)
    base = raw.base_price
    if base is None or not price_ev or not number_is_quoted(base, price_ev):
        reasons.append("Base price missing or not verified")
        base, price_ev = None, None
    if not raw.currency:
        reasons.append("Currency not stated")

    by_id: dict[str, list] = {}
    for line in raw.scope:
        by_id.setdefault(line.scope_id, []).append(line)

    results: list[ScopeResult] = []
    for item in scope:
        lines = by_id.get(item.id, [])
        result = ScopeResult(scope_id=item.id, description=item.description,
                             required=item.required, status="not_found", confidence=0.0)
        if len(lines) != 1:
            result.status = "unclear"
            result.review_reasons.append(
                "Model gave no answer" if not lines else "Model gave conflicting answers")
        else:
            line = lines[0]
            result.status, result.confidence = line.status, line.confidence
            result.evidence = cite(doc, line.quote)
            if line.status != "not_found" and not result.evidence:
                result.status = "unclear"
                result.confidence = min(result.confidence, UNVERIFIED_CAP)
                result.review_reasons.append("Supporting quote not found in the bid")
            if line.adder_price is not None:
                ev = cite(doc, line.adder_quote)
                if ev and line.adder_price >= 0 and number_is_quoted(line.adder_price, ev):
                    result.adder_price, result.adder_evidence = line.adder_price, ev
                    result.adder_source = "bid"
                else:
                    result.review_reasons.append("Separate price could not be verified")
        if result.status != "included":
            if result.adder_price is None and item.id in plugs:
                result.adder_price, result.adder_source = plugs[item.id], "user"
            if item.required:
                result.review_reasons.append(f"Required item is {result.status}")
        elif result.confidence < REVIEW_THRESHOLD:
            result.review_reasons.append("Low model confidence")
        results.append(result)

    conditions = []
    for cond in raw.conditions:
        ev = cite(doc, cond.quote)
        if ev:
            conditions.append(Condition(summary=cond.summary, evidence=ev))
        else:
            reasons.append(f"Unverified condition, check the bid: {cond.summary}")

    # A total is complete only if every required item is included or has a price.
    gaps = [r for r in results if r.required and (
        r.status in ("unclear", "not_found") and r.adder_source != "user"
        or r.status == "excluded" and r.adder_price is None)]
    low = [r for r in results if r.required and r.status == "included"
           and r.confidence < REVIEW_THRESHOLD]
    total = None
    if base is not None:
        total = base + sum(r.adder_price or 0 for r in results if r.required and (
            r.status == "excluded" or r.status != "included" and r.adder_source == "user"))
    complete = total is not None and bool(raw.currency) and not gaps and not low
    if gaps:
        reasons.append("Unpriced or unresolved scope: " + ", ".join(r.scope_id for r in gaps))
    if low:
        reasons.append("Low-confidence scope: " + ", ".join(r.scope_id for r in low))

    confidences = [r.confidence for r in results if r.required] or [0.0]
    confidence = min(confidences)
    if base is None or not name_ev:
        confidence = min(confidence, UNVERIFIED_CAP)
    return LeveledBid(
        file=doc.name, bidder=raw.bidder, bidder_evidence=name_ev,
        currency=raw.currency.upper().strip() if raw.currency else None,
        base_price=base, base_price_evidence=price_ev, leveled_total=total,
        total_is_complete=complete, scope=results, conditions=conditions,
        review_reasons=reasons, confidence=round(confidence, 2))


def price_floor(bid: LeveledBid) -> float | None:
    """The least this bid can cost: base plus prices the vendor states for exclusions."""
    if bid.base_price is None:
        return None
    return bid.base_price + sum(
        r.adder_price or 0 for r in bid.scope
        if r.required and r.status == "excluded" and r.adder_source == "bid")


def recommend(bids: list[LeveledBid]) -> tuple[str | None, str]:
    """Deterministic award rule. Returns (bidder or None, reason)."""
    if len(bids) < 2:
        return None, "Need at least two bids to compare."
    if len({b.currency for b in bids}) != 1 or bids[0].currency is None:
        return None, "Currencies differ or are missing; convert them before comparing."
    if len({b.bidder.casefold() for b in bids}) != len(bids):
        return None, "Two bids carry the same bidder name; check for revisions."
    complete = [b for b in bids if b.total_is_complete]
    if not complete:
        return None, "No bid has a complete, verified total. Resolve the vendor questions."
    best = min(complete, key=lambda b: b.leveled_total)
    for other in bids:
        if other is best or other.total_is_complete:
            continue
        # Buyer allowances are estimates, so they do not raise the floor.
        floor = price_floor(other)
        if floor is None or floor <= best.leveled_total:
            return None, (f"{other.bidder} is incomplete and could be cheaper than "
                          f"{best.bidder}; a person needs to resolve it.")
    if sum(b.leveled_total == best.leveled_total for b in complete) > 1:
        return None, "Lowest complete totals are tied; a person needs to decide."
    return best.bidder, (f"Lowest complete leveled total: {best.currency} "
                         f"{best.leveled_total:,.2f}. Price only; review the conditions.")


def level_bids(docs: list[Document], scope: list[ScopeItem], llm: LLM,
               plugs: dict[str, dict[str, float]] | None = None) -> BidLevelingResult:
    if not scope or len({s.id for s in scope}) != len(scope):
        raise ValueError("Scope list must be non-empty with unique ids")
    plugs = plugs or {}
    bids = [level_bid(d, scope, llm, plugs.get(d.name)) for d in docs]
    winner, reason = recommend(bids)
    questions = [
        f"{b.bidder} [{r.scope_id}]: Is '{r.description}' included? If not, please price it."
        for b in bids for r in b.scope
        if r.required and (r.status in ("unclear", "not_found")
                           or r.status == "excluded" and r.adder_source != "bid")
    ]
    chosen = next((b for b in bids if b.bidder == winner), None)
    clean = chosen is not None and not chosen.review_reasons and not chosen.conditions
    return BidLevelingResult(
        status="ready_for_approval" if clean else "needs_human_review",
        recommended_bidder=winner, recommendation_reason=reason, bids=bids,
        questions_for_vendors=questions,
        confidence=chosen.confidence if chosen else 0.0, run=llm.stats.model_copy())
