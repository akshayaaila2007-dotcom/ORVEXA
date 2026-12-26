"""LLM access (Groq primary, Gemini optional) via their REST APIs.

Only structured calls are made by the agents: ``complete_json`` asks for JSON and
validates that required keys are present, retrying once with a repair prompt.
"""
from __future__ import annotations

import logging
from typing import Any

from config import get_settings
from services.http_client import NotConfiguredError, ServiceError, request_json
from utils.helpers import extract_json

log = logging.getLogger(__name__)
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMService:
    def __init__(self, settings=None):
        self.settings = settings or get_settings()

    @property
    def provider(self) -> str:
        return self.settings.llm_provider

    def is_configured(self) -> bool:
        return self.settings.has_llm

    def enrichment_enabled(self) -> bool:
        """Agents call the LLM for optional enrichment only when this is True."""
        return self.is_configured() and self.settings.llm_enrichment

    def complete(self, system: str, user: str, *, json_mode: bool = False,
                 temperature: float | None = None, max_tokens: int | None = None) -> str:
        if not self.is_configured():
            raise NotConfiguredError(
                f"No API key for LLM provider '{self.provider}'. Add it in Settings or your .env file.", self.provider)
        temperature = self.settings.llm_temperature if temperature is None else temperature
        max_tokens = max_tokens or self.settings.llm_max_tokens
        if self.provider == "gemini":
            return self._gemini(system, user, json_mode, temperature, max_tokens)
        return self._groq(system, user, json_mode, temperature, max_tokens)

    # -- providers -----------------------------------------------------------
    def _groq(self, system, user, json_mode, temperature, max_tokens) -> str:
        body: dict[str, Any] = {
            "model": self.settings.groq_model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature, "max_tokens": max_tokens, "seed": self.settings.llm_seed,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        data = request_json("POST", GROQ_URL, "Groq", json_body=body, retries=2, timeout=60,
                            headers={"Authorization": f"Bearer {self.settings.groq_api_key}"})
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ServiceError("Groq: unexpected response format.", "Groq") from None
        if not text:
            raise ServiceError("Groq: empty response.", "Groq")
        return text

    def _gemini(self, system, user, json_mode, temperature, max_tokens) -> str:
        gen: dict[str, Any] = {"temperature": temperature, "maxOutputTokens": max_tokens}
        if json_mode:
            gen["responseMimeType"] = "application/json"
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": gen}
        url = GEMINI_URL.format(model=self.settings.gemini_model)
        data = request_json("POST", url, "Gemini", json_body=body, retries=2, timeout=60,
                            headers={"x-goog-api-key": self.settings.gemini_api_key})
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError):
            raise ServiceError("Gemini: response had no text (it may have been blocked).", "Gemini") from None
        return text

    # -- structured output -----------------------------------------------------
    def complete_json(self, system: str, user: str, required_keys: list[str] | None = None,
                      temperature: float | None = None, max_tokens: int | None = None) -> Any:
        """Return parsed JSON; retries once with a repair instruction on bad output."""
        system = system + "\nRespond with a single valid JSON value only - no prose, no markdown fences."
        prompt, last_err = user, "unknown"
        for attempt in range(2):
            raw = self.complete(system, prompt, json_mode=True, temperature=temperature, max_tokens=max_tokens)
            try:
                parsed = extract_json(raw)
                missing = [k for k in (required_keys or []) if not isinstance(parsed, dict) or k not in parsed]
                if not missing:
                    return parsed
                last_err = f"missing keys {missing}"
            except ValueError as exc:
                last_err = str(exc)
            log.warning("LLM JSON invalid (%s); attempt %d", last_err, attempt + 1)
            prompt = (user + f"\n\nYour previous reply was invalid ({last_err}). "
                      f"Return ONLY valid JSON containing keys: {required_keys or 'as requested'}.")
        raise ServiceError(f"{self.provider}: model did not return valid JSON ({last_err}).", self.provider)


def get_llm() -> LLMService:
    return LLMService()
