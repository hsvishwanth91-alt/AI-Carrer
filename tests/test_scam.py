import pytest
from pydantic import ValidationError

from modules.job_scam_detector import rules, service
from modules.job_scam_detector.schemas import ScamRequest

SCAM = ("URGENT hiring! Work from home, earn Rs 5000 per day, no experience needed. Pay refundable security deposit of "
        "Rs 2500 as registration fee. Send Aadhaar and bank account details. Interview on WhatsApp +91 9876543210. "
        "Apply immediately: http://bit.ly/abc123 Limited seats only.")
GENUINE = ("Software Engineering Intern at Acme Technologies. You will develop REST APIs in Python and write SQL queries, "
           "work with the backend team and write unit tests. Requirements: pursuing B.Tech in CS, knowledge of Git. "
           "Stipend: Rs 25,000 per month. Apply via https://acme.com/careers. Selection includes two technical interviews.")


def ids(report):
    return {s.id for s in report.signals}


def test_obvious_scam_is_high_with_evidence():
    r = service.assess(ScamRequest(job_description=SCAM, company_name="Acme Technologies",
                                   recruiter_contact="hr.acme@gmail.com", application_url="http://bit.ly/abc123"))
    assert r.risk_category == "High" and r.risk_score >= 60
    assert {"upfront_fee", "sensitive_info", "urgency", "free_email", "short_link"} <= ids(r)
    fee = next(s for s in r.signals if s.id == "upfront_fee")
    assert fee.evidence and fee.explanation
    assert all(s.evidence and s.explanation for s in r.signals)  # every signal explained and evidenced


def test_genuine_posting_is_low_and_nothing_is_claimed_verified():
    r = service.assess(ScamRequest(job_description=GENUINE, company_name="Acme Technologies", recruiter_contact="talent@acme.com"))
    assert r.risk_category == "Low" and r.risk_score < 30
    assert r.verified_facts == []
    assert any("not verification" in n for n in r.unverified_notes)
    assert "not proof" in r.final_assessment.lower() or "does not mean" in r.final_assessment.lower()


def test_report_never_declares_company_fraudulent():
    r = service.assess(ScamRequest(job_description=SCAM))
    text = (r.final_assessment + " " + r.disclaimer).lower()
    assert "not proof" in text and "not a finding about any company" in text
    assert "is a scam" not in text and "this company is fraudulent" not in text


@pytest.mark.parametrize("text,sig", [
    ("Pay a training fee of Rs 3000 before joining the program for this role.", "upfront_fee"),
    ("Please share your bank account number and OTP to process your offer.", "sensitive_info"),
    ("Guaranteed income with daily payouts for students, no experience required high salary.", "unrealistic_pay"),
    ("Reply within 2 hours or lose this slot. Only 3 vacancies left, act now.", "urgency"),
    ("No interview required, instant selection, joining letter sent after payment.", "unusual_process"),
    ("Your job is to receive payments on behalf of the company and forward to clients, also buy gift cards.", "work_scheme"),
])
def test_individual_text_signals(text, sig):
    assert sig in {s.id for s in rules.check_text_rules(text)}


def test_email_checks():
    sigs, facts, _ = rules.check_email("jobs@gmail.com", "Acme")
    assert sigs[0].id == "free_email" and facts
    sigs, _, _ = rules.check_email("hr@totally-different.com", "Acme Technologies Pvt Ltd")
    assert "domain_mismatch" in {s.id for s in sigs}
    sigs, _, notes = rules.check_email("hr@acme.com", "Acme Technologies Pvt Ltd")
    assert not sigs and notes
    assert rules.check_email("", "Acme") == ([], [], [])


def test_link_checks_never_fetch_and_flag_shorteners_and_ip(monkeypatch):
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network used")))
    sigs, facts = rules.check_links("see http://192.168.4.5/apply and https://bit.ly/x", "", "")
    assert {"ip_link", "short_link"} <= {s.id for s in sigs}
    assert all("not opened" in f for f in facts)


def test_salary_mismatch_only_for_entry_level():
    assert rules.check_salary("Fresher role, earn Rs 2,00,000 per month")
    assert rules.check_salary("Internship paying Rs 150000 per month")
    assert rules.check_salary("Senior engineer paying Rs 150000 per month") is None
    assert rules.check_salary("Intern stipend Rs 20000 per month") is None


def test_score_bounds_and_categories():
    assert rules.categorise(29) == "Low" and rules.categorise(30) == "Medium"
    assert rules.categorise(59) == "Medium" and rules.categorise(60) == "High"
    r = service.assess(ScamRequest(job_description=SCAM, recruiter_contact="a@gmail.com", application_url="http://bit.ly/q"))
    assert 0 <= r.risk_score <= 100


def test_single_weak_signal_stays_low():
    out = rules.analyse(GENUINE + " Contact hr@gmail.com", "Acme Technologies", "hr@gmail.com")
    assert out["category"] == "Low"


def test_input_validation():
    with pytest.raises(ValidationError):
        ScamRequest(job_description="short")
    with pytest.raises(ValidationError):
        ScamRequest(job_description=GENUINE, application_url="javascript:alert(1)")
    with pytest.raises(ValidationError):
        ScamRequest(job_description=GENUINE, application_url="http://a b.com")


def test_ai_summary_does_not_change_score_and_failure_is_tolerated():
    from ai_engine import AIRequestError
    from ai_engine.base import AIResponse, LLMProvider

    class Good(LLMProvider):
        is_configured = True
        def generate(self, prompt, **kw):
            assert "do not state or imply that the company" in prompt
            return AIResponse("Summary text", "f", "m", 1)

    class Bad(Good):
        def generate(self, prompt, **kw):
            raise AIRequestError("quota")

    req = ScamRequest(job_description=SCAM)
    base = service.assess(req, None)
    with_ai = service.assess(req, Good())
    failed = service.assess(req, Bad())
    assert base.risk_score == with_ai.risk_score == failed.risk_score
    assert with_ai.ai_summary == "Summary text"
    assert failed.ai_summary is None and "unavailable" in failed.ai_summary_status
