"""Job scam assessment service: deterministic scoring first, optional LLM wording second.

The LLM never changes the score or category. It only rewrites the findings in plain language, and only when
a provider is configured. If it fails the report is still complete.
"""
from __future__ import annotations

import logging

from ai_engine import AIError, LLMProvider
from modules.job_scam_detector import rules
from modules.job_scam_detector.schemas import ScamReport, ScamRequest, SignalOut

logger = logging.getLogger(__name__)

DISCLAIMER = ("This is a risk estimate from text patterns, not a finding about any company or person. "
              "Nothing here has been confirmed with the company, a registry or the recruiter, and no link was opened. "
              "Do not accuse anyone based on this report; verify independently.")

BASE_STEPS = [
    "Find the company's official website yourself (search for it; do not use links from the posting) and look for "
    "this exact role on its careers page.",
    "Contact the company using the phone number or email listed on its official site and ask them to confirm the "
    "role and the recruiter's name.",
    "Search the recruiter's name on LinkedIn and check that they work at the company and that the profile has a real history.",
    "Check the company's registration in your country's official registry (for India: the MCA company search) "
    "and compare the registered name and address.",
    "Search the company name together with 'scam' or 'reviews', and treat results as leads to check, not as proof.",
    "Ask your college placement cell whether they know the company.",
]
SIGNAL_STEPS = {
    "upfront_fee": "Do not pay anything. Ask in writing why a fee is needed; genuine employers do not charge candidates.",
    "sensitive_info": "Do not share ID numbers, bank details, card details or OTPs before you have verified the employer "
                      "and received a formal offer through official channels.",
    "free_email": "Ask for an email from the company's own domain and confirm it matches the domain on the official website.",
    "domain_mismatch": "Compare the recruiter's email domain with the domain on the company's official website, "
                       "character by character.",
    "short_link": "Do not click the shortened link. Ask for the full address, or apply through the company's own careers page.",
    "ip_link": "Do not open the link. Apply only through the company's official careers page.",
    "unusual_process": "Insist on a proper interview through video call or in person and an offer letter on company letterhead "
                       "with verifiable contact details.",
    "work_scheme": "Do not handle money or gift cards on anyone's behalf. If a task involves moving money, treat it as unsafe.",
    "unrealistic_pay": "Ask for the salary or stipend structure in writing and compare it with similar roles on trusted job sites.",
    "urgency": "Take your time. A real employer will let you verify details first.",
}


def _steps_for(signal_ids: set[str]) -> list[str]:
    specific = [SIGNAL_STEPS[i] for i in SIGNAL_STEPS if i in signal_ids]
    return specific + BASE_STEPS


def _final_assessment(category: str, score: int, n: int, company: str) -> str:
    who = f"this posting from '{company}'" if company else "this posting"
    if category == "High":
        return (f"{n} warning indicator(s) were found in {who}, giving a risk score of {score}/100 (High). "
                "The text shares several features with known recruitment scams, so treat it with strong caution and do not "
                "pay or share sensitive data until the employer is independently verified. This is an indication, "
                "not proof that the employer is fraudulent.")
    if category == "Medium":
        return (f"{n} indicator(s) were found in {who} (score {score}/100, Medium). Some features deserve checking, "
                "but there are also plausible innocent explanations. Verify the employer and recruiter before sharing "
                "personal information.")
    if n == 0:
        return (f"No warning indicators were found in the text of {who} (score {score}/100, Low). "
                "Low risk from text analysis does not mean the offer is genuine: well-written scams exist, "
                "so still complete the verification steps.")
    return (f"Only minor indicators were found in {who} (score {score}/100, Low). "
            "Still, complete the verification steps before sharing personal information.")


def _uncertainty(req: ScamRequest, result: dict) -> list[str]:
    notes = [
        "Scoring uses keyword and pattern rules; it can miss scams that are carefully worded and can flag honest postings "
        "that use similar phrasing.",
        "No company registry, domain registration, reputation database or live website was consulted, so nothing about the "
        "company or recruiter is verified.",
        "Link checks look only at the text of the address. Links were not opened, resolved or scanned.",
    ]
    if not req.company_name:
        notes.append("No company name was given, so consistency checks between company and email/link were skipped.")
    if not req.recruiter_contact:
        notes.append("No recruiter contact was given, so email-domain checks were limited.")
    if len(req.job_description.split()) < 60:
        notes.append("The description is short, which limits how much can be assessed.")
    return notes


def _ai_summary(ai: LLMProvider, req: ScamRequest, result: dict) -> tuple[str | None, str]:
    if not ai.is_configured:
        return None, "skipped: no AI key configured (the score above does not depend on AI)"
    findings = "\n".join(f"- {s.title}: {s.explanation} Evidence: {s.evidence[:2]}" for s in result["signals"]) or "- none"
    prompt = (
        "You are helping a student assess a job posting. Below are findings from a rule-based checker. "
        "Write 3-5 plain sentences summarising them for a beginner. STRICT RULES: do not state or imply that the company "
        "is a scam or fraudulent; use words like 'indicator' and 'could'; do not claim anything was verified; do not invent "
        "facts not listed; do not change the score.\n"
        f"Risk score: {result['score']}/100 ({result['category']})\nFindings:\n{findings}"
    )
    try:
        text = ai.generate(prompt, temperature=0.2).text.strip()
        return text[:1500], "generated by AI from the rule findings (does not affect the score)"
    except AIError as exc:
        logger.warning("Scam AI summary failed: %s", exc)
        return None, f"unavailable: {exc}"


def assess(req: ScamRequest, ai: LLMProvider | None = None) -> ScamReport:
    result = rules.analyse(req.job_description, req.company_name, req.recruiter_contact, req.application_url)
    signals = result["signals"]
    ids = {s.id for s in signals}
    ai_text, ai_status = (None, "not requested")
    if req.use_ai_summary and ai is not None:
        ai_text, ai_status = _ai_summary(ai, req, result)
    return ScamReport(
        risk_score=result["score"],
        risk_category=result["category"],
        signals=[SignalOut(id=s.id, title=s.title, category=s.category, points=s.weight,
                           explanation=s.explanation, evidence=s.evidence) for s in signals],
        scoring_breakdown={
            "method": "Sum of triggered signal points, plus a corroboration bonus when several independent categories "
                      "fire, capped at 100. Low < 30, Medium 30-59, High >= 60.",
            "raw_points": result["raw_points"],
            "corroboration_bonus": result["corroboration_bonus"],
            "categories_triggered": result["categories_hit"],
        },
        verified_facts=[],
        observed_details=result["observed_facts"],
        unverified_notes=result["unverified_notes"],
        verification_steps=_steps_for(ids),
        final_assessment=_final_assessment(result["category"], result["score"], len(signals), req.company_name),
        uncertainty=_uncertainty(req, result),
        ai_summary=ai_text,
        ai_summary_status=ai_status,
        disclaimer=DISCLAIMER,
    )
