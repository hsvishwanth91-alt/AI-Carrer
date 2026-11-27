"""Transparent, rule-based scoring for job/internship posting risk.

Every signal has: an id, a weight (points added to the 0-100 score), a category, a plain-language
explanation, and the exact text evidence that triggered it. The final score is the capped sum of
triggered weights, so a user can always trace *why* a score is what it is.

Nothing here opens links, resolves DNS or contacts any external service. The checks are purely textual,
which means they can only produce *indicators*, never verified facts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

FREE_EMAIL_DOMAINS = frozenset({
    "gmail.com", "yahoo.com", "yahoo.in", "yahoo.co.in", "outlook.com", "hotmail.com", "live.com",
    "rediffmail.com", "aol.com", "protonmail.com", "proton.me", "icloud.com", "mail.com", "ymail.com",
    "zoho.com", "gmx.com",
})
URL_SHORTENERS = frozenset({
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "cutt.ly", "rb.gy",
    "shorturl.at", "tiny.cc", "rebrand.ly",
})
SUSPICIOUS_TLDS = frozenset({"xyz", "top", "click", "work", "gq", "tk", "ml", "cf", "ga", "buzz", "icu", "rest", "monster"})
MESSAGING_PLATFORMS = ("whatsapp", "telegram", "signal app", "wechat")

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@([A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"')]+", re.I)
IP_HOST_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    category: str
    weight: int
    explanation: str
    patterns: tuple[str, ...]


@dataclass
class Signal:
    id: str
    title: str
    category: str
    weight: int
    explanation: str
    evidence: list[str] = field(default_factory=list)


# --- text pattern rules -------------------------------------------------------------------------------
RULES: tuple[Rule, ...] = (
    Rule("upfront_fee", "Asks you to pay money", "payment", 30,
         "Legitimate employers do not charge candidates to apply, interview, train or start work. "
         "This is the single strongest scam indicator.",
         (r"\b(registration|application|processing|security|refundable|training|onboarding|joining|kit|"
          r"verification|interview|admin)\s+(fee|fees|charge|charges|deposit|amount)\b",
          r"\b(pay|deposit|transfer|send)\b[^.\n]{0,40}\b(rs\.?|inr|usd|\$|₹)\s?\d",
          r"\b(rs\.?|inr|₹|\$)\s?\d[\d,]*\s*(/-)?\s*(as|for|towards)\s+(registration|training|security|deposit|kit|processing)",
          r"\bpay(ment)?\s+(first|before|upfront|in advance)\b",
          r"\brefundable\s+deposit\b")),
    Rule("sensitive_info", "Requests sensitive personal or financial details", "sensitive_data", 25,
         "Employers should not need bank logins, card numbers, OTPs or ID numbers before a formal offer "
         "and onboarding process.",
         (r"\b(aadhaar|aadhar|pan\s*card|passport\s*(copy|number|scan)|ssn|social security)\b",
          r"\b(bank\s+(account|details|login|password|statement)|account\s+number|ifsc|credit\s*card|debit\s*card|"
          r"card\s+number|cvv|otp|upi\s*pin|net\s*banking)\b",
          r"\bsend\b[^.\n]{0,30}\b(id\s*proof|identity\s*(proof|document)|photo\s*id)\b")),
    Rule("unrealistic_pay", "Unrealistic pay or guaranteed income", "compensation", 20,
         "Very high pay for little or no skill, 'guaranteed' earnings, or daily payouts are common lures.",
         (r"\bearn\s+(up\s*to\s*)?(rs\.?|inr|₹|\$)?\s?\d[\d,]*\s*(/|per|a)\s*(day|daily|hour|week)\b",
          r"\b(guaranteed|assured)\s+(income|salary|job|placement|earnings|offer|stipend)\b",
          r"\b(100%|hundred percent)\s+(job\s+)?(guarantee|placement|selection)\b",
          r"\b(lakhs?|lacs?)\s+(per|a|/)\s*(month|week)\b[^.\n]{0,40}\b(no experience|freshers?|students?)\b",
          r"\bno\s+(experience|skills?|qualification)s?\s+(required|needed|necessary)\b[^.\n]{0,60}\b(high|huge|big)\s+(salary|pay|income|stipend)\b",
          r"\bget\s+rich\b|\bquick\s+money\b|\beasy\s+money\b")),
    Rule("urgency", "Pressure tactics or artificial urgency", "pressure", 15,
         "Scammers push you to act before you can check details.",
         (r"\b(apply|respond|reply|pay|confirm|register)\b[^.\n]{0,25}\b(immediately|today|within\s+\d+\s*(hours?|hrs?|minutes?)|asap|right\s+now)\b",
          r"\b(limited|only\s+\d+)\s+(seats?|slots?|vacanc(?:y|ies)|positions?)\b",
          r"\blast\s+(chance|date\s+today)\b|\bhurry\b|\boffer\s+(expires|valid)\b|\bact\s+now\b|\burgent(ly)?\s+hiring\b")),
    Rule("unusual_process", "Unusual recruitment procedure", "process", 18,
         "Hiring done only over chat apps, with no interview, or with instant selection is atypical for real employers.",
         (r"\b(no|without)\s+interview\b",
          r"\binstant(ly)?\s+(selection|selected|offer|joining|hiring)\b",
          r"\b(interview|selection|hiring|process)\b[^.\n]{0,40}\b(on|via|through|over)\s+(whatsapp|telegram)\b",
          r"\b(offer|joining)\s+letter\b[^.\n]{0,30}\b(after|once|before)\b[^.\n]{0,30}\b(pay|fee|deposit|payment)\b",
          r"\bselected\s+(without|based\s+only)\b|\bdirect\s+(joining|selection)\b|\bchat\s+(interview|based)\b")),
    Rule("work_scheme", "Describes tasks typical of fraud schemes", "responsibilities", 22,
         "Tasks such as receiving or forwarding payments, buying gift cards, or recruiting others to pay are "
         "associated with money-mule and pyramid schemes.",
         (r"\b(receive|process|forward|transfer)\b[^.\n]{0,25}\b(payments?|funds|money|cheques?|checks?)\b[^.\n]{0,25}\b(on behalf|for (the )?company|to (our )?clients?)\b",
          r"\bgift\s*cards?\b|\bcrypto(currency)?\s+(wallet|transfer)\b|\bwire\s+transfer\b",
          r"\b(refer|recruit|add)\b[^.\n]{0,25}\b(friends|members|people)\b[^.\n]{0,25}\b(earn|commission|bonus)\b",
          r"\b(like|subscribe|rate)\b[^.\n]{0,25}\b(videos?|products?|reviews?|posts?)\b[^.\n]{0,30}\b(earn|paid|income)\b",
          r"\b(data\s+entry|form\s+filling|copy\s*paste|typing)\s+(job|work)s?\b[^.\n]{0,50}\b(earn|income|salary|per)\b")),
)

VAGUE_PATTERNS = (r"\bany\s+(work|task|job)\b", r"\bsimple\s+(work|task|job)s?\b", r"\bwork\s+from\s+(home|anywhere)\b",
                  r"\bonline\s+(work|job|task)s?\b", r"\bpart[-\s]?time\b", r"\bno\s+(experience|skills?)\b")
CONCRETE_ROLE_WORDS = (r"\b(develop|develops|developer|engineer|design|analy[sz]e|analysis|python|java|react|sql|testing|"
                       r"research|marketing|content|machine learning|data science|frontend|backend|android|excel|"
                       r"communication|reporting to|requirements?|qualification|degree|b\.?tech|b\.?e\b|mba|b\.?sc)\b")
SALARY_RE = re.compile(
    r"(?:(?:rs\.?|inr|₹|\$)\s?(\d[\d,]*(?:\.\d+)?)\s*(k|lakhs?|lacs?)?)\s*(?:/|per|a)?\s*(day|daily|week|month|hour|hr|year|annum|pa)?",
    re.I)


def _snippet(text: str, start: int, end: int, pad: int = 40) -> str:
    s, e = max(0, start - pad), min(len(text), end + pad)
    out = " ".join(text[s:e].split())
    return ("..." if s > 0 else "") + out + ("..." if e < len(text) else "")


def _domain_of(url: str) -> str:
    raw = url if re.match(r"^[a-z][a-z0-9+.\-]*://", url, re.I) else "http://" + url
    try:
        return (urlparse(raw).hostname or "").lower()
    except ValueError:
        return ""


def normalise_company(name: str) -> str:
    stop = {"pvt", "ltd", "private", "limited", "inc", "llc", "technologies", "technology", "solutions",
            "services", "systems", "the", "and", "co", "corp", "corporation", "india", "global", "group"}
    words = re.findall(r"[a-z0-9]+", name.lower())
    core = [w for w in words if w not in stop]
    return "".join(core or words)


def _monthly_equivalent(amount: float, unit: str | None, period: str | None) -> float | None:
    if unit:
        u = unit.lower()
        amount *= 1000 if u == "k" else 100000
    p = (period or "month").lower()
    mult = {"day": 22, "daily": 22, "week": 4.3, "month": 1, "hour": 160, "hr": 160,
            "year": 1 / 12, "annum": 1 / 12, "pa": 1 / 12}.get(p)
    return amount * mult if mult else None


# --- individual checkers ------------------------------------------------------------------------------
def check_text_rules(text: str) -> list[Signal]:
    signals: list[Signal] = []
    for rule in RULES:
        evidence: list[str] = []
        for pat in rule.patterns:
            for m in re.finditer(pat, text, re.I):
                snip = _snippet(text, m.start(), m.end())
                if snip not in evidence:
                    evidence.append(snip)
                if len(evidence) >= 3:
                    break
            if len(evidence) >= 3:
                break
        if evidence:
            signals.append(Signal(rule.id, rule.title, rule.category, rule.weight, rule.explanation, evidence))
    return signals


def check_salary(text: str) -> Signal | None:
    """Flag very high pay for entry-level wording. Heuristic thresholds are intentionally conservative."""
    entry_level = re.search(r"\b(intern(ship)?|fresher|freshers|student|trainee|no experience|entry[-\s]?level)\b", text, re.I)
    if not entry_level:
        return None
    for m in SALARY_RE.finditer(text):
        try:
            amount = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        monthly = _monthly_equivalent(amount, m.group(2), m.group(3))
        if monthly and monthly >= 100000:
            return Signal(
                "salary_mismatch", "Pay looks very high for an entry-level role", "compensation", 18,
                "Compensation of roughly 1,00,000+ per month is rare for interns and freshers. "
                "This threshold is a rough heuristic, not proof: some roles do pay well.",
                [_snippet(text, m.start(), m.end())])
    return None


def check_vague_role(text: str) -> Signal | None:
    words = len(text.split())
    vague = [m for pat in VAGUE_PATTERNS for m in re.finditer(pat, text, re.I)]
    concrete = len(re.findall(CONCRETE_ROLE_WORDS, text, re.I))
    if (vague and concrete <= 1) or (words < 25 and concrete == 0):
        ev = [_snippet(text, vague[0].start(), vague[0].end())] if vague else [f"Only {words} words, no concrete skills or tasks named"]
        return Signal("vague_role", "Job responsibilities are poorly explained", "responsibilities", 12,
                      "Genuine postings usually name concrete tasks, required skills and a reporting context. "
                      "Vague text makes it impossible to judge what the work actually is.", ev)
    return None


def check_email(email_or_contact: str, company: str) -> tuple[list[Signal], list[str], list[str]]:
    """Returns (signals, observed_facts, unverified_notes)."""
    signals: list[Signal] = []
    facts: list[str] = []
    notes: list[str] = []
    emails = [m.group(0) for m in EMAIL_RE.finditer(email_or_contact or "")]
    if not emails:
        return signals, facts, notes
    em = emails[0]
    domain = em.split("@", 1)[1].lower()
    facts.append(f"Recruiter email domain as submitted: {domain}")
    cn = normalise_company(company) if company else ""
    if domain in FREE_EMAIL_DOMAINS:
        signals.append(Signal(
            "free_email", "Recruiter uses a free personal email domain", "contact", 15,
            "Most established companies recruit from a company domain. Small startups sometimes use free "
            "email, so this raises risk but does not prove fraud.", [em]))
        return signals, facts, notes
    tld = domain.rsplit(".", 1)[-1]
    if tld in SUSPICIOUS_TLDS:
        signals.append(Signal("odd_email_tld", "Recruiter email uses a TLD often seen in throwaway domains",
                              "contact", 10, f"The '.{tld}' ending is cheap and frequently abused, though also used legitimately.", [em]))
    if cn:
        label = domain.split(".")[0]
        flat_domain = re.sub(r"[^a-z0-9]", "", domain)
        if cn not in flat_domain and not (len(label) > 3 and label in cn):
            signals.append(Signal(
                "domain_mismatch", "Email domain does not appear to match the company name", "consistency", 15,
                f"The company is given as '{company}' but the email domain is '{domain}'. Subsidiaries, "
                "agencies and rebrands can explain this, so verify the link between them.", [f"{em} vs company '{company}'"]))
        else:
            notes.append("The email domain resembles the company name. This is only a text match: anyone can register "
                         "a look-alike domain, so it is not verification.")
    if re.search(r"(hr|jobs|careers|recruit|hiring)[-_.]?\d{3,}", em, re.I) or re.search(r"\d{4,}@", em):
        signals.append(Signal("odd_email_pattern", "Email address contains a long number string", "contact", 6,
                              "Auto-generated-looking addresses are slightly more common in mass scam mailings.", [em]))
    return signals, facts, notes


def check_links(text: str, application_url: str, company: str) -> tuple[list[Signal], list[str]]:
    """Static analysis of URL strings only. Links are never fetched."""
    signals: list[Signal] = []
    facts: list[str] = []
    urls = []
    if application_url:
        urls.append(application_url.strip())
    urls += [u.rstrip(".,;") for u in URL_RE.findall(text)]
    seen: set[str] = set()
    cn = normalise_company(company) if company else ""
    for u in urls:
        if u in seen:
            continue
        seen.add(u)
        host = _domain_of(u)
        if not host:
            continue
        facts.append(f"Link host (not opened): {host}")
        if host in URL_SHORTENERS:
            signals.append(Signal("short_link", "Link hides its destination (URL shortener)", "links", 12,
                                  "Shortened links make it impossible to see where you will land before clicking.", [u]))
        elif IP_HOST_RE.match(host):
            signals.append(Signal("ip_link", "Link points to a raw IP address", "links", 15,
                                  "Real employers almost always use a named domain.", [u]))
        elif u.lower().startswith("http://") and application_url and u == application_url.strip():
            signals.append(Signal("insecure_link", "Application link is not HTTPS", "links", 6,
                                  "Forms asking for personal data should use HTTPS.", [u]))
        if host.rsplit(".", 1)[-1] in SUSPICIOUS_TLDS and host not in URL_SHORTENERS:
            signals.append(Signal("odd_link_tld", "Link uses a TLD often seen in throwaway domains", "links", 8,
                                  "Cheap TLDs are used for both honest and abusive sites; treat as a mild indicator.", [u]))
        if re.search(r"(forms\.gle|docs\.google\.com/forms|typeform\.com|t\.me|wa\.me|chat\.whatsapp\.com)", u, re.I) \
                and application_url and u == application_url.strip():
            signals.append(Signal("generic_form_link", "Applications collected via a generic form or chat link", "links", 8,
                                  "Free forms and chat links are used by honest small teams too, but offer no proof the "
                                  "company controls them.", [u]))
        if cn and host.count("-") >= 2 and cn in re.sub(r"[^a-z0-9]", "", host):
            signals.append(Signal("lookalike_link", "Link host looks like a hyphenated imitation of the company name", "consistency", 10,
                                  "Look-alike domains with extra hyphens or words are a known imitation tactic.", [u]))
    return signals, facts


def check_missing_company(company: str, text: str) -> Signal | None:
    if not company.strip() and not re.search(r"\b(pvt\.?\s*ltd|inc\.?|llc|limited|technologies|solutions)\b", text, re.I):
        return Signal("no_company", "No identifiable company named", "unverified_claims", 10,
                      "The posting does not name an employer you can independently look up.",
                      ["No company name was supplied or found in the text"])
    return None


def check_claims(text: str) -> Signal | None:
    m = re.search(r"\b(government\s+(approved|authori[sz]ed|registered)|iso\s*certified|"
                  r"(ministry|govt\.?)\s+(approved|certified)|top\s+mnc|fortune\s*500|"
                  r"(google|amazon|microsoft|tcs|infosys|wipro|accenture)\s+(partner|authorised|authorized|tie[-\s]?up))\b", text, re.I)
    if m:
        return Signal("unverified_claim", "Prestige or approval claim that can't be verified from the text", "unverified_claims", 8,
                      "Claims of official approval or big-brand partnership are common in scam postings and are easy to "
                      "make. They are only worth anything if you can confirm them on the named authority's own site.",
                      [_snippet(text, m.start(), m.end())])
    return None


def check_contact_channel(text: str, contact: str) -> Signal | None:
    blob = f"{text}\n{contact}"
    m = re.search(r"\b(whatsapp|telegram|wechat|signal)\b[^.\n]{0,40}(\+?\d[\d\s\-]{7,})|(\+?\d[\d\s\-]{9,})[^.\n]{0,30}\b(whatsapp|telegram)\b", blob, re.I)
    if m:
        return Signal("chat_only_contact", "Contact is only via a chat-app number", "contact", 10,
                      "Recruiting entirely through personal chat numbers makes the recruiter harder to verify.",
                      [_snippet(blob, m.start(), m.end())])
    return None


# --- scoring ------------------------------------------------------------------------------------------
def categorise(score: int) -> str:
    if score >= 60:
        return "High"
    if score >= 30:
        return "Medium"
    return "Low"


def analyse(job_text: str, company: str = "", contact: str = "", url: str = "") -> dict:
    """Run every checker and combine. Returns a plain dict the service layer turns into a schema."""
    signals: list[Signal] = []
    facts: list[str] = []
    unverified: list[str] = []

    signals += check_text_rules(job_text)
    for fn in (check_salary, check_vague_role, check_claims):
        s = fn(job_text)
        if s:
            signals.append(s)
    s = check_missing_company(company, job_text)
    if s:
        signals.append(s)
    s = check_contact_channel(job_text, contact)
    if s:
        signals.append(s)

    es, ef, en = check_email(contact or job_text, company)
    signals += es
    facts += ef
    unverified += en
    ls, lf = check_links(job_text, url, company)
    signals += ls
    facts += lf

    # Deduplicate by id, keep highest-weight instance
    by_id: dict[str, Signal] = {}
    for sig in signals:
        if sig.id not in by_id or sig.weight > by_id[sig.id].weight:
            by_id[sig.id] = sig
    ordered = sorted(by_id.values(), key=lambda x: -x.weight)

    raw = sum(s.weight for s in ordered)
    # Several independent categories firing together is stronger evidence than one category repeated
    categories = {s.category for s in ordered}
    corroboration = 8 if len(categories) >= 4 else 4 if len(categories) == 3 else 0
    score = min(100, raw + corroboration)

    # A lone weak signal should not push a posting out of Low
    if len(ordered) == 1 and ordered[0].weight < 20:
        score = min(score, 25)

    return {
        "score": int(score),
        "category": categorise(int(score)),
        "signals": ordered,
        "raw_points": raw,
        "corroboration_bonus": corroboration,
        "categories_hit": sorted(categories),
        "observed_facts": facts,
        "unverified_notes": unverified,
    }
