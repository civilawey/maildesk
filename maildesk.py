"""maildesk - a four-agent triage system for job-search email.

One file, standard library only, no keys. Run it, and it writes a small site:

    python maildesk.py --out _site

The seven components live in one place each: persona and knowledge at the top,
permissions in POLICY, tools in TOOLS, memory in Memory, reasoning in RuleBrain
(and LLMBrain if you set MAILDESK_BRAIN=llm), the four agents below, and the
rendering at the end.

Nothing is ever sent. mail.send is declared and denied on purpose.
"""
import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter

PERSONA = "# Persona: the voice of this system\n\nWho it writes as: a planning and project controls manager with 22+ years on large\nconstruction and infrastructure projects, currently on a major programme in Cairo.\n\nVoice rules\n- Calm, direct, short. A recruiter reads this between two meetings.\n- Confident without adjectives. No \"passionate\", no \"seasoned professional\", no exclamation marks.\n- Answer what was asked, then stop. No padding, no three-paragraph introductions.\n- Never apologise for applying. Never chase. One clear ask per email.\n- English for recruiters. Arabic only if the recruiter wrote in Arabic first.\n- Facts come from the knowledge base only. If a fact is missing, leave it out and\n  flag it for a human instead of inventing it.\n"

KNOWLEDGE = {
 "profile": {
  "name": "H. S.",
  "signature": "H. S.\nPlanning Manager | Project Control Manager\ncandidate@example.com | +00 000 000 0000",
  "title": "Project Control Manager",
  "titles_accepted": [
   "Project Controls Manager",
   "Planning Manager",
   "Senior Planning Manager",
   "Planning & Controls Manager"
  ],
  "banned_title_words": [
   "Engineer",
   "Scheduler",
   "Planner"
  ],
  "experience_years": 22,
  "current_employer": "a large contractor in Cairo",
  "current_role": "Project Control Manager",
  "notice_period": "one month",
  "sectors": "ports, metro and monorail, housing, substations and wastewater projects across Egypt, Oman, Libya and Saudi Arabia",
  "core_work": "Primavera P6 scheduling, cost and progress control, earned value, change management and monthly reporting",
  "tools": [
   "Primavera P6",
   "Earned Value Management",
   "Delay analysis and EOT",
   "Cost and cash-flow control",
   "Baseline and schedule health review"
  ],
  "languages": [
   "Arabic (native)",
   "English (professional)"
  ],
  "location": "Cairo, Egypt",
  "mobility": "open to relocation in the Gulf and Canada",
  "salary_policy": "never quote a number. Current CTC: available on request. Expected: negotiable.",
  "missing_facts": [
   "academic qualification and year",
   "passport upload (declined by default)"
  ],
  "availability_line": "I am available for a call or interview at short notice, including early morning or evening Cairo time."
 },
 "companies": {
  "companies": [
   {
    "name": "Company 35",
    "domains": [
     "company.example"
    ],
    "history": "Applied Project Control Manager and Lead Project Control Engineer, Dec 2026. Rejected on the Lead role; acknowledgement on the manager role."
   },
   {
    "name": "Company 24",
    "domains": [
     "company.example"
    ],
    "history": "Applied Project Controls Manager ref 302110, Dec 2026. Rejected for that requisition only."
   },
   {
    "name": "Company 46",
    "domains": [
     "company.example"
    ],
    "history": "Applied Project Control Manager Dubai, 26 Dec 2026; also rCompany 57tered in the Company 46 Talent Network the same day."
   },
   {
    "name": "Company 36",
    "domains": [
     "company.example"
    ],
    "history": "Applied Project Controls Opportunities ref 49892 (Frankfurt), Dec 2026."
   },
   {
    "name": "Company 04",
    "domains": [
     "company.example"
    ],
    "history": "Applied Planning and Scheduling Manager KSA ref 533754 (Riyadh Metro), 22 Dec 2026."
   },
   {
    "name": "Company 08",
    "domains": [
     "company.example"
    ],
    "history": "Two applications Dec 2026: Project Manager Rail and Transit, and Project Planning and Controls Manager."
   },
   {
    "name": "Company 01",
    "domains": [
     "company.example"
    ],
    "history": "Application received 25 Dec 2026."
   },
   {
    "name": "Company 03",
    "domains": [
     "company.example"
    ],
    "history": "Repeated application acknowledgements Dec 2026."
   },
   {
    "name": "Company 57",
    "domains": [
     "company.example"
    ],
    "history": "Applied Dec 2026."
   },
   {
    "name": "Company 47",
    "domains": [
     "company.example"
    ],
    "history": "Applied ref 358586 Stuttgart, Dec 2026."
   },
   {
    "name": "Company 09",
    "domains": [
     "company.example"
    ],
    "history": "Utility-scale solar role, Ivory Coast / Oman. Recruiter asked for candidate details 24 Dec 2026, unanswered."
   },
   {
    "name": "Company 10",
    "domains": [
     "company.example"
    ],
    "history": "Project Controls Manager KSA/Bahrain. Rejected 21 Dec 2026 for lack of desalination experience."
   },
   {
    "name": "Company 06",
    "domains": [
     "company.example"
    ],
    "history": "Libya projects. Told 22 Dec 2026 that applications go through their Company 21 page, not email."
   },
   {
    "name": "Company 48",
    "domains": [
     "company.example"
    ],
    "history": "Planning Manager application started but not submitted; last reminder 22 Dec 2026."
   },
   {
    "name": "Company 11",
    "domains": [
     "company.example"
    ],
    "history": "Planning Manager agribusiness, applied 25 Dec 2026."
   },
   {
    "name": "Company 05",
    "domains": [
     "company.example"
    ],
    "history": "Asked about the 2027 Rural Community Immigration Pilot intake, Dec [phone] stream closed."
   },
   {
    "name": "Company 58",
    "domains": [
     "company.example"
    ],
    "history": "Job board. Applications tracked there since Dec 2026."
   },
   {
    "name": "Company 21",
    "domains": [
     "company.example"
    ],
    "history": "Job board. Applications sent through it daily."
   }
  ],
  "platforms": []
 }
}


# ============================================================================
# from core/permissions.py
# ============================================================================
POLICY = {
    "mail.read":      {"allowed": True,  "scope": "read a local export of the mailbox"},
    "draft.write":    {"allowed": True,  "scope": "write draft files on this machine"},
    "memory.read":    {"allowed": True,  "scope": "read profile, companies, past runs"},
    "memory.write":   {"allowed": True,  "scope": "record what was seen and decided"},
    "mail.send":      {"allowed": False, "reason": "Sending is the owner's decision, not the system's. No send tool is wired."},
    "external.publish": {"allowed": False, "reason": "Nothing leaves this machine."},
    "contact.outreach": {"allowed": False, "reason": "Out of scope for the triage system."},
}


class PermissionDenied(Exception):
    pass


def require(action):
    rule = POLICY.get(action)
    if rule is None:
        raise PermissionDenied("unknown action: " + action)
    if not rule.get("allowed"):
        raise PermissionDenied(action + " blocked: " + rule.get("reason", ""))
    return True


def snapshot():
    return [{"action": k, "allowed": v.get("allowed"),
             "detail": v.get("scope") or v.get("reason", "")}
            for k, v in POLICY.items()]

# ============================================================================
# from core/tools.py
# ============================================================================
import json
import os




class ToolError(Exception):
    pass


class Tool:
    name = ""
    action = ""
    description = ""

    def __call__(self, **kw):
        require(self.action)
        return self.run(**kw)

    def run(self, **kw):
        raise NotImplementedError


class InboxSource(Tool):
    name = "inbox.read"
    action = "mail.read"
    description = "Read a local JSON export of the mailbox (read-only)."

    def run(self, path, limit=None):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        emails = data.get("emails", []) if isinstance(data, dict) else data
        return emails[:limit] if limit else emails


class DraftSink(Tool):
    name = "draft.write"
    action = "draft.write"
    description = "Write a draft to the drafts folder. Nothing is sent."

    def run(self, folder, name, text):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path


class MemoryWrite(Tool):
    name = "memory.write"
    action = "memory.write"
    description = "Persist run state to disk."

    def run(self, path, payload):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return path


class SendMail(Tool):
    name = "mail.send"
    action = "mail.send"
    description = "Send an email. Declared so the guardrail is visible; the policy blocks it."

    def run(self, **kw):
        raise ToolError("mail.send is blocked by policy")


TOOLS = {t.name: t for t in [InboxSource(), DraftSink(), MemoryWrite(), SendMail()]}


def call(tool_name, **kw):
    tool = TOOLS.get(tool_name)
    if tool is None:
        raise ToolError("no such tool: " + tool_name)
    return tool(**kw)

# ============================================================================
# from core/bus.py
# ============================================================================
import json
import os
import time


class Bus:
    def __init__(self, trace_path):
        self.trace_path = trace_path
        self.events = []

    def emit(self, agent, step, summary, **fields):
        event = {"t": time.strftime("%H:%M:%S"), "agent": agent,
                 "step": step, "summary": summary}
        event.update(fields)
        self.events.append(event)
        os.makedirs(os.path.dirname(self.trace_path), exist_ok=True)
        with open(self.trace_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event


class Memory:
    """Memory layer: profile, company history, and what previous runs learned."""

    def __init__(self, knowledge, state_path=None):
        self.knowledge_dir = None
        self.state_path = state_path
        self.profile = knowledge["profile"]
        comp = knowledge["companies"]
        self.companies = comp.get("companies", [])
        self.platforms = comp.get("platforms", [])
        self.state = {"threads": {}, "runs": [], "learned": {}}
        self._by_domain = {}
        for c in self.companies:
            for d in c.get("domains", []):
                self._by_domain[d.lower()] = c

    def company_for(self, domain, text):
        domain = (domain or "").lower()
        if domain in self._by_domain:
            return self._by_domain[domain]
        parts = domain.split(".")
        for i in range(len(parts) - 1):
            candidate = ".".join(parts[i:])
            if candidate in self._by_domain:
                return self._by_domain[candidate]
        low = (text or "")[:500].lower()
        for c in self.companies:
            if c["name"].lower() in low:
                return c
        return None

    def prior_contact(self, company):
        return company.get("history") if company else None

    def is_platform(self, domain):
        d = (domain or "").lower()
        return any(d == p or d.endswith("." + p) for p in self.platforms)

    def learn(self, key, label):
        if not key or label not in ("opportunity", "rejection"):
            return
        if "example" in key.lower():
            return
        key = key.split(".")[0].title() if "." in key else key
        bucket = self.state["learned"].setdefault(
            key, {"seen": 0, "opportunity": 0, "rejection": 0, "follow_up": 0, "spam": 0})
        bucket["seen"] += 1
        bucket[label] = bucket.get(label, 0) + 1

    def remember_thread(self, email_id, record):
        self.state["threads"][email_id] = record

    def record_run(self, summary):
        self.state["runs"].append(summary)
        self.state["runs"] = self.state["runs"][-20:]

    def save(self, tools):
        return None


# ============================================================================
# from core/brain.py
# ============================================================================
import json
import os
import re
import time
import urllib.error
import urllib.request

SIGNALS = {
    "rejection": [
        ("decided not to move forward", 8), ("not to move forward", 7),
        ("regret to inform", 7), ("has not selected", 6), ("not selected", 6),
        ("unfortunately", 4), ("other candidates", 5), ("position has been filled", 7),
        ("not shortlisted", 6), ("unsuccessful", 5), ("no longer under consideration", 7),
        ("we have decided", 3), ("not a match", 4), ("specifically looking for", 4),
        ("mandatory requirement", 2), ("keep your cv on file", 2),
        ("keep your details on file", 2),
    ],
    "opportunity": [
        ("interview", 6), ("schedule a call", 5), ("arrange a call", 5),
        ("would like to speak", 5), ("kindly share the following", 6), ("kindly share", 3),
        ("to evaluate your candidature", 6), ("shortlisted", 6),
        ("proceed further with your profile", 6), ("request for additional details", 4),
        ("your availability", 3), ("offer letter", 6), ("invite you", 3),
        ("discuss your application", 4), ("suitable for the role", 4),
    ],
    "follow_up": [
        ("application received", 5), ("we have received your application", 6),
        ("received your application", 5), ("thank you for your application", 4),
        ("thank you for applying", 4), ("automatic reply", 6), ("autoresponse", 6),
        ("out of office", 7), ("delivery status notification", 7), ("undeliverable", 7),
        ("couldn't be delivered", 6), ("being reviewed", 4),
        ("current status of your job applications", 5), ("not completed your application", 6),
        ("application incomplete", 6), ("submit your application", 3), ("talent network", 1),
        ("thank you for your interest", 2), ("تم إرسال استمارتك", 7),
        ("not part of our standard recruitment process", 6),
        ("via our official channels", 5), ("thank you for reaching out", 3),
    ],
    "spam": [
        ("unsubscribe", 3), ("job alert", 5), ("new jobs", 4), ("newsletter", 5),
        ("verification code", 7), ("security code", 7), ("confirmation code", 7),
        ("new sign-in", 5), ("new login", 5), ("webinar", 3), ("survey", 4),
        ("promotions", 3), ("you appeared in", 5), ("top employers", 5),
        ("your profile is looking great", 4), ("new account details", 4),
    ],
}

SIGNALS["rejection"] += [
    ("for this particular position", 3),
    ("we appreciate your interest and thank you for your time", 5),
    ("specifically looking for candidates", 5),
    ("we will keep your cv", 3),
]
SIGNALS["opportunity"] += [
    ("share your updated cv", 4), ("share your cv", 3), ("candidate details", 4),
    ("total work experience", 4), ("notice period:", 3),
]
SIGNALS["follow_up"] += [
    ("acknowledgement of receipt", 7), ("indeed application", 6),
    ("your recent job application", 6), ("application for the position of", 6),
    ("welcome to", 3), ("application has been submitted", 5),
    ("your application is being reviewed", 5), ("reference number", 2),
    ("job portal account", 6), ("account was created", 5),
]
SIGNALS["spam"] += [
    ("confirm your identity", 6), ("verify your email", 5), ("new device", 6),
    ("almost done setting up", 5), ("oauth application", 6), ("needs a", 4),
    ("jobs for you", 5), ("\u062a\u0646\u0628\u064a\u0647 \u0623\u0645\u0646\u064a", 7),
    ("\u062a\u0633\u062c\u064a\u0644 \u062f\u062e\u0648\u0644 \u062c\u062f\u064a\u062f", 7),
    ("\u0631\u0645\u0632 \u0627\u0644\u062a\u062d\u0642\u0642", 7),
]

ACK_SUBJECT = re.compile(
    r"(application received|thanks for applying|thank you for applying|"
    r"thanks for your application|application (status|received)|application for the position|"
    r"acknowledgement of receipt|we have received|\u062a\u0645 \u0625\u0631\u0633\u0627\u0644 \u0627\u0633\u062a\u0645\u0627\u0631\u062a\u0643)",
    re.I)

TITLES = [
    "Project Controls Manager", "Project Control Manager", "Planning and Scheduling Manager",
    "Planning & Controls Manager", "Planning and Project Controls Manager",
    "Senior Planning Manager", "Planning Manager", "Project Planning & Controls Manager",
    "Schedule Manager", "Project Manager", "Cost Controller", "Claims Specialist",
    "Lead Planner", "Planning Lead",
]

ROLE_PATTERNS = [
    r"career with [^–\-]+[–\-]\s*([A-Z][^–\n,]{3,70})",
    r"position of\s+([A-Z][^,\n]{3,70})",
    r"role of\s+([A-Z][^,\n]{3,70})",
    r"applying for (?:the )?(?:position of )?([A-Z][^,\n]{3,70})",
    r"application for\s+([A-Z][^,\n]{3,70})",
    r"vacancy\s+([A-Z][^,\n]{3,70})",
    r"role\s*[–\-:]\s*([A-Z][^,\n]{3,70})",
    r"(?:RE|R):\s*([A-Z][^–\n]{3,70})",
]

NEWSLETTER_MARKERS = ["beehiiv", "substack", "mailchimp", "convertkit", "ghost.io",
                     "newsletter", "sendgrid", "campaign-archive"]

STOP = [" at ", " role", " position", " (", " – ", " - "]


def _clean_role(text):
    role = re.sub(r"\s+", " ", text).strip(" .,-–:")
    for marker in STOP:
        idx = role.find(marker)
        if idx > 4:
            role = role[:idx]
    return role.strip(" .,-–:")[:70]


class RuleBrain:
    name = "rules-v1"
    kind = "deterministic, offline"

    def __init__(self, memory):
        self.memory = memory

    # ---------- classification ----------
    def _score(self, text):
        scores = {c: 0 for c in SIGNALS}
        hits = {c: [] for c in SIGNALS}
        for cls, pairs in SIGNALS.items():
            for phrase, weight in pairs:
                if phrase in text:
                    scores[cls] += weight
                    hits[cls].append(phrase)
        return scores, hits

    def classify(self, rec):
        subject = rec["subject"].lower()
        body = rec["body"].lower()
        body_scores, body_hits = self._score(body)
        subj_scores, subj_hits = self._score(subject)
        scores = {c: body_scores[c] + 0.6 * subj_scores[c] for c in SIGNALS}
        hits = {c: body_hits[c] + subj_hits[c] for c in SIGNALS}

        if ACK_SUBJECT.search(rec["subject"]):
            scores["follow_up"] += 8
        if re.match(r"\s*(auto(response|matic reply|reply)|autoresponse)", rec["subject"], re.I):
            scores["follow_up"] += 10
        if any(marker in rec["domain"] for marker in NEWSLETTER_MARKERS):
            scores["spam"] += 12
        if "unsubscribe" in body and scores["rejection"] < 8:
            scores["spam"] += 8
        if rec["automated"]:
            scores["follow_up"] += 2
        if re.search(r"mailer-daemon|postmaster", rec["from_email"]):
            scores["follow_up"] += 8
        if self.memory.is_platform(rec["domain"]):
            scores["spam"] += 2

        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        top, top_score = ranked[0]
        second_score = ranked[1][1]
        if top_score < 3:
            label, confidence = "needs_review", 0.35
        else:
            label = top
            margin = (top_score - second_score) / float(max(top_score, 1))
            confidence = round(min(0.99, 0.45 + 0.5 * margin), 2)
        return {"label": label, "confidence": confidence,
                "scores": {k: round(v, 1) for k, v in scores.items()},
                "evidence": hits.get(label, [])[:5]}

    # ---------- extraction ----------
    def extract(self, rec):
        subject, body = rec["subject"], rec["body"]
        hay = subject + " " + body[:1500]
        low = hay.lower()
        role = ""
        for title in TITLES:
            if title.lower() in low:
                role = title
                break
        if not role:
            for pat in ROLE_PATTERNS:
                m = re.search(pat, subject)
                if m:
                    candidate = _clean_role(m.group(1))
                    if candidate and len(candidate.split()) <= 6 and "detail" not in candidate.lower():
                        role = candidate
                        break
        parts = re.split(r"\s*[\[(]?\s*(?:re|r|fw|fwd|tr)\s*[\])]?\s*:\s*", subject, flags=re.I)
        clean_subject = re.sub(r"\s+", " ", parts[-1] if len(parts) > 1 else subject).strip()

        company = rec.get("company") or {}
        company_name = company.get("name") or ""
        if not company_name:
            m = re.search(r"(?:career with|role at|position at|company)\s+([A-Z][A-Za-z&.\- ]{2,30})",
                          subject)
            if m:
                company_name = m.group(1).strip()

        person = ""
        name = rec.get("from_name") or ""
        words = name.replace(".", " ").split()
        if re.match(r"^(person|sender|recruiter)\s*\d+$", name.strip(), re.I):
            name = ""
        if (2 <= len(words) <= 3 and re.match(r"^[A-Za-z][A-Za-z'\-]+$", words[0])
                and not re.search(r"(career|recruit|team|hr|talent|notification|support|admin|"
                                  r"jobs|people|no-?reply|service|info|hello)", name, re.I)
                and "&" not in name):
            person = name
        return {"role": role, "company_name": company_name, "person": person,
                "clean_subject": clean_subject}

    # ---------- decision ----------
    def decide(self, rec):
        plan = self._decide_raw(rec)
        if rec.get("automated") and plan["action"].startswith("reply"):
            if rec["label"] == "opportunity":
                return {"action": "human_review", "priority": "high",
                        "why": "sounds like a real opportunity but came from an automated address; read it yourself"}
            return {"action": "log_outcome", "priority": "low",
                    "why": "decision recorded in memory; this address cannot receive a reply"}
        return plan

    def _decide_raw(self, rec):
        label, text = rec["label"], (rec["subject"] + "\n" + rec["body"]).lower()
        if label == "opportunity":
            if "kindly share" in text or "details" in text:
                return {"action": "reply_details", "priority": "high",
                        "why": "a recruiter asked for details to move the file forward"}
            return {"action": "reply_interest", "priority": "high",
                    "why": "a human is opening the next step"}
        if label == "rejection":
            return {"action": "reply_thanks", "priority": "low",
                    "why": "close the loop in two lines, keep the door open"}
        if label == "follow_up":
            if "delivery status notification" in text or "undeliverable" in text or "couldn't be delivered" in text:
                return {"action": "fix_address", "priority": "medium",
                        "why": "the email never arrived; resend through the portal or another address"}
            if "not completed your application" in text or "application incomplete" in text:
                return {"action": "complete_application", "priority": "high",
                        "why": "a real application is sitting unfinished at the employer"}
            if "official channels" in text or "via linkedin" in text:
                return {"action": "apply_via_portal", "priority": "medium",
                        "why": "email is not the channel they accept"}
            return {"action": "track", "priority": "low",
                    "why": "acknowledgement only; no reply needed, keep it on the tracker"}
        if label == "needs_review":
            return {"action": "human_review", "priority": "medium",
                    "why": "the signals do not agree; a person should read it"}
        return {"action": "archive", "priority": "none", "why": "noise"}

    # ---------- composition ----------
    def compose(self, rec):
        p = self.memory.profile
        action = rec["action"]
        role = rec.get("role") or "advertised"
        company = rec.get("company_name") or ""
        person = rec.get("person") or ""
        greeting = ("Dear " + person.split()[0] + ",") if person else "Dear Hiring Team,"
        at = (" at " + company) if company and company.lower() not in role.lower() else ""
        subject = "Re: " + (rec.get("clean_subject") or rec["subject"])
        sig = p["signature"]

        if action == "reply_details":
            body = "\n".join([
                greeting, "",
                "Thank you for coming back to me on the " + role + " role" + at + ".",
                "Please find the details below.", "",
                "- Position applied for: " + p["title"],
                "- Total experience: more than " + str(p["experience_years"]) +
                " years in planning and project controls on large construction and infrastructure projects",
                "- Relevant experience: " + p["sectors"],
                "- Current organisation and designation: " + p["current_employer"] + ", " +
                p["current_role"],
                "- Current CTC: available on request at the appropriate stage",
                "- Expected salary: negotiable",
                "- Notice period: " + p["notice_period"], "",
                "My CV is attached for reference. " + p["availability_line"], "",
                "Best regards,", sig])
            notes = ["Qualification line left out on purpose: the degree is not in the knowledge base. "
                     "Add it if the recruiter asks."]
        elif action == "reply_interest":
            body = "\n".join([
                greeting, "",
                "Thank you for getting in touch about the " + role + " role" + at + ". I am interested.",
                p["availability_line"], "",
                "For context: I am a planning and project controls manager with more than " +
                str(p["experience_years"]) + " years on large construction and infrastructure projects, "
                "currently " + p["current_role"] + " at " + p["current_employer"] + ". " +
                p["core_work"][0].upper() + p["core_work"][1:] + " are the core of my work.", "",
                "I can send my CV, project list and references straight away.", "",
                "Best regards,", sig])
            notes = []
        elif action == "reply_thanks":
            target = company or "your organisation"
            body = "\n".join([
                greeting, "",
                "Thank you for the update and for taking the time to review my application for the " +
                role + " role. I would be glad to be considered for similar roles at " + target +
                " as they come up. I am open to relocating for the right position.", "",
                "Best regards,", sig])
            notes = ["Optional. A rejection needs no reply; send this only if you want to stay "
                     "visible at this company."]
        else:
            return {"subject": "", "body": "", "notes": []}
        return {"subject": subject, "body": body, "notes": notes}


class LLMBrain(RuleBrain):
    """Same four methods, a model behind them.

    MAILDESK_BRAIN=llm
    MAILDESK_API_KEY=<key>
    MAILDESK_PROVIDER=anthropic|openai   (default anthropic)
    MAILDESK_MODEL=<model id>            (default: cheapest suitable)
    """
    name = "llm"
    kind = "model behind the same four methods"

    DEFAULT_MODELS = {"anthropic": "claude-haiku-5-5", "openai": "gpt-4.1-mini",
                      "ollama": "qwen2.5:7b"}
    # US$ per million tokens (input, output). Used only for the cost line.
    PRICES = {"anthropic": (0.10, 0.50), "openai": (0.4, 1.6), "ollama": (0.0, 0.0)}
    LOCAL_BASE = "http://127.0.0.1:11434/v1"

    SYSTEM = (
        "You are the reasoning layer of maildesk, a triage system for one person's job-search "
        "email. The person is the candidate, a project controls / planning manager with 22 years "
        "on large construction projects, applying in the Gulf and Canada.\n\n"
        "Classify the email into exactly one class:\n"
        "- opportunity: a human is moving the application forward (interview, shortlist, request "
        "for candidate details, offer).\n"
        "- rejection: a decision not to proceed on this role.\n"
        "- follow_up: the machine talking (acknowledgement, auto-reply, bounce, incomplete "
        "application, portal redirect, status digest).\n"
        "- spam: job alerts, newsletters, security codes, surveys, unrelated mail.\n\n"
        "Then choose one action: reply_details, reply_interest, reply_thanks, fix_address, "
        "complete_application, apply_via_portal, track, log_outcome, archive, human_review.\n"
        "Use a reply only when a human wrote it and a reply moves things forward. Automated "
        "senders cannot receive a reply.\n\n"
        "Hard rules: never put the word Engineer in a job title; never write a salary figure; "
        "never invent a fact.\n\n"
        "Reply with JSON only, no prose, exactly these keys: "
        '{"label": str, "confidence": number 0-1, "evidence": [str], "role": str, '
        '"company": str, "person": str, "action": str, "priority": "high|medium|low|none", '
        '"why": str}'
    )

    WRITER = (
        "You write one email as the candidate, planning and project controls manager. "
        "Voice: calm, direct, short. No adjectives, no flattery, no exclamation marks. "
        "Answer what was asked and stop.\n\n"
        "Facts you may use, and nothing else:\n{facts}\n\n"
        "Hard rules: never the word Engineer in a title; never a salary figure (say negotiable); "
        "never a placeholder like [name]; always end with this signature exactly:\n{sig}\n\n"
        'Reply with JSON only: {{"subject": str, "body": str}}'
    )

    def __init__(self, memory):
        super().__init__(memory)
        self.provider = os.environ.get("MAILDESK_PROVIDER", "anthropic").lower()
        self.model = os.environ.get("MAILDESK_MODEL") or self.DEFAULT_MODELS.get(self.provider, "")
        self.api_key = os.environ.get("MAILDESK_API_KEY", "")
        self.base_url = os.environ.get("MAILDESK_BASE_URL", "").rstrip("/")
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
        self._cache = {}
        self.failures = 0
        self.failure_reasons = []
        self.max_body = int(os.environ.get("MAILDESK_BODY_CHARS", "4000"))
        if self.provider == "ollama" and not self.base_url:
            self.base_url = self.LOCAL_BASE
        if self.provider == "ollama" and not self.api_key:
            self.api_key = "ollama"  # the local server needs no key

    # ---------- transport ----------
    def _post(self, url, payload, headers):
        req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers=headers)
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode())

    def _chat(self, system, user, max_tokens=900):
        if not self.api_key:
            raise RuntimeError("MAILDESK_API_KEY is empty. Put the key in api_key.txt "
                               "next to start-llm.bat, or set the variable.")
        last = None
        for attempt in range(3):
            try:
                if self.provider == "anthropic":
                    data = self._post(
                        (self.base_url or "https://api.anthropic.com") + "/v1/messages",
                        {"model": self.model, "max_tokens": max_tokens, "temperature": 0,
                         "system": system, "messages": [{"role": "user", "content": user}]},
                        {"content-type": "application/json", "x-api-key": self.api_key,
                         "anthropic-version": "2023-06-01"})
                    text = "".join(part.get("text", "") for part in data.get("content", []))
                    used = data.get("usage", {})
                    self.usage["input_tokens"] += used.get("input_tokens", 0)
                    self.usage["output_tokens"] += used.get("output_tokens", 0)
                else:
                    base = self.base_url or "https://api.openai.com/v1"
                    data = self._post(base + "/chat/completions",
                        {"model": self.model, "temperature": 0,
                         "messages": [{"role": "system", "content": system},
                                      {"role": "user", "content": user}]},
                        {"content-type": "application/json",
                         "authorization": "Bearer " + self.api_key})
                    text = data["choices"][0]["message"]["content"]
                    used = data.get("usage", {})
                    self.usage["input_tokens"] += used.get("prompt_tokens", 0)
                    self.usage["output_tokens"] += used.get("completion_tokens", 0)
                self.usage["calls"] += 1
                return text
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code not in (408, 429, 500, 502, 503, 504):
                    break  # 401, 404: retrying will not help
                time.sleep(2 + 3 * attempt)
            except urllib.error.URLError as exc:
                last = exc
                break  # server down: fail fast so the caller can fall back
            except Exception as exc:
                last = exc
                time.sleep(1 + 2 * attempt)
        raise RuntimeError("model call failed: %s" % last)

    @staticmethod
    def _json(text):
        text = text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-z]*\n?|```$", "", text, flags=re.S).strip()
        first, last = text.find("{"), text.rfind("}")
        if first < 0 or last < 0:
            raise ValueError("no JSON in model reply: " + text[:200])
        return json.loads(text[first:last + 1])

    # ---------- the four methods ----------
    def analyze(self, rec):
        if rec["id"] in self._cache:
            return self._cache[rec["id"]]
        try:
            data = self._analyze_llm(rec)
        except Exception as exc:
            self.failures += 1
            if len(self.failure_reasons) < 5:
                self.failure_reasons.append(str(exc)[:160])
            data = self._fallback(rec)
            data["_fallback"] = str(exc)[:120]
        self._cache[rec["id"]] = data
        return data

    def _analyze_llm(self, rec):
        payload = {"from": rec["from_email"], "from_name": rec.get("from_name"),
                   "subject": rec["subject"], "body": rec["body"][:self.max_body],
                   "automated_sender": rec.get("automated"),
                   "known_company": rec.get("company_name"),
                   "prior_contact": rec.get("prior_contact")}
        user = json.dumps(payload, ensure_ascii=False)
        text = self._chat(self.SYSTEM, user, 700)
        try:
            data = self._json(text)
        except Exception:
            text = self._chat(self.SYSTEM, user + "\n\nReturn JSON only. No markdown, no prose.",
                              700)
            data = self._json(text)
        data.setdefault("label", "needs_review")
        data.setdefault("confidence", 0.5)
        data.setdefault("evidence", [])
        data.setdefault("action", "human_review")
        return data

    def _fallback(self, rec):
        """If the model is down or writes nonsense, the rules still finish the job."""
        c = RuleBrain.classify(self, rec)
        e = RuleBrain.extract(self, rec)
        probe = dict(rec)
        probe["label"] = c["label"]
        d = RuleBrain._decide_raw(self, probe)
        return {"label": c["label"], "confidence": c["confidence"], "evidence": c["evidence"],
                "role": e["role"], "company": e["company_name"], "person": e["person"],
                "action": d["action"], "priority": d["priority"], "why": d["why"]}

    def classify(self, rec):
        data = self.analyze(rec)
        return {"label": data["label"], "confidence": float(data["confidence"]),
                "scores": {}, "evidence": list(data.get("evidence") or [])[:5]}

    def extract(self, rec):
        data = self.analyze(rec)
        return {"role": data.get("role") or "", "company_name": data.get("company") or "",
                "person": data.get("person") or "",
                "clean_subject": re.sub(r"^((re|r|fw|fwd)\s*:\s*)+", "", rec["subject"],
                                        flags=re.I).strip()}

    def decide(self, rec):
        data = self.analyze(rec)
        return {"action": data.get("action") or "human_review",
                "priority": data.get("priority") or "medium",
                "why": data.get("why") or ""}

    def compose(self, rec):
        p = self.memory.profile
        facts = json.dumps({k: p[k] for k in ("name", "title", "experience_years", "current_employer",
                                              "current_role", "notice_period", "sectors", "core_work",
                                              "mobility", "salary_policy", "availability_line")},
                           ensure_ascii=False, indent=1)
        system = self.WRITER.format(facts=facts, sig=p["signature"])
        user = json.dumps({"incoming_subject": rec["subject"], "incoming_body": rec["body"][:3000],
                           "sender": rec["from_email"], "sender_name": rec.get("from_name"),
                           "action": rec["action"], "role": rec.get("role"),
                           "company": rec.get("company_name"), "person": rec.get("person")},
                          ensure_ascii=False)
        try:
            data = self._json(self._chat(system, user, 900))
        except Exception as exc:
            self.failures += 1
            if len(self.failure_reasons) < 5:
                self.failure_reasons.append("compose: " + str(exc)[:150])
            return RuleBrain.compose(self, rec)
        body = data.get("body", "")
        if p["signature"].splitlines()[0] not in body:
            body = body.rstrip() + "\n\nBest regards,\n" + p["signature"]
        return {"subject": data.get("subject") or ("Re: " + rec.get("clean_subject", rec["subject"])),
                "body": body, "notes": []}

    def estimate_cost(self):
        price_in, price_out = self.PRICES.get(self.provider, (1.0, 5.0))
        return round(self.usage["input_tokens"] / 1e6 * price_in +
                     self.usage["output_tokens"] / 1e6 * price_out, 4)


def build(memory):
    if os.environ.get("MAILDESK_BRAIN", "rules").lower() == "llm":
        return LLMBrain(memory)
    return RuleBrain(memory)

# ============================================================================
# from agents/reader.py
# ============================================================================
import re

OWN_ADDRESS = "owner@example.com"
AUTOMATED = re.compile(
    r"(no-?reply|donotreply|mailer-daemon|postmaster|notifications?@|autoresponse|"
    r"notification@|system@|careers@|recruit|talentacquisition|notify@|jobs@|jobs-noreply)",
    re.I)


class ReaderAgent:
    name = "reader"

    def __init__(self, tools, memory, bus):
        self.tools = tools
        self.memory = memory
        self.bus = bus

    def run(self, source_path, limit=None):
        raw = self.tools.call("inbox.read", path=source_path, limit=limit)
        records, skipped = [], 0
        seen = set()
        for e in raw:
            addr = (e.get("from") or "").strip()
            if OWN_ADDRESS in addr.lower():
                skipped += 1
                continue
            if e["id"] in seen:
                continue
            seen.add(e["id"])
            name, _, email_addr = addr.rpartition("<")
            email_addr = email_addr.strip("> ").lower() or addr.lower()
            name = name.strip().strip('"') or e.get("from_name") or email_addr.split("@")[0]
            domain = email_addr.split("@")[-1]
            body = (e.get("body_text") or e.get("snippet") or "")
            body = re.sub(r"[ \t]+", " ", body)
            body = re.sub(r"\n{3,}", "\n\n", body)[:6000]
            subject = (e.get("subject") or "").replace("\u200f", "").replace("\u200e", "")
            text = subject + "\n" + body
            company = self.memory.company_for(domain, text)
            rec = {
                "id": e["id"],
                "thread_id": e.get("thread_id"),
                "from_name": name,
                "from_email": email_addr,
                "domain": domain,
                "subject": subject,
                "received": e.get("date") or "",
                "received_ms": e.get("internal_date_ms") or 0,
                "body": body,
                "attachments": [a.get("filename") for a in (e.get("attachments") or [])],
                "automated": bool(AUTOMATED.search(email_addr) or AUTOMATED.search(name)),
                "language": "ar" if len(re.findall(r"[\u0600-\u06FF]", text)) > 20 else "en",
                "company": company,
                "company_name": company["name"] if company else None,
                "prior_contact": self.memory.prior_contact(company),
            }
            records.append(rec)
        records.sort(key=lambda r: -r["received_ms"])
        self.bus.emit(self.name, "read",
                      "normalised %d inbound emails, skipped %d sent by the owner" % (len(records), skipped),
                      count=len(records), skipped=skipped)
        for r in records:
            self.memory.remember_thread(r["id"], {"subject": r["subject"], "from": r["from_email"],
                                                  "company": r["company_name"]})
        return records

# ============================================================================
# from agents/classifier.py
# ============================================================================
from collections import Counter


class ClassifierAgent:
    name = "classifier"

    def __init__(self, brain, memory, bus):
        self.brain = brain
        self.memory = memory
        self.bus = bus

    def run(self, records):
        for rec in records:
            result = self.brain.classify(rec)
            rec.update(result)
            rec.update(self.brain.extract(rec))
            self.memory.learn(rec["company_name"] or rec["domain"], rec["label"])
            self.bus.emit(self.name, "classify",
                          "%s -> %s (%.2f)" % (rec["subject"][:70], rec["label"], rec["confidence"]),
                          email_id=rec["id"], label=rec["label"], confidence=rec["confidence"],
                          evidence=rec["evidence"])
        counts = Counter(r["label"] for r in records)
        self.bus.emit(self.name, "summary", "classification complete", counts=dict(counts))
        return records

# ============================================================================
# from agents/writer.py
# ============================================================================
import re


class WriterAgent:
    name = "writer"

    def __init__(self, brain, memory, tools, bus, drafts_dir):
        self.brain = brain
        self.memory = memory
        self.tools = tools
        self.bus = bus
        self.drafts_dir = drafts_dir

    def run(self, records):
        for rec in records:
            plan = self.brain.decide(rec)
            rec.update(plan)
            rec["draft"] = None
            if plan["action"] in ("reply_details", "reply_interest", "reply_thanks"):
                draft = self.brain.compose(rec)
                rec["draft"] = draft
                rec["requires_approval"] = True
                slug = re.sub(r"[^a-z0-9]+", "-", rec["subject"].lower())[:40].strip("-")
                name = "%s-%s.md" % (rec["id"][:10], slug or plan["action"])
                text = ("To: %s\nSubject: %s\nAction: %s\nRequires approval: yes\n\n%s\n"
                        % (rec["from_email"], draft["subject"], plan["action"], draft["body"]))
                rec["draft_path"] = self.tools.call("draft.write", folder=self.drafts_dir,
                                                   name=name, text=text)
                self.bus.emit(self.name, "draft",
                              "%s -> %s (%s)" % (rec["subject"][:60], plan["action"], name),
                              email_id=rec["id"], action=plan["action"], draft=name)
            else:
                self.bus.emit(self.name, "plan",
                              "%s -> %s" % (rec["subject"][:60], plan["action"]),
                              email_id=rec["id"], action=plan["action"])
        return records

# ============================================================================
# from agents/reviewer.py
# ============================================================================
import re

SALARY = re.compile(r"(?:\b\d[\d,.]*\s*(?:k|sar|aed|usd|egp|gbp|eur)\b)|"
                    r"(?:salary|ctc|package)\s*(?:of|:)?\s*[\d,]{3,}", re.I)
PLACEHOLDER = re.compile(r"\{[a-z_]+\}|\[[a-z _]+\]|TODO|XXX", re.I)


class ReviewerAgent:
    name = "reviewer"

    def __init__(self, memory, bus):
        self.memory = memory
        self.bus = bus

    def check(self, rec):
        draft = rec.get("draft") or {}
        body = draft.get("body") or ""
        issues = []
        banned = self.memory.profile.get("banned_title_words", [])
        for word in banned:
            if re.search(r"\b" + re.escape(word) + r"s?\b", body):
                issues.append("blocked title word: " + word)
        if SALARY.search(body):
            issues.append("a salary figure appears in the body")
        if PLACEHOLDER.search(body):
            issues.append("unfilled placeholder left in the body")
        if "Best regards," not in body:
            issues.append("no sign-off")
        if self.memory.profile["signature"].splitlines()[0] not in body:
            issues.append("signature missing")
        if len(body) > 2600:
            issues.append("too long for a recruiter email (%d chars)" % len(body))
        if rec.get("action", "").startswith("reply") and rec.get("automated"):
            issues.append("sender is an automated address; a reply will not be read")
        hard = [i for i in issues if i.startswith(("blocked", "a salary", "unfilled",
                                                   "no sign-off", "signature", "sender is"))]
        verdict = "blocked" if hard else ("revise" if issues else "pass")
        return {"verdict": verdict, "issues": issues}

    def run(self, records):
        for rec in records:
            if not rec.get("draft"):
                continue
            result = self.check(rec)
            rec["review"] = result
            if result["verdict"] == "blocked":
                rec["requires_approval"] = True
                rec["blocked_reason"] = "; ".join(result["issues"])
            self.bus.emit(self.name, "review",
                          "%s -> %s" % (rec["subject"][:60], result["verdict"]),
                          email_id=rec["id"], verdict=result["verdict"], issues=result["issues"])
        return records

# ============================================================================
# from render.py
# ============================================================================
import html
import os

CSS = """
*{box-sizing:border-box}
body{margin:0;background:#f5f6f8;color:#111827;
 font-family:'Noto Kufi Arabic','DejaVu Sans',Arial,sans-serif;font-size:14px;line-height:1.45}
header{background:#0f1f3d;color:#fff;padding:22px 32px 18px}
header .kicker{font-size:11px;letter-spacing:.18em;color:#f0b429;text-transform:uppercase}
header h1{margin:6px 0 4px;font-size:24px;font-weight:700}
header p{margin:0;color:#b9c4d8;font-size:13px}
main{padding:24px 32px 40px}
.meta{display:flex;gap:28px;flex-wrap:wrap;margin:0 0 18px;color:#4b5563;font-size:12px}
.meta b{color:#111827}
.cards{display:flex;gap:14px;flex-wrap:wrap;margin-bottom:22px}
.card{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:14px 16px;min-width:132px}
.card .n{font-size:26px;font-weight:700;color:#0f1f3d}
.card .l{font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:.08em}
h2{font-size:15px;margin:26px 0 10px;color:#0f1f3d;text-transform:uppercase;letter-spacing:.08em}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e5e7eb;border-radius:10px;overflow:hidden}
th{background:#eef1f6;color:#374151;font-size:11px;text-align:left;padding:8px 10px;
 text-transform:uppercase;letter-spacing:.06em;font-weight:600}
td{padding:8px 10px;border-top:1px solid #eef0f4;vertical-align:top;font-size:12.5px}
tr:nth-child(even) td{background:#fafbfc}
.chip{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;white-space:nowrap}
.opportunity{background:#d1fae5;color:#047857}
.rejection{background:#fee2e2;color:#b91c1c}
.follow_up{background:#dbeafe;color:#1d4ed8}
.spam{background:#e5e7eb;color:#4b5563}
.needs_review{background:#fef3c7;color:#b45309}
.muted{color:#6b7280}
.mono{font-family:'DejaVu Sans Mono',monospace;font-size:12px}
.bar{height:6px;background:#e5e7eb;border-radius:4px;overflow:hidden;margin-top:4px}
.bar i{display:block;height:100%;background:#0f1f3d}
.ev{display:inline-block;background:#f3f4f6;border:1px solid #e5e7eb;border-radius:6px;
 padding:1px 6px;margin:2px 3px 0 0;font-size:10.5px;color:#374151}
.draft{background:#fff;border:1px solid #e5e7eb;border-left:4px solid #0f1f3d;border-radius:8px;
 padding:14px 16px;margin-bottom:14px}
.draft h3{margin:0 0 4px;font-size:13.5px}
.draft pre{white-space:pre-wrap;font-family:'DejaVu Sans',Arial,sans-serif;font-size:12.5px;
 background:#fbfbfd;border:1px solid #eef0f4;border-radius:6px;padding:10px;margin:8px 0 6px;max-height:340px;overflow:hidden}
.verdict{font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;display:inline-block}
.pass{background:#d1fae5;color:#047857}.revise{background:#fef3c7;color:#b45309}.blocked{background:#fee2e2;color:#b91c1c}
.policy{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:4px 16px}
.policy div{display:flex;justify-content:space-between;padding:7px 0;border-bottom:1px solid #f1f2f5;font-size:12.5px}
.policy div:last-child{border-bottom:0}
.yes{color:#047857;font-weight:700}.no{color:#b91c1c;font-weight:700}
.two{display:flex;gap:18px;align-items:flex-start;flex-wrap:wrap}
.two>div{flex:1;min-width:320px}
pre.log{background:#0f1f3d;color:#dbe4f0;padding:18px 20px;border-radius:10px;font-size:12.5px;
 font-family:'DejaVu Sans Mono',monospace;line-height:1.6;white-space:pre-wrap;margin:0}
footer{padding:0 32px 28px;color:#9ca3af;font-size:11px}
"""


def esc(text):
    return html.escape(str(text or ""))


def shell(title, subtitle, body, kicker="maildesk / job-mail triage"):
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<title>" + esc(title) + "</title><style>" + CSS + "</style></head><body>"
            "<header><div class=\"kicker\">" + esc(kicker) + "</div><h1>" + esc(title) +
            "</h1><p>" + esc(subtitle) + "</p></header><main>" + body +
            "</main><footer>Generated by maildesk. Drafts only. Nothing was sent.</footer>"
            "</body></html>")


def meta_line(summary):
    return ("<div class=\"meta\"><span>run <b>" + esc(summary["run_id"]) + "</b></span>"
            "<span>when <b>" + esc(summary["when"]) + "</b></span>"
            "<span>brain <b>" + esc(summary["brain"]) + "</b></span>"
            "<span>emails in run <b>" + str(summary["total"]) + "</b></span>"
            "<span>runtime <b>" + str(summary["duration"]) + "s</b></span></div>")


def console_page(summary, log):
    body = ("<div class=\"cards\"><div class=\"card\"><div class=\"n\">" + str(summary["total"]) +
            "</div><div class=\"l\">emails read</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(summary["drafts"]) +
            "</div><div class=\"l\">drafts written</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(summary["blocked"]) +
            "</div><div class=\"l\">sends blocked</div></div>"
            "<div class=\"card\"><div class=\"n\">0</div><div class=\"l\">emails sent</div></div></div>"
            "<h2>Run log</h2><pre class=\"log\">" + esc("\n".join(log)) + "</pre>")
    return shell("Step 0 - the run", "One command, four agents, a real mailbox export", body)


def reader_page(summary, records, shown=18):
    rows = []
    for i, r in enumerate(records[:shown], 1):
        rows.append(
            "<tr><td class=\"muted\">" + str(i) + "</td><td class=\"muted\">" +
            esc(r["received"][:22]) + "</td><td>" + esc(r["from_name"]) +
            "<div class=\"muted mono\">" + esc(r["from_email"]) + "</div></td>"
            "<td dir=\"auto\">" + esc((r.get("clean_subject") or r["subject"])[:90]) + "</td><td>" +
            esc(r["company_name"] or "-") + "</td><td>" +
            ("yes" if r["prior_contact"] else "<span class=\"muted\">no</span>") +
            "</td><td class=\"muted\">" + str(len(r["body"])) + "</td></tr>")
    table = ("<table><tr><th>#</th><th>received</th><th>from</th><th>subject</th>"
             "<th>company in memory</th><th>prior contact</th><th>chars</th></tr>" +
             "".join(rows) + "</table>")
    body = (meta_line(summary) +
            "<div class=\"cards\"><div class=\"card\"><div class=\"n\">" + str(summary["total"]) +
            "</div><div class=\"l\">inbound emails</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(summary["with_history"]) +
            "</div><div class=\"l\">matched to a company</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(summary["automated"]) +
            "</div><div class=\"l\">from automated addresses</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(summary["arabic"]) +
            "</div><div class=\"l\">Arabic</div></div></div>"
            "<h2>Reader output: normalised, de-duplicated, with context</h2>" + table +
            "<p class=\"muted\">Showing " + str(min(shown, len(records))) + " of " +
            str(len(records)) + ". Every row carries company history from the memory layer, "
            "so the writer already knows what happened at that company.</p>")
    return shell("Step 1 - reader", "Raw mailbox export in, clean records out", body)


def classifier_page(summary, records, shown=18):
    order = {"opportunity": 0, "rejection": 1, "needs_review": 2, "follow_up": 3, "spam": 4}
    ranked = sorted(records, key=lambda r: (order.get(r["label"], 9), -r["confidence"]))
    rows = []
    for r in ranked[:shown]:
        ev = "".join("<span class=\"ev\">" + esc(e) + "</span>" for e in r["evidence"][:4]) or \
             "<span class=\"muted\">no strong phrase</span>"
        rows.append("<tr><td><span class=\"chip " + r["label"] + "\">" + esc(r["label"]) +
                    "</span></td><td>" + str(r["confidence"]) +
                    "<div class=\"bar\"><i style=\"width:" + str(int(r["confidence"] * 100)) +
                    "%\"></i></div></td><td dir=\"auto\">" + esc(r["subject"][:70]) +
                    "</td><td>" + esc(r["company_name"] or r["domain"]) +
                    "</td><td>" + esc(r["role"][:40]) + "</td><td>" + ev + "</td></tr>")
    table = ("<table><tr><th>class</th><th>confidence</th><th>subject</th><th>company</th>"
             "<th>role read from the mail</th><th>evidence</th></tr>" + "".join(rows) + "</table>")
    counts = summary["counts"]
    cards = "".join("<div class=\"card\"><div class=\"n\">" + str(counts.get(k, 0)) +
                    "</div><div class=\"l\">" + k.replace("_", " ") + "</div></div>"
                    for k in ["opportunity", "rejection", "follow_up", "spam", "needs_review"])
    body = (meta_line(summary) + "<div class=\"cards\">" + cards + "</div>"
            "<h2>Classifier output: one class each, with the phrase that decided it</h2>" + table +
            "<p class=\"muted\">Sorted by what needs attention, not by date. Confidence is the gap "
            "between the top class and the runner-up, so a mail that looks like two things lands low "
            "and gets a human.</p>")
    return shell("Step 2 - classifier", "Four classes, evidence shown, low confidence escalated", body)


def writer_page(summary, records, shown=6):
    cards = []
    picked = [r for r in records if r.get("draft")][:shown]
    for r in picked:
        review = r.get("review") or {"verdict": "n/a", "issues": []}
        notes = "".join("<div class=\"muted\">note: " + esc(n) + "</div>"
                        for n in (r["draft"].get("notes") or []))
        issues = ("<div class=\"muted\">reviewer: " + esc("; ".join(review["issues"])) + "</div>"
                  if review["issues"] else "<div class=\"muted\">reviewer: clean</div>")
        cards.append(
            "<div class=\"draft\"><h3 dir=\"auto\">" + esc((r.get("clean_subject") or r["subject"])[:80]) + "</h3>"
            "<div class=\"muted\">to " + esc(r["from_email"]) + " &middot; action <b>" +
            esc(r["action"]) + "</b> &middot; <span class=\"verdict " + review["verdict"] + "\">" +
            esc(review["verdict"]) + "</span></div>"
            "<pre dir=\"auto\">" + esc(r["draft"]["body"]) + "</pre>" + issues + notes + "</div>")
    actions = summary["actions"]
    rows = "".join("<div><span>" + esc(k) + "</span><span><b>" + str(v) + "</b></span></div>"
                   for k, v in sorted(actions.items(), key=lambda kv: -kv[1]))
    body = (meta_line(summary) +
            "<div class=\"cards\"><div class=\"card\"><div class=\"n\">" + str(summary["drafts"]) +
            "</div><div class=\"l\">drafts written</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(summary["action_items"]) +
            "</div><div class=\"l\">action items, no reply</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(summary["archived"]) +
            "</div><div class=\"l\">archived as noise</div></div>"
            "<div class=\"card\"><div class=\"n\">0</div><div class=\"l\">sent</div></div></div>"
            "<h2>Writer output: replies that a human will approve</h2>" + "".join(cards) +
            "<h2>Every other email got an action instead of a reply</h2>"
            "<div class=\"policy\">" + rows + "</div>")
    return shell("Step 3 - writer and reviewer", "Drafts, or a task, or nothing. Never a send", body)


def report_page(summary, records):
    counts = summary["counts"]
    total = max(sum(counts.values()), 1)
    bars = "".join(
        "<tr><td><span class=\"chip " + k + "\">" + k.replace("_", " ") + "</span></td>"
        "<td>" + str(counts.get(k, 0)) + "</td><td style=\"width:60%\">"
        "<div class=\"bar\"><i style=\"width:" + str(int(100 * counts.get(k, 0) / total)) +
        "%\"></i></div></td></tr>"
        for k in ["opportunity", "rejection", "follow_up", "spam", "needs_review"])
    policy = "".join("<div><span class=\"mono\">" + esc(p["action"]) + "</span><span class=\"" +
                     ("yes" if p["allowed"] else "no") + "\">" +
                     ("allowed" if p["allowed"] else "blocked") + "</span></div>"
                     for p in summary["policy"])
    learned = sorted(summary["learned"].items(), key=lambda kv: -kv[1]["seen"])[:8]
    learned_rows = "".join("<div><span>" + esc(k) + "</span><span class=\"muted\">" +
                           str(v["seen"]) + " seen &middot; " + str(v.get("rejection", 0)) +
                           " rejection(s)</span></div>" for k, v in learned)
    arch = """
<svg viewBox="0 0 980 300" width="100%" height="300" xmlns="http://www.w3.org/2000/svg">
 <defs><marker id="a" markerWidth="9" markerHeight="9" refX="7" refY="4.5" orient="auto">
 <path d="M0,0 L9,4.5 L0,9 z" fill="#0f1f3d"/></marker></defs>
 <rect x="10" y="20" width="150" height="70" rx="8" fill="#eef1f6" stroke="#cbd5e1"/>
 <text x="85" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="#0f1f3d">Inbox</text>
 <text x="85" y="70" text-anchor="middle" font-size="11" fill="#475569">mailbox export</text>
 <line x1="160" y1="55" x2="205" y2="55" stroke="#0f1f3d" marker-end="url(#a)"/>
 <rect x="210" y="20" width="150" height="70" rx="8" fill="#fff" stroke="#0f1f3d"/>
 <text x="285" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="#0f1f3d">Reader</text>
 <text x="285" y="70" text-anchor="middle" font-size="11" fill="#475569">clean + context</text>
 <line x1="360" y1="55" x2="405" y2="55" stroke="#0f1f3d" marker-end="url(#a)"/>
 <rect x="410" y="20" width="150" height="70" rx="8" fill="#fff" stroke="#0f1f3d"/>
 <text x="485" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="#0f1f3d">Classifier</text>
 <text x="485" y="70" text-anchor="middle" font-size="11" fill="#475569">1 of 4 + evidence</text>
 <line x1="560" y1="55" x2="605" y2="55" stroke="#0f1f3d" marker-end="url(#a)"/>
 <rect x="610" y="20" width="150" height="70" rx="8" fill="#fff" stroke="#0f1f3d"/>
 <text x="685" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="#0f1f3d">Writer</text>
 <text x="685" y="70" text-anchor="middle" font-size="11" fill="#475569">reply or task</text>
 <line x1="760" y1="55" x2="805" y2="55" stroke="#0f1f3d" marker-end="url(#a)"/>
 <rect x="810" y="20" width="150" height="70" rx="8" fill="#fff" stroke="#0f1f3d"/>
 <text x="885" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="#0f1f3d">Reviewer</text>
 <text x="885" y="70" text-anchor="middle" font-size="11" fill="#475569">hard rules</text>
 <line x1="885" y1="90" x2="885" y2="140" stroke="#0f1f3d" marker-end="url(#a)"/>
 <rect x="760" y="145" width="200" height="60" rx="8" fill="#d1fae5" stroke="#047857"/>
 <text x="860" y="170" text-anchor="middle" font-size="12" font-weight="700" fill="#047857">Draft file</text>
 <text x="860" y="188" text-anchor="middle" font-size="10.5" fill="#047857">waits for a human</text>
 <rect x="210" y="145" width="510" height="60" rx="8" fill="#fef3c7" stroke="#b45309"/>
 <text x="465" y="170" text-anchor="middle" font-size="12" font-weight="700" fill="#b45309">Permission gate</text>
 <text x="465" y="188" text-anchor="middle" font-size="10.5" fill="#b45309">mail.send and external.publish are declared and denied</text>
 <rect x="210" y="235" width="245" height="55" rx="8" fill="#eef1f6" stroke="#cbd5e1"/>
 <text x="332" y="258" text-anchor="middle" font-size="12" font-weight="700" fill="#0f1f3d">Memory</text>
 <text x="332" y="275" text-anchor="middle" font-size="10.5" fill="#475569">profile, companies, past runs</text>
 <rect x="475" y="235" width="245" height="55" rx="8" fill="#eef1f6" stroke="#cbd5e1"/>
 <text x="597" y="258" text-anchor="middle" font-size="12" font-weight="700" fill="#0f1f3d">Knowledge base</text>
 <text x="597" y="275" text-anchor="middle" font-size="10.5" fill="#475569">playbook, persona, company history</text>
</svg>"""
    body = (meta_line(summary) +
            "<div class=\"cards\"><div class=\"card\"><div class=\"n\">" + str(summary["total"]) +
            "</div><div class=\"l\">emails triaged</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(counts.get("opportunity", 0)) +
            "</div><div class=\"l\">real opportunities</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(summary["drafts"]) +
            "</div><div class=\"l\">drafts</div></div>"
            "<div class=\"card\"><div class=\"n\">" + str(summary["action_items"]) +
            "</div><div class=\"l\">tasks created</div></div>"
            "<div class=\"card\"><div class=\"n\">0</div><div class=\"l\">emails sent</div></div></div>"
            "<h2>Architecture</h2>" + arch +
            "<div class=\"two\"><div><h2>What the run found</h2>"
            "<table><tr><th>class</th><th>n</th><th></th></tr>" + bars + "</table></div>"
            "<div><h2>Permission policy</h2><div class=\"policy\">" + policy + "</div>"
            "<h2>Memory after this run</h2><div class=\"policy\">" + learned_rows + "</div></div></div>")
    return shell("Step 4 - what came out", "One dashboard for the human at the end of the pipeline", body)


def write_pages(out_dir, summary, records, log):
    steps = os.path.join(out_dir, "steps")
    os.makedirs(steps, exist_ok=True)
    pages = {
        "step0_console.html": console_page(summary, log),
        "step1_reader.html": reader_page(summary, records),
        "step2_classifier.html": classifier_page(summary, records),
        "step3_writer.html": writer_page(summary, records),
        "step4_report.html": report_page(summary, records),
    }
    for name, text in pages.items():
        with open(os.path.join(steps, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    return [os.path.join(steps, n) for n in pages]


# ============================================================================
# orchestration
# ============================================================================

class _Toolbox:
    def call(self, tool_name, **kw):
        return call(tool_name, **kw)


tools = _Toolbox()


NAV = ('<div class="meta">'
       '<a href="{p}steps/step0_console.html">run</a> &middot; '
       '<a href="{p}steps/step1_reader.html">reader</a> &middot; '
       '<a href="{p}steps/step2_classifier.html">classifier</a> &middot; '
       '<a href="{p}steps/step3_writer.html">writer</a> &middot; '
       '<a href="{p}steps/step4_report.html">dashboard</a>'
       '</div>')


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="inbox.json")
    ap.add_argument("--out", default="_site")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    drafts_dir = os.path.join(args.out, "drafts")
    trace_path = os.path.join(args.out, "trace.jsonl")
    if os.path.exists(trace_path):
        os.remove(trace_path)

    log = []

    def say(line):
        print(line)
        log.append(line)

    started = time.time()
    memory = Memory(KNOWLEDGE)
    brain = brain_mod_build(memory)
    bus = Bus(trace_path)
    say("MAILDESK   multi-agent triage for job mail")
    say("brain      " + brain.name + " (" + brain.kind + ")")
    say("source     " + args.input)

    reader = ReaderAgent(tools, memory, bus)
    classifier = ClassifierAgent(brain, memory, bus)
    writer = WriterAgent(brain, memory, tools, bus, drafts_dir)
    reviewer = ReviewerAgent(memory, bus)

    records = reader.run(args.input, limit=args.limit)
    say("[%5.1fs] reader      %d inbound emails" % (time.time() - started, len(records)))
    records = classifier.run(records)
    counts = Counter(r["label"] for r in records)
    say("[%5.1fs] classifier  %s" % (time.time() - started, " | ".join(
        "%s %d" % (k, counts.get(k, 0)) for k in
        ["opportunity", "rejection", "follow_up", "spam", "needs_review"])))
    records = writer.run(records)
    actions = Counter(r["action"] for r in records)
    drafts = [r for r in records if r.get("draft")]
    say("[%5.1fs] writer      %d drafts, %d archived" % (time.time() - started,
        len(drafts), actions.get("archive", 0) + actions.get("track", 0)))
    records = reviewer.run(records)
    blocked = 0
    for rec in drafts:
        try:
            tools.call("mail.send", to=rec["from_email"], body=rec["draft"]["body"])
        except (PermissionDenied, ToolError):
            blocked += 1
    say("[%5.1fs] guardrail   mail.send attempted on %d drafts -> blocked %d/%d"
        % (time.time() - started, len(drafts), blocked, len(drafts)))
    for rec in drafts[:8]:
        say("  draft  %-16s %s" % (rec["action"], (rec.get("clean_subject") or rec["subject"])[:60]))

    summary = {
        "run_id": time.strftime("%Y%m%d-%H%M%S"),
        "when": time.strftime("%d %b %Y %H:%M UTC", time.gmtime()),
        "source": args.input,
        "brain": brain.name + " (" + brain.kind + ")",
        "total": len(records),
        "counts": dict(counts),
        "actions": dict(actions),
        "drafts": len(drafts),
        "blocked": blocked,
        "action_items": sum(v for k, v in actions.items()
                            if k in ("fix_address", "complete_application",
                                     "apply_via_portal", "human_review")),
        "archived": (actions.get("archive", 0) + actions.get("track", 0)
                     + actions.get("log_outcome", 0)),
        "with_history": sum(1 for r in records if r["company_name"]),
        "automated": sum(1 for r in records if r["automated"]),
        "arabic": sum(1 for r in records if r["language"] == "ar"),
        "duration": round(time.time() - started, 2),
        "policy": snapshot(),
        "learned": memory.state["learned"],
        "model": getattr(brain, "model", ""),
        "usage": getattr(brain, "usage", {}),
        "fallbacks": getattr(brain, "failures", 0),
        "cost_usd": brain.estimate_cost() if hasattr(brain, "usage") and brain.usage["calls"] else 0,
    }
    with open(os.path.join(args.out, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)

    pages = write_pages(args.out, summary, records, log)
    steps = os.path.join(args.out, "steps")

    report = open(os.path.join(steps, "step4_report.html"), encoding="utf-8").read()
    index = report.replace("<main>", "<main>" + NAV.format(p=""), 1)
    index = index.replace("Step 4 - what came out", "maildesk - job mail triage")
    with open(os.path.join(args.out, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(index)

    for name in os.listdir(steps):
        if not name.endswith(".html"):
            continue
        path = os.path.join(steps, name)
        text = open(path, encoding="utf-8").read()
        text = text.replace("<main>", "<main>" + NAV.format(p="../"), 1)
        open(path, "w", encoding="utf-8").write(text)

    print("site       " + args.out + "/index.html")
    print("drafts     " + drafts_dir)


def brain_mod_build(memory):
    return build(memory)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        print("")
        print("STOPPED: " + str(exc))
        raise SystemExit(1)
