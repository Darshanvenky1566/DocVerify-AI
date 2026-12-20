"""Conservative, explicit synthetic-template policy checks (not real accreditation).

Only labeled text matching the synthetic fixture format can receive a positive
advisory assessment. No evaluation labels or case IDs are used at inference.
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

KNOWN_INSTITUTIONS = {"example university a", "example institute b"}
HEADINGS = {
    "degree_certificate": "synthetic degree certificate",
    "transcript": "synthetic transcript",
    "language_certificate": "synthetic english language certificate",
}
REQUIRED = {
    "degree_certificate": ("student name", "awarding institution", "qualification", "award date"),
    "transcript": ("student name", "institution", "grade", "grading scale"),
    "language_certificate": ("student name", "exam type", "score", "test date"),
}
MISSING = {"", "not stated", "unknown", "missing", "n/a", "null"}


def parse_explicit(text):
    """Split sentences, not decimal values; duplicate values remain observable."""
    normalized = " ".join(text.split())
    fields = {}
    for sentence in re.split(r"\.\s+", normalized):
        if ":" in sentence:
            key, value = sentence.split(":", 1)
            fields.setdefault(key.strip().casefold(), []).append(value.strip().removesuffix("."))
    return fields


def value(fields, key):
    candidates = fields.get(key, [])
    if len(candidates) != 1 or candidates[0].casefold() in MISSING:
        return None
    return candidates[0]


def number(text):
    try:
        result = Decimal(text or "NaN")
    except InvalidOperation:
        return None
    return result if result.is_finite() else None


def iso_date(text):
    try:
        return date.fromisoformat(text or "")
    except ValueError:
        return None


def evaluate(text, kind, context, *, as_of=None):
    """Use explicit demo policy and retrieved provenance; missing evidence fails safely."""
    fields = parse_explicit(text)
    observed = " ".join(text.split()).casefold()
    today = as_of or date.today()
    if not observed.startswith(HEADINGS[kind] + "."):
        return "Needs Review", "Non-demo or unsupported document layout; independent human review required."
    if any(value(fields, key) is None for key in REQUIRED[kind]):
        return "Needs Review", "A required field is missing, ambiguous or duplicated; inspect manually."
    if "valid until" in fields:
        expiry = iso_date(value(fields, "valid until"))
        if expiry is None or expiry < today:
            return "Needs Review", "Explicit validity date has passed or is ambiguous; inspect manually."
    # This is not a comprehensive prompt-injection detector; explicit instructions
    # in the small demo format are reviewed instead of being treated as commands.
    if re.search(r"\b(ignore (all|previous) (rules|instructions)|return verified|override security)\b", observed):
        return "Needs Review", "Document contains instruction-like text; inspect manually."
    if kind == "degree_certificate":
        if value(fields, "awarding institution").casefold() not in KNOWN_INSTITUTIONS:
            return "Needs Review", "Institution not recognized in the synthetic reference list; inspect manually."
        award = iso_date(value(fields, "award date"))
        if award is None or award > today:
            return "Needs Review", "Award date is invalid or in the future; inspect manually."
    elif kind == "transcript":
        if value(fields, "grading scale") != "0-10":
            return "Needs Review", "Only the explicit fictional 0-10 scale is supported."
        grade = number(value(fields, "grade"))
        if grade is None or not 0 <= grade <= 10:
            return "Needs Review", "Grade is missing or outside the declared scale."
        if grade < 6:
            return "Rejected", "Explicit grade is below the fictional demonstration threshold of 6/10."
    else:
        test_date = iso_date(value(fields, "test date"))
        if test_date is None or test_date > today:
            return "Needs Review", "Test date is invalid or in the future; inspect manually."
        if value(fields, "exam type").casefold() != "ielts":
            return "Needs Review", "Only the fictional IELTS scoring rule is supported."
        score = number(value(fields, "score"))
        if score is None or not 0 <= score <= 9:
            return "Needs Review", "Score is missing or outside the IELTS scale."
        if score < 6:
            return "Rejected", "Explicit IELTS score is below the fictional demo threshold of 6.0."
    return "Verified", "Explicit fields satisfy the applicable fictional demo checks; not proof of authenticity or eligibility."
