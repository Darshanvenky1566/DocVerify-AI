"""Local, configurable retrieval and advisory verification service."""

import json
import os
import subprocess
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid5

from pypdf import PdfReader

from app import demo_policy

ROOT = Path(__file__).parent / "ai_assets"
OLLAMA = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434")
QDRANT = os.getenv("QDRANT_URL", "http://qdrant:6333")
MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
COLLECTION = "docverify_demo_" + sha256(EMBED_MODEL.encode()).hexdigest()[:12]
RULES = {
    "degree_certificate": {"admission-demo:2", "institutions-demo:2", "templates-by-type:2"},
    "transcript": {"admission-demo:3", "grade-demo:2", "templates-by-type:3"},
    "language_certificate": {"admission-demo:4", "templates-by-type:4"},
}


def call(base, path, body=None, method=None):
    data = None if body is None else json.dumps(body).encode()
    request = Request(
        base.rstrip("/") + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=90) as response:
        return json.load(response)


def extract_text(content, content_type):
    if content_type == "application/pdf":
        reader = PdfReader(BytesIO(content))
        if len(reader.pages) > 20:
            raise ValueError("PDF exceeds the 20-page AI review limit")
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    elif content_type in {"image/png", "image/jpeg"}:
        text = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng+deu"],
            input=content, capture_output=True, check=True, timeout=30,
        ).stdout.decode("utf-8", errors="replace")
    else:
        raise ValueError("Unsupported document type")
    if not text.strip() or len(text) > 12000:
        raise ValueError("Document text is missing or exceeds the AI review limit")
    return text.strip()


def embed(texts):
    return call(OLLAMA, "/api/embed", {"model": EMBED_MODEL, "input": texts})["embeddings"]


def chunks():
    for path in sorted((ROOT / "knowledge").glob("*.md")):
        for index, paragraph in enumerate(path.read_text().split("\n\n"), 1):
            if paragraph.strip():
                yield {"source": f"{path.stem}:{index}", "text": paragraph.strip()}


def index_knowledge():
    records = list(chunks())
    vectors = embed([record["text"] for record in records])
    collections = call(QDRANT, "/collections")["result"]["collections"]
    if COLLECTION not in {item["name"] for item in collections}:
        call(QDRANT, f"/collections/{COLLECTION}", {
            "vectors": {"size": len(vectors[0]), "distance": "Cosine"},
        }, "PUT")
    points = [
        {"id": str(uuid5(NAMESPACE_URL, record["source"])), "vector": vector,
         "payload": record}
        for record, vector in zip(records, vectors, strict=True)
    ]
    call(QDRANT, f"/collections/{COLLECTION}/points?wait=true", {"points": points}, "PUT")


def retrieve(query, document_type):
    allowed = RULES.get(document_type, set())
    if not allowed:
        return []
    vector = embed([query])[0]
    results = call(QDRANT, f"/collections/{COLLECTION}/points/query", {
        "query": vector, "limit": len(allowed), "with_payload": True,
        "filter": {"must": [{"key": "source", "match": {"any": sorted(allowed)}}]},
    })["result"]["points"]
    current = {record["source"]: record for record in chunks()}
    return [current[item["payload"]["source"]] for item in results
            if item["payload"]["source"] in current and item["payload"]["source"] in allowed]


def generate(stage, data, *, version=None):
    # The optional override supports a controlled v1/v2 evaluation.
    version = version or ("v2" if stage in {"verify", "report"} else "v1")
    if version not in {"v1", "v2", "v3"}:
        raise ValueError("Unsupported prompt version")
    system = (ROOT / "prompts" / f"{stage}.{version}.txt").read_text()
    result = call(OLLAMA, "/api/chat", {
        "model": MODEL, "stream": False, "format": "json",
        "options": {"temperature": 0},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": json.dumps(data)}],
    })
    value = json.loads(result["message"]["content"])
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def review_document(text, *, configuration="v3", as_of=None):
    if configuration not in {"v1", "v2", "v3"}:
        raise ValueError("Unsupported evaluation configuration")
    classification = generate("classify", {"document": text})
    kind = classification.get("type")
    if not isinstance(kind, str) or kind not in RULES:
        return needs_review("Document type is unknown or has no demo rules; inspect manually.")
    fields = generate("extract", {"document": text, "classification": classification},
                      version="v3" if configuration == "v3" else "v1")
    context = retrieve(json.dumps(classification) + " " + text[:4000], kind)
    if {item["source"] for item in context} != RULES[kind]:
        return needs_review("Applicable demo rules are incomplete; inspect manually.")
    if configuration == "v3":
        # Retrieved references are complete; the demo policy evaluates explicit
        # document evidence instead of trusting unsupported model verdicts.
        status, explanation = demo_policy.evaluate(text, kind, context, as_of=as_of)
        return {"status": status, "confidence": None, "explanation": explanation,
                "sources": context}
    if kind == "degree_certificate":
        fields = {key: fields.get(key) for key in
                  ("name", "institution", "qualification", "date")}
    findings = generate("verify", {"document_type": kind, "document": text,
                                    "fields": fields, "sources": context}, version=configuration)
    checks = findings.get("checks")
    if not isinstance(checks, list) or not checks or any(
        not isinstance(check, dict) or not isinstance(check.get("source"), str)
        or check["source"] not in RULES[kind]
        or check.get("outcome") not in ("pass", "fail", "unknown")
        or not isinstance(check.get("finding"), str) or not check["finding"].strip()
        for check in checks
    ):
        return needs_review("AI checks lacked valid applicable evidence; inspect manually.")
    if len(checks) != len(RULES[kind]) or {check["source"] for check in checks} != RULES[kind]:
        return needs_review("AI did not assess each applicable rule exactly once; inspect manually.")
    report = generate("report", {"document_type": kind, "findings": findings, "sources": context}, version=configuration)
    result = validate_report(report, context)
    if {source["source"] for source in result["sources"]} != RULES[kind]:
        return needs_review("AI report did not cite every applicable rule; inspect manually.")
    outcomes = {check["outcome"] for check in checks}
    expected = "Needs Review" if "unknown" in outcomes else (
        "Rejected" if "fail" in outcomes else "Verified"
    )
    if result["status"] != expected:
        return needs_review("AI report and findings disagree; inspect manually.")
    return result


def validate_report(report, context):
    allowed = {record["source"]: record for record in context}
    citations = report.get("citations", [])
    explanation = report.get("explanation")
    proposed = report.get("status")
    valid = (isinstance(citations, list) and bool(citations)
             and all(isinstance(item, str) and item in allowed for item in citations)
             and isinstance(explanation, str) and bool(explanation.strip())
             and proposed in ("Verified", "Needs Review", "Rejected"))
    if not valid:
        return needs_review("AI output lacked valid supporting citations or required fields.")
    # Model confidence is uncalibrated; never make a final admission decision.
    confidence = report.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        return needs_review("AI output lacked a valid confidence score.")
    if not 0 <= confidence <= 1:
        return needs_review("AI confidence was outside the expected range.")
    return {"status": proposed, "confidence": confidence, "explanation": explanation[:2000],
            "sources": [allowed[item] for item in dict.fromkeys(citations)]}


def needs_review(explanation):
    return {"status": "Needs Review", "confidence": None,
            "explanation": explanation, "sources": []}
