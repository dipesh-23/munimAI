"""
Supplier matching helper for invoice confirmation.
Helps find matching suppliers from database based on invoice supplier name.
"""

import logging
from typing import List, Dict
from difflib import SequenceMatcher
from src.db import get_connection

logger = logging.getLogger(__name__)


def calculate_similarity(str1: str, str2: str) -> float:
    """
    Calculate similarity score between two strings (0.0 to 1.0).
    Uses SequenceMatcher for fuzzy matching.
    
    Args:
        str1: First string
        str2: Second string
    
    Returns:
        Similarity score (0.0 = no match, 1.0 = exact match)
    """
    if not str1 or not str2:
        return 0.0
    
    # Normalize: lowercase and strip whitespace
    s1 = str1.lower().strip()
    s2 = str2.lower().strip()
    
    # Exact match
    if s1 == s2:
        return 1.0
    
    # Fuzzy match using SequenceMatcher
    return SequenceMatcher(None, s1, s2).ratio()


def find_matching_suppliers(name: str, threshold: float = 1.0) -> List[Dict]:
    """
    Find suppliers matching the given name.
    Uses EXACT matching only - no fuzzy matching to prevent false matches.
    
    Suspended suppliers are found too, so that the engine can say "suspended"
    instead of "unknown". If two suppliers share a name, the active one is used.
    
    Args:
        name: Supplier name from invoice
        threshold: Minimum similarity score (default 1.0 = exact match only)
    
    Returns:
        List of matching suppliers (usually 0 or 1 result):
        [
            {
                "supplier_id": str,
                "name": str,
                "similarity": float (1.0 for exact match),
                "account_no": str,
                "ifsc": str,
                "upi_id": str,
                "status": str
            }
        ]
    """
    if not name:
        return []
    
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        # Normalize the input name for comparison
        name_normalized = name.lower().strip()
        
        # Get all suppliers, active ones first
        cursor.execute("""
            SELECT supplier_id, name, account_no, ifsc, upi_id, status
            FROM suppliers
            ORDER BY (LOWER(TRIM(status)) = 'active') DESC, name
        """)
        
        suppliers = cursor.fetchall()
        
        # Only exact matches allowed
        matches = []
        for row in suppliers:
            supplier = dict(row)
            supplier_name_normalized = supplier["name"].lower().strip()
            
            # Exact match only (case-insensitive)
            if name_normalized == supplier_name_normalized:
                supplier["similarity"] = 1.0
                matches.append(supplier)
                logger.info(f"✅ EXACT match found: '{name}' = '{supplier['name']}' (ID: {supplier['supplier_id']})")
                break  # The active supplier comes first
        
        if not matches:
            logger.info(f"❌ No exact match found for supplier: '{name}'")
        
        return matches
    
    finally:
        conn.close()


def get_supplier_by_id(supplier_id: str) -> Dict:
    """
    Get supplier details by ID.
    
    Args:
        supplier_id: Supplier ID
    
    Returns:
        Supplier dict or None if not found
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT supplier_id, name, account_no, ifsc, upi_id, status
            FROM suppliers
            WHERE supplier_id = ?
        """, (supplier_id,))
        
        row = cursor.fetchone()
        return dict(row) if row else None
    
    finally:
        conn.close()


def get_all_active_suppliers() -> List[Dict]:
    """
    Get all active suppliers for dropdown.
    
    Returns:
        List of active suppliers sorted by name
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT supplier_id, name, account_no, ifsc, upi_id, status
            FROM suppliers
            WHERE status = 'active'
            ORDER BY name
        """)
        
        return [dict(row) for row in cursor.fetchall()]
    
    finally:
        conn.close()
