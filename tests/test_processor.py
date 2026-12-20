"""Tests for optional Ollama LLM transcript formatting and fallback."""

import urllib.request

import pytest

from core.config import load_settings
from core.processor import TextProcessor
from engines.ollama_engine import OllamaEngine


def _ollama_running() -> bool:
    try:
        urllib.request.urlopen("http://localhost:11434", timeout=1)
        return True
    except Exception:
        return False


requires_ollama = pytest.mark.skipif(not _ollama_running(), reason="Ollama is not running on localhost:11434")


def test_processor_raw_mode_skips_llm() -> None:
    processor = TextProcessor(enabled=True, mode="raw", ollama_engine=OllamaEngine())
    raw = "um hello this is raw text"
    res = processor.process(raw)
    assert res.text == raw
    assert res.mode == "raw"
    assert res.fallback_used is False


def test_processor_falls_back_when_ollama_unavailable() -> None:
    unreachable = OllamaEngine(base_url="http://127.0.0.1:1", timeout_seconds=1)
    processor = TextProcessor(enabled=True, mode="format", ollama_engine=unreachable)
    raw = "um hello world"
    res = processor.process(raw)
    assert res.text == raw
    assert res.fallback_used is True
    assert res.error is not None


@requires_ollama
def test_real_ollama_preserves_words_and_formats_list() -> None:
    settings = load_settings()
    engine = OllamaEngine(
        base_url=settings.llm.base_url,
        model=settings.llm.model,
        timeout_seconds=60,
    )
    processor = TextProcessor(enabled=True, mode="format", ollama_engine=engine)

    raw = (
        "um so I need to buy three things today first apples second bananas and third oranges "
        "also like we need to finish the report before five pm"
    )
    res = processor.process(raw)

    assert res.fallback_used is False
    lowered = res.text.lower()
    # Verify filler words and key words were preserved, not rewritten/removed
    assert "um" in lowered
    assert "like" in lowered
    assert "apples" in lowered
    assert "bananas" in lowered
    assert "oranges" in lowered
    # Verify formatting (punctuation or bullet list) was applied
    assert any(ch in res.text for ch in (".", ",", "-"))


@requires_ollama
def test_real_ollama_formats_imperative_prompt_without_answering() -> None:
    settings = load_settings()
    engine = OllamaEngine(
        base_url=settings.llm.base_url,
        model=settings.llm.model,
        timeout_seconds=60,
    )
    processor = TextProcessor(enabled=True, mode="format", ollama_engine=engine)

    raw = "analyze pieflow ui and suggest a theme for our own version i will attach the work we achieved so far"
    res = processor.process(raw)

    assert "attach" in res.text.lower()
    assert len(res.text.split()) <= len(raw.split()) + 6


def test_processor_rejects_expanded_llm_answer() -> None:
    class ChattyEngine:
        def chat(self, system_prompt: str, user_text: str) -> str:
            return "Sure! Here is a long essay answering your question: " + "word " * 50

    processor = TextProcessor(enabled=True, mode="format", ollama_engine=ChattyEngine())  # type: ignore[arg-type]
    raw = "suggest a theme for our app"
    res = processor.process(raw)
    assert res.text == raw
    assert res.fallback_used is True


def test_processor_transforms_prompt_polish_email() -> None:
    class FakeEngine:
        def chat(self, system_prompt: str, user_text: str) -> str:
            return f"TRANSFORMED: {user_text}"

    processor = TextProcessor(enabled=True, mode="format", ollama_engine=FakeEngine())  # type: ignore[arg-type]
    for kind in ("prompt", "polish", "email"):
        res = processor.transform("hello world", kind)
        assert res.fallback_used is False
        assert res.mode == kind
        assert res.text == "TRANSFORMED: hello world"
