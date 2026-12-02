from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from typing import Any

from ..config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
from .prompt import build_prompt, build_treatment_plan_prompt

logger = logging.getLogger(__name__)

_OPHTHALMOLOGY_TERMS = {
    "eye", "eyes", "ocular", "retina", "retinal", "macula", "macular",
    "glaucoma", "cataract", "cataracts", "diabetic", "retinopathy",
    "hypertensive", "hypertension", "myopia", "vision", "visual",
    "blindness", "optic", "nerve", "cornea", "corneal", "lens", "pupil",
    "vitreous", "choroid", "fundus", "ophthalmology", "ophthalmologist",
    "intraocular", "iop", "amd", "detachment", "floaters", "photophobia",
    "uveitis", "conjunctivitis", "astigmatism", "presbyopia", "strabismus",
    "amblyopia", "drusen", "edema", "neovascular", "laser", "vegf",
    "oct", "angiography", "screening", "blurry", "blurred",
}


class TreatmentPlanGenerationError(RuntimeError):
    pass


def _strip_json_fences(raw: str) -> str:
    cleaned = raw.strip()
    fence_match = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start:end + 1]
    return cleaned


def _clean_chatbot_output(text: str) -> str:
    cleaned = re.sub(
        r"^(?:Based on the (?:retrieved|available) PDF evidence:?\s*)+",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s*\(PDF pp?\.\s*[^)]+\)", "", cleaned)
    return cleaned.strip()


def _is_bibliography_line(line: str) -> bool:
    stripped = line.strip()
    if re.match(r"^\d+\.\s+[A-Z][a-zA-Z\-]*(?:\s+[a-zA-Z\-]+){0,3}\s+[A-Z]{1,4}\b", stripped[:200]) and (
        "et al" in stripped or re.search(r"\b(?:19|20)\d{2}\s*[;:]", stripped)
    ):
        return True
    if re.search(r"\b(?:19|20)\d{2};\s*\d+\s*:\s*\d+", stripped):
        return True
    if re.search(r"\b(?:Ophthalmology|FASEB|Lancet|JAMA|BMJ|Arch Ophthalmol|Invest Ophthalmol)\s+(?:19|20)\d{2}\b", stripped):
        return True
    return False


def _clean_passage_for_patient(raw_text: str) -> str:
    lines = [line.strip() for line in (raw_text or "").splitlines() if line.strip()]
    kept: list[str] = []
    for line in lines:
        if line.startswith(("Section:", "Subsection:", "Page:")):
            continue
        if _is_bibliography_line(line):
            continue
        kept.append(line)
    passage = " ".join(kept)
    passage = re.sub(r"\s+", " ", passage).strip()
    return passage


class AnswerGenerator:
    def __init__(self, llm=None) -> None:
        self.llm = llm or (self._generate_with_configured_model if LLM_BASE_URL else None)

    def _is_google_gemini(self, base_url: str) -> bool:
        return "generativelanguage.googleapis.com" in base_url.lower()

    def _generate_with_configured_model(self, prompt: str, json_mode: bool = False) -> str:
        base_url = (LLM_BASE_URL or "").strip().rstrip("/")
        model = (LLM_MODEL or "").strip()
        api_key = (LLM_API_KEY or "").strip()

        if self._is_google_gemini(base_url):
            return self._generate_with_gemini_native(base_url, model, api_key, prompt, json_mode=json_mode)
        return self._generate_with_openai_compat(base_url, model, api_key, prompt)

    def _generate_with_gemini_native(
        self,
        base_url: str,
        model: str,
        api_key: str,
        prompt: str,
        json_mode: bool = False,
    ) -> str:
        if not api_key:
            raise RuntimeError("LLM_API_KEY is missing in .env for Gemini API.")
        clean_model = model.removeprefix("models/")
        endpoint = f"{base_url}/models/{clean_model}:generateContent"

        generation_config: dict[str, Any] = {
            "temperature": 0.2,
            "maxOutputTokens": 2200,
        }
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }
        request = urllib.request.Request(endpoint, data=payload, headers=headers)

        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                result = json.load(response)
        except urllib.error.HTTPError as error:
            detail = self._extract_http_error_detail(error)
            raise RuntimeError(
                f"Gemini API returned HTTP {error.code}{detail}. "
                f"Verify LLM_MODEL ({clean_model}) and LLM_API_KEY configuration."
            ) from error
        except urllib.error.URLError as error:
            raise RuntimeError(f"Could not reach Gemini API: {error.reason}") from error

        candidates = result.get("candidates") or []
        if not candidates:
            block_reason = (result.get("promptFeedback") or {}).get("blockReason")
            raise RuntimeError(
                f"Gemini returned no candidate response{f' ({block_reason})' if block_reason else ''}."
            )

        candidate = candidates[0]
        finish_reason = candidate.get("finishReason")
        parts = ((candidate.get("content") or {}).get("parts")) or []
        text = "".join(
            part.get("text", "")
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ).strip()

        if not text:
            raise RuntimeError(
                f"Gemini returned empty text (finishReason={finish_reason})."
            )
        return text

    def _generate_with_openai_compat(
        self,
        base_url: str,
        model: str,
        api_key: str,
        prompt: str,
    ) -> str:
        endpoint = base_url
        if not endpoint.endswith("/chat/completions"):
            if not endpoint.endswith("/v1"):
                endpoint += "/v1"
            endpoint += "/chat/completions"

        payload = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            "max_tokens": 2200,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        request = urllib.request.Request(endpoint, data=payload, headers=headers)

        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                result = json.load(response)
            return result["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as error:
            detail = self._extract_http_error_detail(error)
            raise RuntimeError(
                f"Language model provider returned HTTP {error.code}{detail}. "
                "Please verify LLM_API_KEY, LLM_BASE_URL, and LLM_MODEL configuration."
            ) from error

    @staticmethod
    def _extract_http_error_detail(error: urllib.error.HTTPError) -> str:
        try:
            body = json.loads(error.read().decode("utf-8", errors="ignore"))
            err_obj = body.get("error") if isinstance(body, dict) else None
            if isinstance(err_obj, dict):
                status_text = err_obj.get("status") or err_obj.get("code") or err_obj.get("type") or ""
                msg_text = err_obj.get("message") or ""
                if status_text and msg_text:
                    return f" ({status_text}: {msg_text[:180]})"
                if status_text:
                    return f" ({status_text})"
                if msg_text:
                    return f" ({msg_text[:180]})"
        except Exception:
            pass
        return ""

    def _call_llm(self, prompt: str, json_mode: bool = False) -> str:
        if self.llm is None:
            raise RuntimeError("No language model configured.")
        if self.llm == self._generate_with_configured_model:
            return self._generate_with_configured_model(prompt, json_mode=json_mode)
        return self.llm(prompt)

    def _is_ophthalmology_question(self, question: str) -> bool:
        tokens = set(re.findall(r"[a-zA-Z]+", (question or "").lower()))
        if tokens & _OPHTHALMOLOGY_TERMS:
            return True
        if any(stem in (question or "").lower() for stem in ("retin", "glaucom", "cataract", "macul", "ophthal", "eye", "vision")):
            return True
        return False

    def answer(self, question: str, evidence: list[dict[str, Any]]) -> tuple[str, str]:
        if not self._is_ophthalmology_question(question) and not evidence:
            return (
                "NOT_SUPPORTED",
                "I focus on eye health and ophthalmology topics. Please ask a question about eye diseases, retinal conditions, symptoms, prevention, or eye care.",
            )

        if not evidence:
            return (
                "NOT_SUPPORTED",
                "The available medical references do not provide sufficient information to answer this question.",
            )

        if self.llm is not None:
            prompt = build_prompt(question, evidence)
            try:
                output = self._call_llm(prompt, json_mode=False)
            except Exception as error:
                logger.warning("Configured language model request failed (%s); synthesizing grounded fallback.", error)
            else:
                if output and output.strip():
                    cleaned = _clean_chatbot_output(output)
                    if cleaned:
                        return "SUPPORTED", cleaned

        if not self._is_ophthalmology_question(question):
            return (
                "NOT_SUPPORTED",
                "I focus on eye health and ophthalmology topics. Please ask a question related to eye diseases, retinal health, vision symptoms, or eye care.",
            )

        paragraphs: list[str] = []
        seen_prefixes: set[str] = set()
        for item in evidence[:5]:
            passage = _clean_passage_for_patient(item.get("text") or "")
            if len(passage) < 40:
                continue
            prefix = passage[:80].lower()
            if prefix in seen_prefixes:
                continue
            seen_prefixes.add(prefix)
            paragraphs.append(f"- {passage}")
            if len(paragraphs) >= 4:
                break

        if not paragraphs:
            return (
                "NOT_SUPPORTED",
                "The available medical references do not provide sufficient clinical detail to answer this question.",
            )

        summary = "\n\n".join(paragraphs)
        verdict = "PARTIALLY_SUPPORTED" if len(paragraphs) < 2 else "SUPPORTED"
        return verdict, summary

    def treatment_plan(
        self,
        context: dict[str, Any],
        evidence: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if self.llm is None:
            raise TreatmentPlanGenerationError(
                "Treatment-plan generation requires LLM_BASE_URL and "
                "LLM_API_KEY. Configure them in .env and restart the RAG service."
            )
        if not evidence:
            raise TreatmentPlanGenerationError(
                "No relevant medical guideline passages were retrieved for this request."
            )

        prompt = build_treatment_plan_prompt(context, evidence)
        try:
            output = self._call_llm(prompt, json_mode=True)
        except Exception as error:
            logger.warning("Configured language model failed to generate treatment guidance: %s", error)
            raise TreatmentPlanGenerationError(str(error)) from error

        try:
            cleaned_output = _strip_json_fences(output) if output and output.strip() else ""
            result = json.loads(cleaned_output) if cleaned_output else None
        except Exception as error:
            logger.warning("Language model returned non-JSON treatment guidance.")
            raise TreatmentPlanGenerationError(
                "The language model returned an invalid treatment-plan JSON format."
            ) from error

        if not isinstance(result, dict):
            raise TreatmentPlanGenerationError(
                "The language model returned an invalid treatment-plan response."
            )

        required_strings = ("diseaseExplanation", "followUp")
        required_lists = ("treatmentPlan", "lifestyle", "warningSigns")
        if any(not isinstance(result.get(key), str) for key in required_strings):
            raise TreatmentPlanGenerationError(
                "The language model returned an incomplete treatment-plan response."
            )
        if any(
            not isinstance(result.get(key), list)
            or any(not isinstance(item, str) for item in result[key])
            for key in required_lists
        ):
            raise TreatmentPlanGenerationError(
                "The language model returned an invalid treatment-plan response."
            )

        guidance = {key: result[key].strip() for key in required_strings}
        guidance.update({
            key: [item.strip() for item in result[key] if item.strip()]
            for key in required_lists
        })
        if any(not guidance[key] for key in required_strings):
            raise TreatmentPlanGenerationError(
                "The language model returned an incomplete treatment-plan response."
            )
        return guidance
