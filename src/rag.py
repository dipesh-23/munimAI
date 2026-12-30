"""RAG (Retrieval-Augmented Generation) for payment policy search."""

import re
import json
import hashlib
import logging
from pathlib import Path
from typing import List, Tuple, Optional
import numpy as np
from dotenv import load_dotenv

try:
    import google.generativeai as genai
except ImportError:
    genai = None

load_dotenv()
logger = logging.getLogger(__name__)


def split_into_rules(policy_text: str) -> List[Tuple[str, str, str]]:
    """
    Split payment policy into individual rules.
    
    Args:
        policy_text: Full policy markdown text
    
    Returns:
        List of (rule_id, heading, text) tuples
        Example: [("PAY-001", "Verify Supplier", "Rule: Every invoice...")]
    """
    rules = []
    
    # Split by ## headings (rule sections)
    # Pattern: ## PAY-NNN or ## AUTO-NNN
    sections = re.split(r'\n##\s+(PAY-\d+|AUTO-\d+):', policy_text)
    
    # sections[0] is the preamble (before first rule)
    # sections[1] is "PAY-001", sections[2] is its heading+text
    # sections[3] is "PAY-002", sections[4] is its heading+text, etc.
    
    for i in range(1, len(sections), 2):
        if i + 1 >= len(sections):
            break
        
        rule_id = sections[i].strip()
        content = sections[i + 1].strip()
        
        # Extract heading (first line before **Rule:** or first paragraph)
        lines = content.split('\n', 1)
        heading = lines[0].strip()
        text = content if len(lines) == 1 else lines[1].strip()
        
        rules.append((rule_id, heading, text))
    
    return rules


def embed_text(text: str, use_fake: bool = False) -> np.ndarray:
    """
    Embed text using Gemini text-embedding-004.
    
    Args:
        text: Text to embed
        use_fake: If True, return a stand-in vector made from word counts (for tests)
    
    Returns:
        Numpy array of embedding (768 dimensions for text-embedding-004)
    """
    if use_fake:
        # Stand-in for tests: count each word in one of 768 fixed positions.
        # SHA-256 picks the position, because Python's own hash() of a text
        # changes every time Python starts.
        vector = np.zeros(768, dtype=np.float32)
        for word in re.findall(r"\w+", text.lower()):
            digest = hashlib.sha256(word.encode("utf-8")).hexdigest()
            vector[int(digest, 16) % 768] += 1
        return vector
    
    if genai is None:
        raise RuntimeError("google-generativeai not installed")
    
    # Configure API
    import os
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not found")
    
    genai.configure(api_key=api_key)
    
    # Embed
    result = genai.embed_content(
        model="models/gemini-embedding-2",
        content=text,
        task_type="retrieval_document",
    )
    
    return np.array(result['embedding'], dtype=np.float32)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """
    Compute cosine similarity between two vectors.
    
    Returns:
        Similarity score between 0 and 1 (1 = identical, 0 = orthogonal)
    """
    dot = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    
    if norm_a == 0 or norm_b == 0:
        return 0.0
    
    # Cosine similarity is in [-1, 1], but embeddings are usually positive
    # so we clamp to [0, 1]
    similarity = dot / (norm_a * norm_b)
    return float(max(0.0, min(1.0, similarity)))


def search(
    question: str,
    rules: List[Tuple[str, str, str, np.ndarray]],
    top_k: int = 3,
    use_fake: bool = False,
) -> List[Tuple[str, str, float]]:
    """
    Search for relevant rules using semantic similarity.
    
    Args:
        question: User's question
        rules: List of (rule_id, heading, text, embedding) tuples
        top_k: Number of top results to return
        use_fake: If True, use fake embeddings
    
    Returns:
        List of (rule_id, text, score) tuples, sorted by score descending
    """
    if not rules:
        return []
    
    # Embed the question
    question_embedding = embed_text(question, use_fake=use_fake)
    
    # Compute similarity with each rule
    scores = []
    for rule_id, heading, text, rule_embedding in rules:
        score = cosine_similarity(question_embedding, rule_embedding)
        scores.append((rule_id, f"**{heading}**\n\n{text}", score))
    
    # Sort by score descending
    scores.sort(key=lambda x: x[2], reverse=True)
    
    # Return top K
    return scores[:top_k]


def found_rule_ids(search_results: List[Tuple[str, str, float]]) -> List[str]:
    """
    Extract rule IDs from search results.
    
    Args:
        search_results: Output from search() - list of (rule_id, text, score)
    
    Returns:
        List of rule IDs (e.g., ["PAY-004", "PAY-003"])
    
    Important: Only returns IDs that are actually in the search results.
    Never invents or hallucinates rule IDs.
    """
    return [rule_id for rule_id, _, _ in search_results]


def load_policy() -> List[Tuple[str, str, str, np.ndarray]]:
    """
    Load payment policy from handbook and embed all rules.
    
    Returns:
        List of (rule_id, heading, text, embedding) tuples
    
    This should be called once on app startup.
    """
    policy_path = Path("handbook/payment-policy.md")
    
    if not policy_path.exists():
        raise FileNotFoundError(f"Policy file not found: {policy_path}")
    
    logger.info("Loading payment policy from %s", policy_path)
    policy_text = policy_path.read_text(encoding="utf-8")
    
    # Load current settings from database to replace placeholders
    try:
        from src.db import get_connection
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT weekly_budget, autopay_limit FROM shop LIMIT 1")
        row = cursor.fetchone()
        conn.close()
        
        if row:
            weekly_budget = row["weekly_budget"]
            autopay_limit = row["autopay_limit"]
        else:
            # Default values if no settings exist
            weekly_budget = 50000.0
            autopay_limit = 10000.0
        
        # Replace placeholders with actual values
        policy_text = policy_text.replace("{WEEKLY_BUDGET}", f"{weekly_budget:,.0f}")
        policy_text = policy_text.replace("{AUTOPAY_LIMIT}", f"{autopay_limit:,.0f}")
        
        logger.info("Using weekly budget: ₹%s, autopay limit: ₹%s", 
                   f"{weekly_budget:,.0f}", f"{autopay_limit:,.0f}")
    except Exception as e:
        logger.warning("Failed to load settings from database: %s. Using defaults.", e)
        # Use default values if database query fails
        policy_text = policy_text.replace("{WEEKLY_BUDGET}", "50,000")
        policy_text = policy_text.replace("{AUTOPAY_LIMIT}", "10,000")
    
    # Split into rules
    rules_raw = split_into_rules(policy_text)
    logger.info("Found %d rules", len(rules_raw))
    
    # Embed each rule (this is the expensive part - only done once)
    rules_with_embeddings = []
    for rule_id, heading, text in rules_raw:
        logger.info("Embedding %s: %s", rule_id, heading)
        
        # Embed the full text (heading + content)
        combined_text = f"{heading}\n\n{text}"
        embedding = embed_text(combined_text, use_fake=False)
        
        rules_with_embeddings.append((rule_id, heading, text, embedding))
    
    logger.info("Policy loaded successfully with %d rules", len(rules_with_embeddings))
    return rules_with_embeddings


# Global cache for loaded policy
_policy_cache: Optional[List[Tuple[str, str, str, np.ndarray]]] = None


def get_policy(reload: bool = False) -> List[Tuple[str, str, str, np.ndarray]]:
    """
    Get cached policy rules, loading if necessary.
    
    Args:
        reload: If True, force reload from disk
    
    Returns:
        List of (rule_id, heading, text, embedding) tuples
    """
    global _policy_cache
    
    if _policy_cache is None or reload:
        _policy_cache = load_policy()
    
    return _policy_cache


if __name__ == "__main__":
    # Quick test
    logging.basicConfig(level=logging.INFO)
    
    print("Loading policy...")
    policy = load_policy()
    
    print(f"\n✓ Loaded {len(policy)} rules:")
    for rule_id, heading, _, _ in policy:
        print(f"  - {rule_id}: {heading}")
    
    print("\nSearching: 'What is my weekly budget rule?'")
    results = search("What is my weekly budget rule?", policy, top_k=3)
    
    for rule_id, text, score in results:
        print(f"\n{rule_id} (score: {score:.3f}):")
        print(text[:100] + "...")
    
    print("\nFound rule IDs:", found_rule_ids(results))
