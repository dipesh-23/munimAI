"""Fake Gemini client for testing without API calls."""

from typing import List, Optional


class FakeUsageMetadata:
    """Fake usage metadata that mimics Gemini's response."""
    
    def __init__(self, prompt_tokens: int = 10, completion_tokens: int = 20):
        self.prompt_token_count = prompt_tokens
        self.candidates_token_count = completion_tokens
        self.total_token_count = prompt_tokens + completion_tokens


class FakeCandidate:
    """Fake candidate that mimics Gemini's candidate structure."""
    
    def __init__(self, text: str):
        self.content = type('Content', (), {'parts': [type('Part', (), {'text': text})()]})()


class FakeResponse:
    """Fake response that mimics Gemini's GenerateContentResponse."""
    
    def __init__(self, text: str, usage: Optional[FakeUsageMetadata] = None):
        self.text = text
        self.usage_metadata = usage or FakeUsageMetadata()
        self.candidates = [FakeCandidate(text)]


class FakeGenerativeModel:
    """
    Fake Gemini GenerativeModel for testing.
    
    Can be configured to:
    - Return canned responses
    - Fail a certain number of times with ServiceUnavailable
    - Simulate other errors
    """
    
    def __init__(
        self,
        responses: Optional[List[str]] = None,
        fail_times: int = 0,
        fail_with: Optional[Exception] = None,
    ):
        """
        Args:
            responses: List of responses to return in order
            fail_times: Number of times to raise ServiceUnavailable before succeeding
            fail_with: Exception to raise instead of returning a response
        """
        self.responses = responses or ["Fake response"]
        self.response_index = 0
        self.fail_count = 0
        self.fail_times = fail_times
        self.fail_with = fail_with
        self.calls = []  # Track all calls for verification
    
    def generate_content(
        self,
        message: str,
        generation_config=None,
        request_options=None,
    ):
        """
        Generate content (fake).
        
        Records the call and either:
        - Raises an exception if configured to fail
        - Returns the next canned response
        """
        self.calls.append({
            "message": message,
            "generation_config": generation_config,
            "request_options": request_options,
        })
        
        # Simulate failures
        if self.fail_count < self.fail_times:
            self.fail_count += 1
            # Import here to avoid circular dependency
            from google.api_core import exceptions as google_exceptions
            raise google_exceptions.ServiceUnavailable("503 Service Unavailable (fake)")
        
        if self.fail_with:
            raise self.fail_with
        
        # Return next response
        if self.response_index >= len(self.responses):
            response = self.responses[-1]  # Repeat last response
        else:
            response = self.responses[self.response_index]
            self.response_index += 1
        
        # Fake token counts
        prompt_tokens = len(message.split())
        completion_tokens = len(response.split())
        
        return FakeResponse(
            text=response,
            usage=FakeUsageMetadata(prompt_tokens, completion_tokens),
        )


def create_fake_model(
    model_name: str,
    system_instruction: str = "",
    **kwargs
) -> FakeGenerativeModel:
    """
    Factory function that mimics genai.GenerativeModel().
    
    This is used to patch genai.GenerativeModel in tests.
    """
    # Extract fake configuration from kwargs if present
    responses = kwargs.get("_fake_responses")
    fail_times = kwargs.get("_fake_fail_times", 0)
    fail_with = kwargs.get("_fake_fail_with")
    
    return FakeGenerativeModel(
        responses=responses,
        fail_times=fail_times,
        fail_with=fail_with,
    )
