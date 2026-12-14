"""Document extraction agent.

Uses the configured OpenAI-compatible model when available and falls back to a
deterministic field extractor otherwise. The model only returns structured JSON;
it never touches the database, filesystem or tools.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
_DATE_RE = re.compile(
    r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4})\b",
    re.I,
)
_MONEY_RE = re.compile(r"(?:[$€£₹]\s?\d[\d,]*(?:\.\d{2})?|\b\d[\d,]*(?:\.\d{2})?\s?(?:USD|EUR|GBP|INR)\b)", re.I)
_KEY_VALUE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 /_&\-]{1,40}):\s*(.+)$")

_SYSTEM_PROMPT = """You are a document information extraction agent.
Return ONLY a JSON object with these keys:
- document_type: one of hr_onboarding, resume, policy, invoice, generic
- summary: a short factual summary
- fields: an object of extracted values (use null when unknown)
- key_points: an array of the most important facts
- warnings: an array of ambiguities or missing information

Use only information present in the document. Never invent values. Prefer the
requested field names when they are provided. Keep the response compact."""


class ExtractionEnvelope(BaseModel):
    document_type: str = "generic"
    summary: str = ""
    fields: dict[str, Any] = Field(default_factory=dict)
    key_points: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class DocumentAgent:
    def __init__(self) -> None:
        self.settings = get_settings()

    def extract(
        self,
        text: str,
        *,
        title: str,
        document_type: str = "auto",
        fields: list[str] | None = None,
    ) -> dict[str, Any]:
        requested = [item for item in (fields or []) if item]
        if self.settings.use_llm:
            result = self._llm_extract(
                text,
                title=title,
                document_type=document_type,
                fields=requested,
            )
            if result is not None:
                return result
        return self._rules_extract(
            text, title=title, document_type=document_type, fields=requested
        )

    # ------------------------------------------------------------------
    # LLM extraction
    # ------------------------------------------------------------------
    def _llm_extract(
        self,
        text: str,
        *,
        title: str,
        document_type: str,
        fields: list[str],
    ) -> dict[str, Any] | None:
        if not self.settings.llm_api_key:
            return None
        requested = (
            "Requested fields: " + ", ".join(fields)
            if fields
            else "Requested fields: infer the most useful fields."
        )
        prompt = (
            f"Document title: {title}\n"
            f"Expected document type: {document_type}\n"
            f"{requested}\n\n"
            "Document text:\n"
            + text[:16_000]
        )
        try:
            llm = ChatOpenAI(
                model=self.settings.llm_model,
                api_key=self.settings.llm_api_key,
                base_url=self.settings.llm_base_url,
                temperature=0,
                timeout=self.settings.openai_timeout_seconds,
                max_retries=0,
            )
            structured = llm.with_structured_output(
                ExtractionEnvelope, method="json_mode"
            )
            envelope = structured.invoke(
                [
                    SystemMessage(content=_SYSTEM_PROMPT),
                    HumanMessage(content=prompt),
                ]
            )
            if isinstance(envelope, dict):
                envelope = ExtractionEnvelope.model_validate(envelope)
            return {
                "document_type": envelope.document_type or document_type,
                "summary": envelope.summary,
                "fields": envelope.fields,
                "key_points": envelope.key_points,
                "warnings": envelope.warnings,
                "source": f"llm:{self.settings.llm_model}",
            }
        except Exception as exc:  # noqa: BLE001 - never leak provider payloads
            logger.warning("Document extraction LLM failed: %s", type(exc).__name__)
            return None

    # ------------------------------------------------------------------
    # Deterministic extraction
    # ------------------------------------------------------------------
    def _rules_extract(
        self,
        text: str,
        *,
        title: str,
        document_type: str,
        fields: list[str],
    ) -> dict[str, Any]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        lowered = text.lower()
        detected = document_type
        if detected == "auto":
            if re.search(r"\b(resume|curriculum vitae|cv)\b", lowered):
                detected = "resume"
            elif re.search(r"\b(onboarding|new hire|joining|employee)\b", lowered):
                detected = "hr_onboarding"
            elif re.search(r"\b(policy|procedure|guideline)\b", lowered):
                detected = "policy"
            elif re.search(r"\b(invoice|bill|amount due|total due)\b", lowered):
                detected = "invoice"
            else:
                detected = "generic"

        key_values: dict[str, str] = {}
        for line in lines:
            match = _KEY_VALUE_RE.match(line)
            if match:
                key = _normalise_key(match.group(1))
                value = re.split(
                    r"\.\s+(?=[A-Z][A-Za-z ]+:)", match.group(2).strip(), maxsplit=1
                )[0]
                if key and key not in key_values:
                    key_values[key] = value.strip()

        emails = _unique(_EMAIL_RE.findall(text))
        phones = _unique(
            match.strip()
            for match in _PHONE_RE.findall(text)
            if not _DATE_RE.fullmatch(match.strip())
        )
        dates = _unique(_DATE_RE.findall(text))
        amounts = _unique(_MONEY_RE.findall(text))

        extracted: dict[str, Any] = dict(key_values)
        if emails:
            extracted.setdefault("email", emails[0])
        if phones:
            extracted.setdefault("phone", phones[0])
        if dates:
            extracted.setdefault("dates", dates[:10])
        if amounts:
            extracted.setdefault("amounts", amounts[:10])

        if detected == "resume":
            name = _guess_name(lines)
            if name:
                extracted.setdefault("name", name)
            skills = _find_list(lines, ("skill", "technologies", "tech stack"))
            if skills:
                extracted.setdefault("skills", skills)
            education = _find_matching(lines, ("university", "college", "bachelor", "master", "degree", "b.tech", "mba"))
            if education:
                extracted.setdefault("education", education[:8])
            experience = _find_matching(lines, ("experience", "worked at", "years of", "engineer at", "manager at"))
            if experience:
                extracted.setdefault("experience", experience[:8])
        elif detected == "hr_onboarding":
            name = _first_value(extracted, ("employee_name", "full_name", "name")) or _guess_name(lines)
            if name:
                extracted.setdefault("full_name", name)
            for key, value in key_values.items():
                if key in {"department", "team", "role", "title", "position", "designation",
                           "start_date", "joining_date", "date_of_joining", "manager",
                           "employee_id", "location"}:
                    extracted.setdefault(key, value)
        elif detected == "invoice":
            for key, value in key_values.items():
                if key in {"invoice_number", "invoice_date", "due_date", "vendor", "customer",
                           "total", "subtotal", "tax", "amount_due", "currency"}:
                    extracted.setdefault(key, value)
        elif detected == "policy":
            headings = [line for line in lines if 3 <= len(line) <= 90 and line.endswith(":")]
            if headings:
                extracted.setdefault("sections", headings[:12])

        for field in fields:
            key = _normalise_key(field)
            if key and key not in extracted:
                value = _find_value_for_field(key, key_values, text)
                if value:
                    extracted[key] = value

        summary = _summary(lines, title=title, detected=detected)
        key_points = _key_points(lines, extracted)
        warnings: list[str] = []
        if len(text.strip()) < 40:
            warnings.append("The document contains very little extractable text.")
        if not extracted:
            warnings.append("No structured fields were detected; the document may be scanned or image-only.")

        return {
            "document_type": detected,
            "summary": summary,
            "fields": extracted,
            "key_points": key_points,
            "warnings": warnings,
            "source": "rules",
        }


def _normalise_key(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", value.strip().lower()).strip("_")
    return cleaned[:60]


def _unique(values) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = str(value).strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            result.append(text)
    return result


def _guess_name(lines: list[str]) -> str | None:
    for line in lines[:8]:
        if _EMAIL_RE.search(line) or _PHONE_RE.search(line):
            continue
        if re.fullmatch(r"[A-Za-z][A-Za-z.'\-]*(?:\s+[A-Za-z][A-Za-z.'\-]*){1,3}", line):
            if line.lower() in {"curriculum vitae", "resume", "professional summary"}:
                continue
            return line
    return None


def _find_list(lines: list[str], keywords: tuple[str, ...]) -> list[str]:
    for index, line in enumerate(lines):
        lower = line.lower()
        if any(keyword in lower for keyword in keywords):
            content = re.sub(r"^[^:]*:", "", line).strip()
            if content:
                return [item.strip() for item in re.split(r"[,;|]", content) if item.strip()][:30]
            if index + 1 < len(lines):
                return [item.strip() for item in re.split(r"[,;|]", lines[index + 1]) if item.strip()][:30]
    return []


def _find_matching(lines: list[str], keywords: tuple[str, ...]) -> list[str]:
    return [line for line in lines if any(keyword in line.lower() for keyword in keywords)]


def _first_value(values: dict[str, str], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        if values.get(key):
            return values[key]
    return None


def _find_value_for_field(
    key: str, key_values: dict[str, str], text: str
) -> str | None:
    if key in key_values:
        return key_values[key]
    pattern = re.compile(rf"\b{re.escape(key.replace('_', ' '))}\b\s*[:=-]\s*(.+)", re.I)
    match = pattern.search(text)
    return match.group(1).strip()[:240] if match else None


def _summary(lines: list[str], *, title: str, detected: str) -> str:
    meaningful = [
        line
        for line in lines
        if len(line) >= 20 and not _KEY_VALUE_RE.match(line)
    ][:2]
    if meaningful:
        return " ".join(meaningful)[:600]
    label = detected.replace("_", " ")
    return f"{label.title()} document '{title}' with {len(lines)} line(s) of text."


def _key_points(lines: list[str], extracted: dict[str, Any]) -> list[str]:
    points: list[str] = []
    for key in (
        "full_name",
        "name",
        "email",
        "phone",
        "department",
        "title",
        "role",
        "start_date",
        "joining_date",
        "invoice_number",
        "total",
        "amount_due",
    ):
        value = extracted.get(key)
        if isinstance(value, str) and value:
            points.append(f"{key.replace('_', ' ').title()}: {value}")
    if not points:
        points = [line[:200] for line in lines[:3]]
    return points[:8]
