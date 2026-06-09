from __future__ import annotations

import json
import os
from typing import Any


class LLMClient:
    def __init__(self) -> None:
        self.api_key = os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY not set. Configure to use the LLM client.")
        try:
            from openai import OpenAI
        except Exception as exc:  # pragma: no cover - runtime import
            raise RuntimeError("openai package not installed") from exc
        self._client = OpenAI(api_key=self.api_key)
        self.model = os.getenv("UDA_LLM_MODEL", "gpt-4o-mini")

    def extract_json(self, prompt: str, model: str | None = None, json_schema: str | None = None) -> Any:
        selected_model = model or self.model
        system_content = "You are a semantic data extraction engine. Reply ONLY with valid JSON."
        if json_schema:
            system_content += " The expected JSON schema is provided. Ensure the output strictly follows it."

        messages = [
            {"role": "system", "content": system_content},
            {"role": "user", "content": prompt},
        ]
        if json_schema:
            # append schema as a user instruction to help the model
            messages.append({"role": "user", "content": f"JSON_SCHEMA:\n{json_schema}"})

        client: Any = self._client
        resp = client.chat.completions.create(
            model=selected_model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0,
        )
        text = resp.choices[0].message.content or ""
        # try to parse JSON out of the response
        try:
            return json.loads(text)
        except Exception:
            # attempt to extract JSON block
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                snippet = text[start : end + 1]
                try:
                    return json.loads(snippet)
                except Exception:
                    pass
        raise RuntimeError("LLM did not return valid JSON")
