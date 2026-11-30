from __future__ import annotations

import json
import logging
import urllib.request
from typing import Any

from ..config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
from .prompt import build_prompt, build_treatment_plan_prompt

logger = logging.getLogger(__name__)


class TreatmentPlanGenerationError(RuntimeError):
    pass


class AnswerGenerator:
    def __init__(self, llm=None) -> None:
        self.llm = llm or (self._generate_with_configured_model if LLM_BASE_URL else None)

    def _generate_with_configured_model(self, prompt: str) -> str:
        endpoint = LLM_BASE_URL.rstrip("/")
        if not endpoint.endswith("/chat/completions"):
            if not endpoint.endswith("/v1"):
                endpoint += "/v1"
            endpoint += "/chat/completions"

        payload = json.dumps({
            "model": LLM_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            "max_tokens": 2200,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if LLM_API_KEY:
            headers["Authorization"] = f"Bearer {LLM_API_KEY}"
        request = urllib.request.Request(endpoint, data=payload, headers=headers)

        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.load(response)
        return result["choices"][0]["message"]["content"]

    def answer(self, question: str, evidence: list[dict[str, Any]]) -> tuple[str, str]:
        if not evidence:
            return "NOT_SUPPORTED", "The provided PDF does not contain sufficient evidence to answer this question."

        if self.llm is not None:
            prompt = build_prompt(question, evidence)
            try:
                output = self.llm(prompt)
            except Exception:
                logger.warning("Configured language model request failed; returning retrieved evidence instead.")
            else:
                if output and output.strip():
                    return "SUPPORTED", output.strip()

        points: list[str] = []
        for item in evidence[:5]:
            text = (item.get("text") or "").strip()
            if not text:
                continue

            lines = text.splitlines()
            if lines and lines[0].startswith("Section: "):
                lines = lines[1:]
            passage = " ".join(line.strip() for line in lines if line.strip())
            if not passage:
                continue

            section = item.get("section") or item.get("subsection") or "Retrieved evidence"
            page_start = item.get("page_start")
            page_end = item.get("page_end")
            if page_start is None:
                page_label = "page unavailable"
            elif page_end is None or page_end == page_start:
                page_label = f"PDF p. {page_start}"
            else:
                page_label = f"PDF pp. {page_start}-{page_end}"
            points.append(f"{len(points) + 1}. **{section} ({page_label})**\n\n{passage}")

        if not points:
            return "NOT_SUPPORTED", "The provided PDF does not contain sufficient evidence to answer this question."

        grounded = "## Key points\n\n" + "\n\n".join(points)
        if len(evidence) < 2:
            return "PARTIALLY_SUPPORTED", f"Based on the available PDF evidence:\n\n{grounded}"
        return "SUPPORTED", f"Based on the retrieved PDF evidence:\n\n{grounded}"

    def treatment_plan(
        self,
        context: dict[str, Any],
        evidence: list[dict[str, Any]],
    ) -> dict[str, Any]:
        insufficient = (
            "The retrieved medical evidence does not provide sufficient support "
            "for this guidance."
        )
        fallback = {
            "diseaseExplanation": insufficient,
            "treatmentPlan": [],
            "lifestyle": [],
            "followUp": insufficient,
            "warningSigns": [],
        }
        if not evidence:
            return fallback
        if self.llm is None:
            raise TreatmentPlanGenerationError(
                "Treatment-plan generation requires LLM_BASE_URL and "
                "LLM_API_KEY. Configure them in .env and restart the RAG service."
            )

        prompt = build_treatment_plan_prompt(context, evidence)
        try:
            output = self.llm(prompt)
            result = json.loads(output) if output and output.strip() else None
        except Exception as error:
            logger.warning("Configured language model failed to generate treatment guidance.")
            raise TreatmentPlanGenerationError(
                "The configured language model could not generate treatment guidance."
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
