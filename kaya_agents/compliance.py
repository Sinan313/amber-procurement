"""Spec compliance: extract requirements, check the submittal, verify both sides."""
from __future__ import annotations

import json
import operator
import re

from .documents import Document, cite, number_is_quoted
from .llm import LLM
from .schemas import ComplianceResult, Finding, RawFindings, RawRequirements

REVIEW_THRESHOLD = 0.7
UNVERIFIED_CAP = 0.3
OPS = {">=": operator.ge, "<=": operator.le, "==": operator.eq}
MANDATORY = re.compile(r"\b(shall|must|required|minimum|maximum)\b", re.IGNORECASE)


def _unit(unit: str | None) -> str:
    return "".join((unit or "").split()).casefold().rstrip(".")


def uncovered_lines(spec: Document, quotes: list[str]):
    covered = " ".join(" ".join(q.split()).casefold() for q in quotes)
    missed = []
    for page in spec.pages:
        for line in page.splitlines():
            text = " ".join(line.split())
            if MANDATORY.search(text) and text.casefold() not in covered:
                # Wrapped sentences may be covered by a longer quote.
                if not any(" ".join(q.split()).casefold() in text.casefold() for q in quotes):
                    found = cite(spec, text)
                    if found:
                        missed.append(found)
    return missed


def check_compliance(spec: Document, submittal: Document, llm: LLM) -> ComplianceResult:
    reqs = llm.generate(
        "List every checkable requirement in this specification, one per item, with "
        "unique ids R1, R2, ... and the exact quote (whole line where possible). For a "
        "single numeric limit also give operator, value and unit.\n\n" + spec.as_prompt(),
        RawRequirements).requirements
    if len({r.id for r in reqs}) != len(reqs):
        raise RuntimeError("Model returned duplicate requirement ids; run again.")

    answers = []
    if reqs:
        listing = json.dumps([r.model_dump() for r in reqs], indent=2)
        answers = llm.generate(
            "Check the submittal against each requirement. Return one finding per id: "
            "complies, deviates, missing (not addressed) or unclear. Quote the "
            "submittal exactly. For numeric requirements give the submitted value and "
            "its unit as written.\n\nRequirements:\n" + listing + "\n\n"
            + submittal.as_prompt(), RawFindings).findings

    findings: list[Finding] = []
    for req in reqs:
        spec_ev = cite(spec, req.quote)
        matches = [a for a in answers if a.requirement_id == req.id]
        reasons: list[str] = []
        sub_ev = None
        if len(matches) != 1:
            status, confidence, explanation = "unclear", 0.0, "No single answer from model"
            reasons.append(explanation)
        else:
            a = matches[0]
            status, confidence, explanation = a.status, a.confidence, a.explanation
            sub_ev = cite(submittal, a.quote)
            if status in ("complies", "deviates") and not sub_ev:
                status, confidence = "unclear", min(confidence, UNVERIFIED_CAP)
                reasons.append("Submittal quote not found")
            numeric = req.operator is not None and req.value is not None
            if numeric and status in ("complies", "deviates"):
                ok = (spec_ev is not None and number_is_quoted(req.value, spec_ev)
                      and a.value is not None and number_is_quoted(a.value, sub_ev)
                      and _unit(req.unit) == _unit(a.unit))
                if not ok:
                    status, confidence = "unclear", min(confidence, UNVERIFIED_CAP)
                    reasons.append("Numbers or units could not be checked automatically")
                else:
                    computed = "complies" if OPS[req.operator](a.value, req.value) else "deviates"
                    if computed != status:
                        status, confidence = "unclear", min(confidence, UNVERIFIED_CAP)
                        reasons.append(f"Model and numeric check disagree (check: {computed})")
        if not spec_ev:
            status, confidence = "unclear", min(confidence, UNVERIFIED_CAP)
            reasons.append("Spec quote not found")
        if status == "missing":
            reasons.append("Confirm the information is really absent")
        if confidence < REVIEW_THRESHOLD:
            reasons.append("Low confidence")
        findings.append(Finding(
            requirement_id=req.id, requirement=req.text, status=status,
            spec_evidence=spec_ev, submittal_evidence=sub_ev, explanation=explanation,
            confidence=round(confidence, 2), review_reasons=reasons,
            needs_human=bool(reasons) or status == "unclear"))

    missed = uncovered_lines(spec, [r.quote for r in reqs])
    if any(f.status == "deviates" and not f.needs_human for f in findings):
        status = "non_compliant"
    elif findings and not missed and all(
            f.status == "complies" and not f.needs_human for f in findings):
        status = "compliant"
    else:
        status = "needs_human_review"
    return ComplianceResult(
        spec=spec.name, submittal=submittal.name, status=status, findings=findings,
        uncovered_spec_lines=missed,
        confidence=min((f.confidence for f in findings), default=0.0),
        run=llm.stats.model_copy())
