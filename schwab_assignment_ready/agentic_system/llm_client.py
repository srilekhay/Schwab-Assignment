"""Optional Anthropic Claude client.

The project works fully offline in deterministic demo mode. When
ANTHROPIC_API_KEY is present and --llm is enabled, agents can call Claude
through the Anthropic Messages API. No SDK is required; this keeps setup
small and makes the LLM integration easy to inspect.
"""
import json
import os
import urllib.request
import urllib.error


class LLMClient:
    def __init__(self, model=None, timeout=90):
        self.api_key = os.getenv("ANTHROPIC_API_KEY")
        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
        self.timeout = timeout

    @property
    def available(self):
        return bool(self.api_key)

    def complete(self, system: str, user: str, max_tokens: int = 4000) -> str:
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Run without --llm for demo mode.")

        payload = json.dumps({
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }).encode("utf-8")

        request = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=payload,
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Anthropic API error {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not reach Anthropic API: {exc.reason}") from exc

        text_parts = [b.get("text", "") for b in body.get("content", []) if b.get("type") == "text"]
        if not text_parts:
            raise RuntimeError("Anthropic returned no text content.")
        return "\n".join(text_parts).strip()

    @staticmethod
    def extract_json(text: str):
        """Accept raw JSON or JSON inside a markdown code fence."""
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1]
            cleaned = cleaned.rsplit("```", 1)[0].strip()
        return json.loads(cleaned)
