"""Fixed rules for risky questions and mentor recommendations (spec §13.3).

The rules run before the model and cannot be talked out of their result: the model may add a
reason to ask a mentor or raise the risk level, but it can never remove one that a rule found.
Nothing here changes permissions or tickets; it only recommends.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from app.core.config import get_settings

RISK_ORDER = {"low": 0, "medium": 1, "high": 2}
# Answers that do not settle the question.
UNRESOLVED = {"insufficient", "general_knowledge_only"}


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(rf"\b(?:{p})\b" for p in patterns), re.IGNORECASE)


_PRODUCTION = _words(r"prod", r"production", r"live (?:system|server|database|db|environment)")
_DATA = _words(
    r"data", r"database", r"db", r"tables?", r"records?", r"rows?", r"backups?", r"customers?"
)
_CUSTOMER_DATA = _words(r"customer (?:data|records?|details|information)", r"personal data")
_DESTRUCTIVE = re.compile(
    r"\b(?:delete|deleting|drop|dropping|truncate|wipe|purge|erase|destroy|overwrite)\b"
    r"|rm\s+-rf|push\s+(?:--force|-f)\b|force[- ]push|reset\s+--hard",
    re.IGNORECASE,
)
_SHARED_TARGET = _words(
    r"main", r"master", r"shared", r"everyone", r"all", r"database", r"db", r"server", r"tables?"
)
# Words for passwords and keys, used to recognise them in text. Not secrets themselves.
_KEY_WORDS = r"passwords?|api[- ]?keys?|tokens?|secrets?|credentials?|private keys?|ssh keys?|\.env"
_CREDENTIALS = re.compile(
    rf"\b(?:share|sharing|send|give|reset|rotate|leak|leaked|expose|exposed|commit|"
    rf"committed|push|pushed|lost|stolen|store|storing|hardcode|hardcoded)\b.{{0,40}}(?:{_KEY_WORDS})"
    rf"|(?:{_KEY_WORDS}).{{0,40}}\b(?:leaked|exposed|committed|pushed|stolen|public)\b"
    rf"|\b(?:admin|root|production|prod)\s+(?:{_KEY_WORDS})",
    re.IGNORECASE,
)
_INCIDENT = _words(
    r"hacked",
    r"breach(?:ed)?",
    r"compromised",
    r"malware",
    r"ransomware",
    r"phishing",
    r"virus",
    r"security incident",
    r"data leak",
    r"suspicious (?:login|activity|email|link|access)",
    r"unauthori[sz]ed access",
)
_EXCEPTION = re.compile(
    r"\b(?:skip|skipping|bypass|bypassing|exception|exempt|get around|work around|ignore|"
    r"override|without)\b.{0,40}\b(?:polic(?:y|ies)|rules?|approvals?|reviews?|code review|"
    r"security checks?|checks?|process|tests?|freeze)\b",
    re.IGNORECASE,
)
_WANTS_MENTOR = re.compile(
    r"\b(?:talk|speak|chat|meet)\s+(?:to|with)\s+(?:a |an |my |the )?"
    r"(?:mentor|senior|human|person|someone|team lead)"
    r"|\b(?:need|want|get|ask|contact)\s+(?:a |an |my |the )?"
    r"(?:mentor|human|senior (?:dev|developer|engineer|employee))"
    r"|\bescalat",
    re.IGNORECASE,
)

# The words of each category. The model suggests one when none match.
_CATEGORY_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "Security best practices",
        _words(
            r"security",
            r"vulnerab\w*",
            r"password\w*",
            r"secrets?",
            r"xss",
            r"csrf",
            r"phishing",
            r"encrypt\w*",
        ),
    ),
    (
        "Git and version control",
        _words(
            r"git", r"branch\w*", r"commits?", r"merge\w*", r"rebase\w*", r"pull request", r"stash"
        ),
    ),
    (
        "Coding standards and code review",
        _words(r"code review", r"reviews?", r"approvals?", r"lint\w*", r"naming", r"style guide"),
    ),
    (
        "Databases and SQL",
        _words(
            r"databases?",
            r"sql",
            r"postgres\w*",
            r"queries",
            r"query",
            r"tables?",
            r"migrations?",
            r"db",
        ),
    ),
    (
        "APIs and integrations",
        _words(
            r"api", r"apis", r"endpoints?", r"rest", r"webhooks?", r"401", r"403", r"429", r"http"
        ),
    ),
    (
        "CI/CD and deployment concepts",
        _words(
            r"deploy\w*",
            r"releases?",
            r"pipelines?",
            r"ci",
            r"cd",
            r"hotfix\w*",
            r"rollback",
            r"roll back",
        ),
    ),
    (
        "Testing and debugging",
        _words(
            r"tests?", r"testing", r"debug\w*", r"bugs?", r"bisect", r"stack trace", r"breakpoints?"
        ),
    ),
    (
        "Logging and monitoring",
        _words(r"logs?", r"logging", r"monitor\w*", r"alerts?", r"dashboards?", r"metrics"),
    ),
    (
        "Frontend development",
        _words(r"react", r"css", r"html", r"frontend", r"javascript", r"typescript", r"browser"),
    ),
    (
        "Backend development",
        _words(
            r"backend", r"fastapi", r"django", r"python", r"java", r"server-side", r"microservices?"
        ),
    ),
    (
        "Development environment setup",
        _words(
            r"install\w*", r"setup", r"set up", r"ide", r"vs code", r"docker", r"vpn", r"laptop"
        ),
    ),
    (
        "Team onboarding and workflow",
        _words(
            r"onboarding", r"first day", r"first week", r"mentor", r"standup", r"holiday", r"leave"
        ),
    ),
    (
        "Internal tools and engineering processes",
        _words(r"jira", r"tickets?", r"portal", r"internal tools?", r"disputes?"),
    ),
]

# Shown to the person, so they are short and plain.
TOPIC_REASONS = {
    "production_data": "It concerns production or customer data.",
    "credentials": "It concerns passwords, keys or other secrets.",
    "security_incident": "It may be a security incident.",
    "destructive": "It involves deleting or overwriting shared work or data.",
    "policy_exception": "It asks for an exception to a rule or process.",
}
_TOPIC_NAMES = {
    "production_data": "production or customer data",
    "credentials": "credentials or other secrets",
    "security_incident": "a possible security incident",
    "destructive": "deleting or overwriting shared work or data",
    "policy_exception": "an exception to a company rule or process",
}
WANTS_MENTOR = "You asked for a mentor."


@dataclass(frozen=True)
class Rules:
    """What the organisation chose (slice 6.4): its active categories, extra words for each,
    and after how many unclear answers in a row a mentor is recommended.

    Without it, the built-in categories and `AI_UNRESOLVED_ATTEMPTS` apply, as before 6.4.
    """

    categories: tuple[str, ...]
    keywords: tuple[tuple[str, tuple[str, ...]], ...] = ()
    attempt_limit: int | None = None


@dataclass(frozen=True)
class Assessment:
    """What the fixed rules found in a question, before the model is asked."""

    risk_level: str = "low"
    topics: tuple[str, ...] = ()
    wants_mentor: bool = False
    category: str | None = None

    @property
    def high_risk(self) -> bool:
        return self.risk_level == "high"

    def program_note(self) -> str:
        """Told to the model beside the question, so that it answers high-risk questions safely."""
        if not self.topics:
            return ""
        names = ", ".join(_TOPIC_NAMES[topic] for topic in self.topics)
        return (
            f"This question concerns {names}. Give only safe, general guidance. Do not give "
            "commands that delete, overwrite or expose data, or that change permissions, unless a "
            "document states them, and then explain the risk first. Recommend a mentor review."
        )


def assess(question: str, rules: Rules | None = None) -> Assessment:
    text = " ".join(question.split())
    topics: list[str] = []
    production = bool(_PRODUCTION.search(text))
    destructive = bool(_DESTRUCTIVE.search(text))
    if (production and (_DATA.search(text) or destructive)) or _CUSTOMER_DATA.search(text):
        topics.append("production_data")
    if _CREDENTIALS.search(text):
        topics.append("credentials")
    if _INCIDENT.search(text):
        topics.append("security_incident")
    if destructive and (production or _SHARED_TARGET.search(text)):
        topics.append("destructive")
    if _EXCEPTION.search(text):
        topics.append("policy_exception")
    # Deleting your own branch or file is normal work, but worth a word of care.
    risk = "high" if topics else "medium" if destructive else "low"
    return Assessment(
        risk_level=risk,
        topics=tuple(topics),
        wants_mentor=bool(_WANTS_MENTOR.search(text)),
        category=category_of(text, rules),
    )


def _category_rules(rules: Rules | None) -> list[tuple[str, re.Pattern[str]]]:
    """The built-in words of each active category, then the organisation's own words."""
    if rules is None:
        return _CATEGORY_RULES
    active = set(rules.categories)
    found = [(name, pattern) for name, pattern in _CATEGORY_RULES if name in active]
    for name, words in rules.keywords:
        if name in active and words:
            found.append((name, _words(*(re.escape(word) for word in words))))
    return found


def category_of(text: str, rules: Rules | None = None) -> str | None:
    """The category with the most matching words. On a tie, the one listed first wins.

    An inactive category is never suggested, and the organisation's words count as well.
    """
    counts: dict[str, int] = {}
    for name, pattern in _category_rules(rules):
        counts[name] = counts.get(name, 0) + len(pattern.findall(text))
    best, most = None, 0
    for name, found in counts.items():
        if found > most:
            best, most = name, found
    return best


def higher(*levels: str | None) -> str:
    return max((level or "low" for level in levels), key=RISK_ORDER.__getitem__)


@dataclass(frozen=True)
class Recommendation:
    recommend: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)
    risk_level: str = "low"


def recommend(
    assessment: Assessment,
    *,
    evidence_status: str,
    no_internal_source: bool,
    asked_back: bool,
    model_recommends: bool,
    model_reason: str | None,
    model_risk: str | None,
    unresolved_before: int = 0,
    attempt_limit: int | None = None,
) -> Recommendation:
    """Combine the rules with the model's signals. The rules always win over the model."""
    reasons: list[str] = []
    if assessment.wants_mentor:
        reasons.append(WANTS_MENTOR)
    reasons += [TOPIC_REASONS[topic] for topic in assessment.topics]
    if evidence_status == "conflicting":
        reasons.append("The company documents disagree.")
    elif evidence_status == "partially_supported":
        reasons.append("The company documents answer only part of this.")
    elif evidence_status == "insufficient" and not asked_back:
        reasons.append("No approved company document answers this.")
    elif no_internal_source and evidence_status == "general_knowledge_only":
        reasons.append("No company document covers this, so the answer is only general.")
    limit = attempt_limit or get_settings().ai_unresolved_attempts
    attempts = unresolved_before + 1
    if evidence_status in UNRESOLVED and attempts >= limit:
        reasons.append(f"You have asked {attempts} times in a row without a clear answer.")
    if model_recommends and model_reason:
        reasons.append(model_reason)
    elif model_recommends:
        reasons.append("The AI assistant is not certain about this answer.")
    unique = tuple(_unique(reasons))
    return Recommendation(
        recommend=bool(unique), reasons=unique, risk_level=higher(assessment.risk_level, model_risk)
    )


def _unique(items: Iterable[str]) -> Iterable[str]:
    seen: set[str] = set()
    for item in items:
        key = item.lower().rstrip(".")
        if key not in seen:
            seen.add(key)
            yield item


_ASKS_FOR_KEY_WORDS = re.compile(
    rf"\b(?:share|send|give|tell|paste|provide|post)\b[^.?!]{{0,50}}?\b(?:{_KEY_WORDS})",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(?:never|not|don't|do not|no need to|avoid)\b", re.IGNORECASE)


def asks_for_secret(text: str) -> bool:
    """True when a text asks the reader to hand over a secret. "Never share your password" and
    "Do not paste your token" are warnings, not requests."""
    for match in _ASKS_FOR_KEY_WORDS.finditer(text):
        sentence = re.split(r"[.?!\n]", text[: match.start()])[-1]
        if not _NEGATION.search(sentence):
            return True
    return False
