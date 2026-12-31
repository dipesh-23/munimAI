"""RAG (Retrieval-Augmented Generation) for payment policy search."""

import re
import hashlib
import logging
import os
from pathlib import Path
from typing import List, Sequence, Tuple
import numpy as np
from dotenv import load_dotenv

try:
    import google.generativeai as genai
except ImportError:
    genai = None

load_dotenv()
logger = logging.getLogger(__name__)

HANDBOOK = Path(__file__).resolve().parent.parent / "handbook" / "payment-policy.md"
EMBEDDING_MODEL = "models/gemini-embedding-2"

# A rule that is less similar to the question than this is ignored
MIN_SCORE = 0.65

# Words that show that a question is about the rules
_ABOUT_RULES = re.compile(
    r"rule|polic|\bwhy\b|limit|allow|tolerance|duplicate|happens|automatic|auto-?pay|trust|safe|check|"
    r"नियम|नीति|धोरण|क्यों|क्यूं|कशाला|\bका\b|सीमा|मर्यादा|डुप्लिकेट|जांच|जाँच|तपास", re.IGNORECASE)
_RULE_ID = re.compile(r"\b(?:PAY|AUTO)-\d+\b|\bFAIL_SAFE\b", re.IGNORECASE)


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
    
    # A rule starts at "## PAY-001: Heading" and ends at the next heading or line
    sections = re.split(r'\n##\s+(PAY-\d+|AUTO-\d+|FAIL_SAFE):', policy_text)
    
    # sections[0] is the text before the first rule. Then a number and its text take turns.
    for rule_id, content in zip(sections[1::2], sections[2::2]):
        heading, _, text = re.split(r'\n##\s|\n---', content)[0].strip().partition('\n')
        rules.append((rule_id, heading.strip(), text.strip()))
    
    return rules


def embed_text(text: str, use_fake: bool = False) -> np.ndarray:
    """
    Turn a text into a vector with Gemini: a list of numbers that is similar for similar texts.
    
    Args:
        text: Text to embed
        use_fake: If True, return a stand-in vector made from word counts (for tests)
    
    Returns:
        The vector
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
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not found")
    
    genai.configure(api_key=api_key)
    
    # Embed
    result = genai.embed_content(
        model=EMBEDDING_MODEL,
        content=text,
        task_type="retrieval_query",
        request_options={"timeout": 15, "retry": None},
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


def handbook_rules() -> List[Tuple[str, str, str]]:
    """The rules of the handbook as (rule_id, heading, text). The limits are still placeholders."""
    return split_into_rules(HANDBOOK.read_text(encoding="utf-8"))


def with_limits(text: str) -> str:
    """The text of a rule with the limits that the shop uses now."""
    from src.db import get_connection
    conn = get_connection()
    try:
        shop = conn.execute("SELECT * FROM shop LIMIT 1").fetchone()
    finally:
        conn.close()
    for name, column, factor in [("WEEKLY_BUDGET", "weekly_budget", 1), ("AUTOPAY_LIMIT", "autopay_limit", 1),
                                 ("TOLERANCE_PCT", "tolerance_pct", 100), ("TOLERANCE_ABS", "tolerance_abs", 1),
                                 ("CONFIDENCE", "confidence_threshold", 100)]:
        value = f"{shop[column] * factor:,.0f}" if shop else "(not set)"
        text = text.replace("{" + name + "}", value)
    return text


def stored_policy() -> List[Tuple[str, str, str, np.ndarray]]:
    """
    The rules with their vectors, as (rule_id, heading, text, vector).

    The vectors are kept in the policy_rules table. Gemini is asked only for a rule whose
    text is new or changed, and for all of those in one request. A new limit changes no text,
    because the handbook has a placeholder there. The app never calls this when it starts.
    """
    from src.db import get_connection
    rules = handbook_rules()
    conn = get_connection()
    try:
        saved = {row["rule_id"]: row for row in conn.execute("SELECT * FROM policy_rules")}
        changed = [(rule_id, heading, text) for rule_id, heading, text in rules
                   if rule_id not in saved or (saved[rule_id]["heading"], saved[rule_id]["text"]) != (heading, text)]
        if changed:
            logger.info("Making vectors for %d policy rules", len(changed))
            vectors = embed_texts([f"{heading}\n\n{text}" for _, heading, text in changed])
            conn.executemany("INSERT OR REPLACE INTO policy_rules (rule_id, heading, text, embedding) VALUES (?, ?, ?, ?)",
                             [(*rule, vector.tobytes()) for rule, vector in zip(changed, vectors, strict=True)])
            conn.commit()
            saved = {row["rule_id"]: row for row in conn.execute("SELECT * FROM policy_rules")}
    finally:
        conn.close()
    return [(rule_id, heading, text, np.frombuffer(saved[rule_id]["embedding"], dtype=np.float32)) for rule_id, heading, text in rules]


def embed_texts(texts: List[str]) -> List[np.ndarray]:
    """The vectors of several texts, with one request."""
    api_key = os.getenv("GEMINI_API_KEY")
    if genai is None or not api_key:
        raise RuntimeError("GEMINI_API_KEY not found")
    genai.configure(api_key=api_key)
    result = genai.embed_content(model=EMBEDDING_MODEL, content=texts, task_type="retrieval_document",
                                 request_options={"timeout": 15, "retry": None})
    return [np.array(vector, dtype=np.float32) for vector in result["embedding"]]


def find_rules(question: str, decided_by: Sequence[str] = ()) -> List[Tuple[str, str]]:
    """
    The rules that belong to a question, as (rule_id, text). At most three.

    A rule that decided a bill in the question, or that the question names, is looked up by its
    number. Otherwise the most similar rules are searched with vectors, and poor matches are
    ignored. A number that is not in the handbook, such as PAY-099, finds nothing.
    """
    named = [rule_id.upper() for rule_id in _RULE_ID.findall(question)]
    wanted = [*decided_by, *named]
    rules = {rule_id: f"{heading}\n{text}" for rule_id, heading, text in handbook_rules()}
    found = [rule_id for rule_id in dict.fromkeys(wanted) if rule_id in rules]
    if not wanted and _ABOUT_RULES.search(question):
        try:
            found = [rule_id for rule_id, _, score in search(question, stored_policy(), top_k=3) if score >= MIN_SCORE]
        except Exception as error:
            logger.warning("The policy search is not available: %s", type(error).__name__)
    return [(rule_id, with_limits(rules[rule_id])) for rule_id in found[:3]]
