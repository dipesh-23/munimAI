"""Tests for Gemini client."""

import pytest
import os
import logging
from unittest.mock import patch, MagicMock
from google.api_core import exceptions as google_exceptions

from src.gemini_client import call_gemini, configure_gemini
from tests.fake_gemini import FakeGenerativeModel


INVENTED_KEY = "invented-key-for-offline-tests"


@pytest.fixture
def invented_key(monkeypatch):
    """call_gemini needs some key before it reaches the stand-in model. This one is not real."""
    monkeypatch.setenv("GEMINI_API_KEY", INVENTED_KEY)


# ============================================================
# Unit Tests (fake model, no API calls)
# ============================================================

def test_gemini_returns_text_and_tokens(invented_key):
    """
    Basic test: call_gemini should return reply text and token counts.
    """
    fake_model = FakeGenerativeModel(responses=["Hello, I am MunimAI!"])
    
    with patch("src.gemini_client.genai.GenerativeModel", return_value=fake_model):
        result = call_gemini(
            message="What is MunimAI?",
            system_instruction="You are a helpful assistant.",
        )
    
    assert result["reply"] == "Hello, I am MunimAI!"
    assert result["prompt_tokens"] > 0
    assert result["completion_tokens"] > 0
    assert result["total_tokens"] > 0
    assert result["total_tokens"] == result["prompt_tokens"] + result["completion_tokens"]


def test_gemini_retry_on_503(invented_key):
    """
    When Gemini returns 503 three times, it should retry and then fail with a user-friendly error.
    """
    # Fail 3 times (all retries exhausted)
    fake_model = FakeGenerativeModel(fail_times=3)
    
    with patch("src.gemini_client.genai.GenerativeModel", return_value=fake_model):
        with pytest.raises(RuntimeError, match="AI service unavailable"):
            call_gemini(
                message="Test",
                system_instruction="Test",
                max_retries=3,
            )
    
    # Should have tried 3 times
    assert len(fake_model.calls) == 3


def test_gemini_success_after_retry(invented_key):
    """
    If Gemini fails twice but succeeds on the third attempt, it should return the response.
    """
    # Fail 2 times, then succeed
    fake_model = FakeGenerativeModel(
        responses=["Success!"],
        fail_times=2,
    )
    
    with patch("src.gemini_client.genai.GenerativeModel", return_value=fake_model):
        result = call_gemini(
            message="Test",
            system_instruction="Test",
            max_retries=3,
        )
    
    assert result["reply"] == "Success!"
    # Should have tried 3 times total (2 failures + 1 success)
    assert len(fake_model.calls) == 3


def test_gemini_key_not_logged(caplog, invented_key):
    """
    The API key should never appear in logs, even in error messages.
    """
    fake_model = FakeGenerativeModel(responses=["Test response"])
    
    with patch("src.gemini_client.genai.GenerativeModel", return_value=fake_model):
        with caplog.at_level(logging.INFO):
            result = call_gemini(
                message="Test",
                system_instruction="Test",
            )
    
    # Check all log messages
    assert caplog.records, "Nothing was logged, so this test would prove nothing"
    for record in caplog.records:
        assert INVENTED_KEY not in record.getMessage()


def test_gemini_timeout_config(invented_key):
    """
    The timeout should be passed to the API request options.
    """
    fake_model = FakeGenerativeModel(responses=["Test"])
    
    with patch("src.gemini_client.genai.GenerativeModel", return_value=fake_model):
        result = call_gemini(
            message="Test",
            system_instruction="Test",
            timeout=15,
        )
    
    # Check that timeout was passed
    assert len(fake_model.calls) == 1
    assert fake_model.calls[0]["request_options"]["timeout"] == 15


def test_gemini_temperature_config(invented_key):
    """
    The temperature should be passed to the generation config.
    """
    fake_model = FakeGenerativeModel(responses=["Test"])
    
    with patch("src.gemini_client.genai.GenerativeModel", return_value=fake_model):
        result = call_gemini(
            message="Test",
            system_instruction="Test",
            temperature=0.0,
        )
    
    # Check that temperature was passed
    assert len(fake_model.calls) == 1
    gen_config = fake_model.calls[0]["generation_config"]
    assert gen_config.temperature == 0.0


def test_gemini_empty_message(invented_key):
    """
    Empty messages should raise ValueError.
    """
    with pytest.raises(ValueError, match="Message cannot be empty"):
        call_gemini(
            message="",
            system_instruction="Test",
        )
    
    with pytest.raises(ValueError, match="Message cannot be empty"):
        call_gemini(
            message="   ",  # Only whitespace
            system_instruction="Test",
        )


def test_gemini_other_error(invented_key):
    """
    Non-503 errors should fail immediately (no retries).
    """
    fake_model = FakeGenerativeModel(
        fail_with=ValueError("Invalid request (fake)")
    )
    
    with patch("src.gemini_client.genai.GenerativeModel", return_value=fake_model):
        with pytest.raises(RuntimeError, match="AI service error"):
            call_gemini(
                message="Test",
                system_instruction="Test",
                max_retries=3,
            )
    
    # Should have tried only once (no retries for non-503 errors)
    assert len(fake_model.calls) == 1


def test_gemini_configure_without_key():
    """
    configure_gemini should return False if GEMINI_API_KEY is not set.
    """
    with patch.dict(os.environ, {}, clear=True):
        result = configure_gemini()
        assert result is False


# ============================================================
# Live Tests (real API, requires GEMINI_API_KEY)
# ============================================================

@pytest.mark.live
def test_gemini_live_call():
    """
    Live test: make a real API call to Gemini.
    
    Run with: RUN_LIVE=1 pytest -m live
    """
    if not os.getenv("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")
    
    result = call_gemini(
        message="What is 2 + 2?",
        system_instruction="You are a helpful math assistant. Reply in English.",
        temperature=0.0,
    )
    
    # Check structure
    assert "reply" in result
    assert "prompt_tokens" in result
    assert "completion_tokens" in result
    assert "total_tokens" in result
    
    # Check values
    assert isinstance(result["reply"], str)
    assert len(result["reply"]) > 0
    assert result["prompt_tokens"] > 0
    assert result["completion_tokens"] > 0
    assert result["total_tokens"] > 0
    
    # The answer should contain "4"
    assert "4" in result["reply"]
    
    print(f"\nLive test result:")
    print(f"Reply: {result['reply']}")
    print(f"Tokens: {result['total_tokens']}")


@pytest.mark.live
def test_gemini_live_hindi():
    """
    Live test: check that the model replies in Hindi when instructed.
    
    Run with: RUN_LIVE=1 pytest -m live
    """
    if not os.getenv("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")
    
    result = call_gemini(
        message="MunimAI kya hai?",
        system_instruction="You are MunimAI, an AI payment assistant. Reply in Hindi.",
        temperature=0.7,
    )
    
    # Check that we got a response
    assert len(result["reply"]) > 0
    assert result["total_tokens"] > 0
    
    print(f"\nHindi test result:")
    print(f"Reply: {result['reply']}")
    print(f"Tokens: {result['total_tokens']}")
