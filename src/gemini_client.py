"""Gemini API client with retry logic, token tracking, and vision support."""

import os
import time
import logging
from typing import Optional, Dict, Any
from pathlib import Path
from dotenv import load_dotenv

try:
    import google.generativeai as genai
    from google.api_core import exceptions as google_exceptions
    from PIL import Image
except ImportError:
    # Allow module to load even if genai is not installed (for testing)
    genai = None
    google_exceptions = None
    Image = None

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)

# The only place with the model name. The lite model has the higher free daily limit.
GEMINI_MODEL = "gemini-3.5-flash-lite"


class UnusableAnswer(RuntimeError):
    """Gemini answered, but the answer was blocked or has no text."""


def _request_options(timeout: int) -> Dict[str, Any]:
    """
    Options for one request.

    The Google library repeats a failed request on its own, without telling us.
    retry=None switches that off, so one attempt in our own loop is one request.
    """
    return {"timeout": timeout, "retry": None}


def configure_gemini() -> bool:
    """
    Configure the Gemini API with the key from environment.
    Returns True if configured successfully, False otherwise.
    """
    if genai is None:
        logger.error("google-generativeai is not installed")
        return False
    
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        logger.error("GEMINI_API_KEY not found in environment")
        return False
    
    # Never log the actual key
    logger.info("Configuring Gemini API (key present: %s)", bool(api_key))
    genai.configure(api_key=api_key)
    return True


def call_gemini(
    message: str,
    system_instruction: str,
    timeout: int = 10,  # Reduced from 30 to 10 seconds
    max_retries: int = 3,
) -> Dict[str, Any]:
    """
    Call Gemini API with retry logic.
    
    Args:
        message: User's message
        system_instruction: System instruction (includes language preference)
        timeout: Timeout in seconds per attempt. Default 10.
        max_retries: Number of retry attempts on 503 errors. Default 3.
    
    Returns:
        {
            "reply": str,
            "prompt_tokens": int,
            "completion_tokens": int,
            "total_tokens": int
        }
    
    Raises:
        RuntimeError: If API is not configured or all retries fail
    """
    if not configure_gemini():
        raise RuntimeError("Gemini API is not configured. Check GEMINI_API_KEY.")
    
    if not message or not message.strip():
        raise ValueError("Message cannot be empty")
    
    model = genai.GenerativeModel(
        model_name=GEMINI_MODEL,
        system_instruction=system_instruction,
    )
    
    # Retry loop
    attempt = 0
    backoff_seconds = 1  # Start with 1 second
    
    while attempt < max_retries:
        try:
            logger.info(
                "Calling Gemini (attempt %d/%d, timeout=%ds)",
                attempt + 1,
                max_retries,
                timeout,
            )
            
            # Make the API call
            response = model.generate_content(
                message,
                request_options=_request_options(timeout),
            )
            
            # Extract reply - check if response is blocked or has no candidates
            if not response.candidates or not response.candidates[0].content.parts:
                logger.warning("Gemini returned empty response or blocked content")
                raise RuntimeError("AI service returned no content. Please rephrase your question.")
            
            reply = response.text
            
            # Extract token usage
            usage = response.usage_metadata
            prompt_tokens = usage.prompt_token_count if usage else 0
            completion_tokens = usage.candidates_token_count if usage else 0
            total_tokens = usage.total_token_count if usage else 0
            
            logger.info(
                "Gemini call successful (tokens: prompt=%d, completion=%d, total=%d)",
                prompt_tokens,
                completion_tokens,
                total_tokens,
            )
            
            return {
                "reply": reply,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            }
        
        except google_exceptions.ServiceUnavailable as e:
            # 503 error - retry with exponential backoff
            attempt += 1
            if attempt >= max_retries:
                logger.error("Gemini API unavailable after %d attempts", max_retries)
                raise RuntimeError("AI service unavailable. Please try again.") from None
            
            logger.warning(
                "Gemini returned 503, retrying in %ds (attempt %d/%d)",
                backoff_seconds,
                attempt + 1,
                max_retries,
            )
            time.sleep(backoff_seconds)
            backoff_seconds *= 2  # Exponential backoff: 1s, 2s, 4s
        
        except google_exceptions.DeadlineExceeded as e:
            # 504 timeout - retry with exponential backoff
            attempt += 1
            if attempt >= max_retries:
                logger.error("Gemini API timeout after %d attempts", max_retries)
                raise RuntimeError("AI service timeout. Please try again.") from None
            
            logger.warning(
                "Gemini timed out, retrying in %ds (attempt %d/%d)",
                backoff_seconds,
                attempt + 1,
                max_retries,
            )
            time.sleep(backoff_seconds)
            backoff_seconds *= 2  # Exponential backoff: 1s, 2s, 4s
        
        except AttributeError as e:
            # This often happens when response.text is not accessible
            logger.error("Gemini response format error: %s", type(e).__name__)
            raise RuntimeError("AI service returned an unexpected response format.") from None
        
        except google_exceptions.ResourceExhausted as e:
            # 429 quota exceeded - don't retry
            logger.error("Gemini API quota exceeded: %s", type(e).__name__)
            raise RuntimeError("API quota exceeded. Please try again later (quota resets daily).") from None
        
        except Exception as e:
            # Other errors - fail immediately. The error text may contain the key or
            # text from an invoice, so only its type is logged.
            logger.error("Gemini API error: %s", type(e).__name__)
            raise RuntimeError("AI service error. Please try again.") from None
    
    # Should never reach here
    raise RuntimeError("AI service unavailable. Please try again.")


def file_type(path) -> str:
    """
    The type of a bill, from its first bytes and not from its name. No extra system
    library is needed for this, so it works the same on Windows, macOS and Linux.
    """
    with open(path, "rb") as file:
        start = file.read(1024)
    if start.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if start.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if start[:4] == b"RIFF" and start[8:12] == b"WEBP":
        return "image/webp"
    if b"%PDF-" in start:  # a PDF may have a few other bytes before its header
        return "application/pdf"
    return "unknown"


def call_gemini_vision(
    image_path: str,
    prompt: str,
    mime_type: Optional[str] = None,
    timeout: int = 10,
    max_retries: int = 2,
) -> Dict[str, Any]:
    """
    Call Gemini Vision API to extract data from image or PDF.
    
    Args:
        image_path: Path to image or PDF file
        prompt: Extraction prompt
        mime_type: MIME type (e.g., "image/jpeg", "application/pdf"). Auto-detected if None.
        timeout: Timeout in seconds per attempt. Default 10.
        max_retries: Number of retry attempts. Default 2.
    
    Returns:
        {
            "reply": str (JSON response),
            "prompt_tokens": int,
            "completion_tokens": int,
            "total_tokens": int
        }
    
    Raises:
        UnusableAnswer: If Gemini answered, but the answer was blocked or has no text
        RuntimeError: If API is not configured or all retries fail
        FileNotFoundError: If image file doesn't exist
        ValueError: If the file is damaged or its format is not supported
    """
    if not configure_gemini():
        raise RuntimeError("Gemini API is not configured. Check GEMINI_API_KEY.")
    
    # Validate file exists
    file_path = Path(image_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Image file not found: {image_path}")
    
    # Auto-detect MIME type if not provided
    if mime_type is None:
        mime_type = file_type(file_path)
    
    # Validate supported formats
    supported_mimes = [
        "image/jpeg", "image/jpg", "image/png", "image/webp",
        "application/pdf"
    ]
    if mime_type not in supported_mimes:
        raise ValueError(f"Unsupported file type: {mime_type}. Supported: {supported_mimes}")
    
    # Configure the model
    model = genai.GenerativeModel(
        model_name=GEMINI_MODEL,
    )
    
    generation_config = genai.types.GenerationConfig(
        response_mime_type="application/json",  # Force JSON output
    )
    
    # A damaged photo is noticed here, before anything is sent. "with" also closes
    # the file, because Windows does not allow an open file to be moved or deleted.
    if mime_type.startswith("image"):
        if Image is None:
            raise RuntimeError("PIL (Pillow) is not installed")
        try:
            with Image.open(file_path) as photo:
                photo.load()
        except Exception:
            raise ValueError("The photo is damaged") from None
    
    # Photos and PDFs are sent the same way: the type and the original bytes.
    # The pinned library has no types.Part or types.Blob, but it accepts this form.
    content = [prompt, {"mime_type": mime_type, "data": file_path.read_bytes()}]
    
    # Retry loop
    attempt = 0
    backoff_seconds = 1
    
    while attempt < max_retries:
        try:
            logger.info(
                "Calling Gemini Vision (attempt %d/%d, mime=%s)",
                attempt + 1, max_retries, mime_type,
            )
            
            response = model.generate_content(
                content,
                generation_config=generation_config,
                request_options=_request_options(timeout),
            )
            
            # The library raises ValueError here when the answer was blocked
            try:
                reply = response.text
            except ValueError:
                raise UnusableAnswer("Gemini gave no usable answer") from None
            
            # Extract token usage
            usage = response.usage_metadata
            tokens = {
                "prompt_tokens": usage.prompt_token_count,
                "completion_tokens": usage.candidates_token_count,
                "total_tokens": usage.total_token_count,
            }
            
            logger.info(
                "Gemini Vision succeeded: %d tokens (prompt: %d, completion: %d)",
                tokens["total_tokens"],
                tokens["prompt_tokens"],
                tokens["completion_tokens"],
            )
            
            return {
                "reply": reply,
                **tokens,
            }
        
        except UnusableAnswer:
            logger.error("Gemini Vision gave no usable answer")
            raise
        
        except google_exceptions.ServiceUnavailable as e:
            # 503 - retry with exponential backoff
            attempt += 1
            if attempt >= max_retries:
                logger.error("Gemini Vision API unavailable after %d attempts", max_retries)
                raise RuntimeError("AI service unavailable. Please try again later.") from None
            
            logger.warning(
                "Gemini Vision unavailable, retrying in %ds (attempt %d/%d)",
                backoff_seconds,
                attempt + 1,
                max_retries,
            )
            time.sleep(backoff_seconds)
            backoff_seconds *= 2
        
        except google_exceptions.DeadlineExceeded as e:
            # 504 timeout - retry
            attempt += 1
            if attempt >= max_retries:
                logger.error("Gemini Vision API timeout after %d attempts", max_retries)
                raise RuntimeError("AI service timeout. Please try again.") from None
            
            logger.warning(
                "Gemini Vision timed out, retrying in %ds (attempt %d/%d)",
                backoff_seconds,
                attempt + 1,
                max_retries,
            )
            time.sleep(backoff_seconds)
            backoff_seconds *= 2
        
        except google_exceptions.ResourceExhausted as e:
            # 429 quota exceeded - don't retry
            logger.error("Gemini Vision API quota exceeded: %s", type(e).__name__)
            raise RuntimeError("API quota exceeded. Please try again later.") from None
        
        except AttributeError as e:
            # Response format error
            logger.error("Gemini Vision response format error: %s", type(e).__name__)
            raise UnusableAnswer("AI service returned unexpected response format.") from None
        
        except Exception as e:
            # Catch-all
            logger.error("Unexpected error calling Gemini Vision: %s", type(e).__name__)
            raise RuntimeError(f"AI service error: {type(e).__name__}") from None
    
    # Should never reach here
    raise RuntimeError("Gemini Vision API call failed after maximum retries")


if __name__ == "__main__":
    # Quick test
    logging.basicConfig(level=logging.INFO)
    
    try:
        result = call_gemini(
            message="What is 2 + 2?",
            system_instruction="You are a helpful math assistant. Reply in English.",
        )
        print(f"Reply: {result['reply']}")
        print(f"Tokens: {result['total_tokens']}")
    except Exception as e:
        print(f"Error: {e}")
