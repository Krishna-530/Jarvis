"""
sqlite_memory.py — Robust SQLite-based persistent memory store for Jarvis.

Stores permanent user facts safely, avoiding JSON corruption issues.
"""

import sqlite3
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

DB_PATH = Path("memory.db")

def _get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    try:
        with _get_connection() as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_memory (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    fact TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, fact)
                )
            ''')
            conn.commit()
    except Exception as e:
        logger.error("Failed to initialize SQLite memory DB: %s", e)

# Initialize on module load
init_db()

def save_fact(user_id: str, fact: str) -> bool:
    """Save a verified fact for the user. Returns True if saved, False if duplicate."""
    try:
        with _get_connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO user_memory (user_id, fact) VALUES (?, ?)", 
                (user_id, fact.strip())
            )
            return conn.total_changes > 0
    except Exception as e:
        logger.error("Error saving fact: %s", e)
        return False

def get_all_facts(user_id: str) -> list[str]:
    """Retrieve all facts for a user."""
    try:
        with _get_connection() as conn:
            cursor = conn.execute(
                "SELECT fact FROM user_memory WHERE user_id = ? ORDER BY created_at DESC", 
                (user_id,)
            )
            return [row["fact"] for row in cursor.fetchall()]
    except Exception as e:
        logger.error("Error retrieving facts: %s", e)
        return []

def delete_fact(user_id: str, fact: str) -> bool:
    """Delete a specific fact."""
    try:
        with _get_connection() as conn:
            conn.execute(
                "DELETE FROM user_memory WHERE user_id = ? AND fact = ?", 
                (user_id, fact)
            )
            return conn.total_changes > 0
    except Exception as e:
        logger.error("Error deleting fact: %s", e)
        return False
