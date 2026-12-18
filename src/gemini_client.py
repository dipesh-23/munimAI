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
    temperature: float = 0.7,
    timeout: int = 10,  # Reduced from 30 to 10 seconds
    max_retries: int = 3,
) -> Dict[str, Any]:
    """
    Call Gemini API with retry logic.
    
    Args:
        message: User's message
        system_instruction: System instruction (includes language preference)
        temperature: 0.0 (deterministic) to 1.0 (creative). Default 0.7 for chat.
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
    
    # Configure the model (using lite version for higher quota)
    model = genai.GenerativeModel(
        model_name="gemini-3.5-flash-lite",  # Lite has 1500 requests/day vs 20 for standard
        system_instruction=system_instruction,
    )
    
    generation_config = genai.types.GenerationConfig(
        temperature=temperature,
    )
    
    # Retry loop
    attempt = 0
    backoff_seconds = 1  # Start with 1 second
    
    while attempt < max_retries:
        try:
            logger.info(
                "Calling Gemini (attempt %d/%d, temp=%.1f, timeout=%ds)",
                attempt + 1,
                max_retries,
                temperature,
                timeout,
            )
            
            # Make the API call
            response = model.generate_content(
                message,
                generation_config=generation_config,
                request_options={"timeout": timeout},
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
                raise RuntimeError("AI service unavailable. Please try again.") from e
            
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
                raise RuntimeError("AI service timeout. Please try again.") from e
            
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
            logger.error("Gemini response format error: %s", str(e))
            raise RuntimeError("AI service returned an unexpected response format.") from e
        
        except google_exceptions.ResourceExhausted as e:
            # 429 quota exceeded - don't retry
            logger.error("Gemini API quota exceeded: %s", str(e))
            raise RuntimeError("API quota exceeded. Please try again later (quota resets daily).") from e
        
        except Exception as e:
            # Other errors - fail immediately
            # Redact API key from error message if present
            error_msg = str(e)
            api_key = os.getenv("GEMINI_API_KEY", "")
            if api_key and api_key in error_msg:
                error_msg = error_msg.replace(api_key, "[REDACTED]")
            
            logger.error("Gemini API error: %s", error_msg)
            raise RuntimeError("AI service error. Please try again.") from e
    
    # Should never reach here
    raise RuntimeError("AI service unavailable. Please try again.")


def call_gemini_vision(
    image_path: str,
    prompt: str,
    mime_type: Optional[str] = None,
    temperature: float = 0.0,
    timeout: int = 10,
    max_retries: int = 2,
) -> Dict[str, Any]:
    """
    Call Gemini Vision API to extract data from image or PDF.
    
    Args:
        image_path: Path to image or PDF file
        prompt: Extraction prompt
        mime_type: MIME type (e.g., "image/jpeg", "application/pdf"). Auto-detected if None.
        temperature: 0.0 (deterministic) for extraction. Default 0.0.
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
        RuntimeError: If API is not configured or all retries fail
        FileNotFoundError: If image file doesn't exist
        ValueError: If file format is not supported
    """
    if not configure_gemini():
        raise RuntimeError("Gemini API is not configured. Check GEMINI_API_KEY.")
    
    # Validate file exists
    file_path = Path(image_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Image file not found: {image_path}")
    
    # Auto-detect MIME type if not provided
    if mime_type is None:
        import magic
        mime = magic.Magic(mime=True)
        mime_type = mime.from_file(str(file_path))
        logger.info(f"Auto-detected MIME type: {mime_type}")
    
    # Validate supported formats
    supported_mimes = [
        "image/jpeg", "image/jpg", "image/png", "image/webp",
        "application/pdf"
    ]
    if mime_type not in supported_mimes:
        raise ValueError(f"Unsupported file type: {mime_type}. Supported: {supported_mimes}")
    
    # Configure the model
    model = genai.GenerativeModel(
        model_name="gemini-3.5-flash-lite",
    )
    
    generation_config = genai.types.GenerationConfig(
        temperature=temperature,
        response_mime_type="application/json",  # Force JSON output
    )
    
    # Load content based on type
    if mime_type.startswith("image"):
        # Load image with PIL
        if Image is None:
            raise RuntimeError("PIL (Pillow) is not installed")
        
        try:
            img = Image.open(file_path)
            content = [prompt, img]
            logger.info(f"Loaded image: {img.size}, mode: {img.mode}")
        except Exception as e:
            raise ValueError(f"Failed to open image: {e}") from e
    
    elif mime_type == "application/pdf":
        # Load PDF as bytes
        try:
            with open(file_path, "rb") as f:
                pdf_data = f.read()
            
            # For PDF, need to upload as Part
            pdf_part = genai.types.Part(
                inline_data=genai.types.Blob(
                    mime_type=mime_type,
                    data=pdf_data
                )
            )
            content = [prompt, pdf_part]
            logger.info(f"Loaded PDF: {len(pdf_data)} bytes")
        except Exception as e:
            raise ValueError(f"Failed to read PDF: {e}") from e
    
    else:
        raise ValueError(f"Unsupported MIME type: {mime_type}")
    
    # Retry loop
    attempt = 0
    backoff_seconds = 1
    
    while attempt < max_retries:
        try:
            logger.info(
                "Calling Gemini Vision (attempt %d/%d, file=%s, mime=%s)",
                attempt + 1,
                max_retries,
                file_path.name,
                mime_type,
            )
            
            response = model.generate_content(
                content,
                generation_config=generation_config,
                request_options={"timeout": timeout},
            )
            
            # Extract response text
            reply = response.text
            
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
        
        except google_exceptions.ServiceUnavailable as e:
            # 503 - retry with exponential backoff
            attempt += 1
            if attempt >= max_retries:
                logger.error("Gemini Vision API unavailable after %d attempts", max_retries)
                raise RuntimeError("AI service unavailable. Please try again later.") from e
            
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
                raise RuntimeError("AI service timeout. Please try again.") from e
            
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
            logger.error("Gemini Vision API quota exceeded: %s", str(e))
            raise RuntimeError("API quota exceeded. Please try again later.") from e
        
        except AttributeError as e:
            # Response format error
            logger.error("Gemini Vision response format error: %s", str(e))
            raise RuntimeError("AI service returned unexpected response format.") from e
        
        except Exception as e:
            # Catch-all
            logger.error("Unexpected error calling Gemini Vision: %s", type(e).__name__)
            raise RuntimeError(f"AI service error: {type(e).__name__}") from e
    
    # Should never reach here
    raise RuntimeError("Gemini Vision API call failed after maximum retries")


if __name__ == "__main__":
    # Quick test
    logging.basicConfig(level=logging.INFO)
    
    try:
        result = call_gemini(
            message="What is 2 + 2?",
            system_instruction="You are a helpful math assistant. Reply in English.",
            temperature=0.0,
        )
        print(f"Reply: {result['reply']}")
        print(f"Tokens: {result['total_tokens']}")
    except Exception as e:
        print(f"Error: {e}")
