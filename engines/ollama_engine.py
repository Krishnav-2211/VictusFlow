"""Local Ollama HTTP client for optional transcript formatting."""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class OllamaError(Exception):
    """Raised when the local Ollama service fails or returns an invalid response."""


class OllamaEngine:
    """Minimal, dependency-free HTTP client for local Ollama."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.2:3b",
        timeout_seconds: int = 15,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def chat(self, system_prompt: str, user_text: str) -> str:
        """Send a non-streaming chat completion request to local Ollama."""
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "stream": False,
            "options": {
                "temperature": 0.0,
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
            ],
        }

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace").strip()
            raise OllamaError(f"Ollama HTTP {exc.code}: {detail or exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise OllamaError(f"Could not connect to Ollama at {self.base_url}: {exc.reason}") from exc
        except TimeoutError as exc:
            raise OllamaError(f"Ollama timed out after {self.timeout_seconds}s.") from exc
        except OSError as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise OllamaError(f"Invalid JSON from Ollama: {exc}") from exc

        message = data.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise OllamaError("Unexpected Ollama response format (missing message.content).")

        content = message["content"].strip()
        if not content:
            raise OllamaError("Ollama returned an empty response.")

        return content
