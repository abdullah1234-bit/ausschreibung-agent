"""Asks an AI model for an answer in a fixed shape (JSON).

Answers are saved in data/cache, so asking the same thing twice costs nothing.
"""

import hashlib
import json
import os
from pathlib import Path

from . import tracing
from .config import CACHE_DIR, MODEL


class ModelError(RuntimeError):
    """The model gave no usable answer."""


NO_KEY = """No Gemini key found. Get a free one at https://aistudio.google.com/apikey
Then make a file named .env in the project folder with this one line:
GEMINI_API_KEY=your-key"""


class Gemini:
    def __init__(self, name: str = MODEL, cache: Path | None = CACHE_DIR):
        self.name = name
        self.cache = cache
        self.calls = 0  # real calls, not answers from the cache
        self._client = None

    def ask(self, rules: str, question: str, shape: dict, think: bool = False) -> dict:
        """think = the model may reason before it answers. Slower, but better at comparing. The price is one call either way."""
        key = hashlib.sha256(json.dumps([self.name, rules, question, shape] + ["think"] * think, sort_keys=True).encode()).hexdigest()
        saved = self.cache / f"{key}.json" if self.cache else None
        name = next(iter(shape.get("properties", {})), "answer")  # what we ask for: findings, answers, sentences ...
        if saved and saved.exists():
            answer = json.loads(saved.read_text(encoding="utf-8"))
            with tracing.call(name, self.name, rules, question, cached=True) as record:
                record(output=answer)
            return answer
        with tracing.call(name, self.name, rules, question, cached=False) as record:
            answer = self._call(rules, question, shape, think, record)
            record(output=answer)
        if saved:
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
        return answer

    def _call(self, rules: str, question: str, shape: dict, think: bool, record) -> dict:
        from google import genai
        from google.genai import errors, types

        if self._client is None:
            key = os.getenv("GEMINI_API_KEY")
            if not key:
                raise ModelError(NO_KEY)
            # 429 = too many requests, 5xx = Google is busy. Wait and try again.
            retry = types.HttpRetryOptions(
                attempts=5, initial_delay=2, max_delay=60, http_status_codes=[429, 500, 503, 504]
            )
            self._client = genai.Client(api_key=key, http_options=types.HttpOptions(retry_options=retry))
        self.calls += 1
        try:
            reply = self._client.models.generate_content(
                model=self.name,
                contents=question,
                config=types.GenerateContentConfig(
                    system_instruction=rules,
                    temperature=0,
                    response_mime_type="application/json",
                    response_json_schema=shape,
                    thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.HIGH) if think else None,
                ),
            )
        except errors.APIError as error:
            raise ModelError(f"Gemini said no: {error}") from error
        if used := reply.usage_metadata:
            answered = (used.candidates_token_count or 0) + (used.thoughts_token_count or 0)
            record(output=reply.text, usage_details={"input": used.prompt_token_count or 0, "output": answered})
        reason = reply.candidates[0].finish_reason if reply.candidates else None
        if reason != types.FinishReason.STOP:  # a cut-off list looks complete, so never accept it
            raise ModelError(f"Gemini did not finish its answer ({reason}).")
        try:
            return json.loads(reply.text)
        except (TypeError, ValueError) as error:
            raise ModelError("Gemini's answer was not valid JSON.") from error
