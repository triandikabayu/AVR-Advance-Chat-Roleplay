import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

RELATIONSHIP_DETECTION_PROMPT = """
Based on this interaction between a user and a character, determine the relationship type.
Choose ONE from: stranger, acquaintance, friend, best_friend, rival, enemy.

Respond with ONLY the relationship type (lowercase), nothing else.
""".strip()


class RelationshipType:
    STRANGER = "stranger"
    ACQUAINTANCE = "acquaintance"
    FRIEND = "friend"
    BEST_FRIEND = "best_friend"
    RIVAL = "rival"
    ENEMY = "enemy"

    VALID_TYPES = {STRANGER, ACQUAINTANCE, FRIEND, BEST_FRIEND, RIVAL, ENEMY}

    @classmethod
    def from_string(cls, value: str) -> Optional[str]:
        return value.lower() if value.lower() in cls.VALID_TYPES else None

    @classmethod
    def prompt_descriptor(cls, rel_type: str, username: str) -> str:
        descriptors = {
            cls.STRANGER: f"{username} is a stranger to you. You don't know them yet.",
            cls.ACQUAINTANCE: f"{username} is an acquaintance. You've met a few times.",
            cls.FRIEND: f"{username} is your friend. Speak warmly and casually.",
            cls.BEST_FRIEND: f"{username} is your best friend. Be very open and familiar.",
            cls.RIVAL: f"{username} is your rival. Be competitive and slightly confrontational.",
            cls.ENEMY: f"{username} is your enemy. Be cold and hostile.",
        }
        return descriptors.get(rel_type, f"{username} is someone you know.")


@dataclass
class Relationship:
    user_id: str
    username: str
    relationship_type: str = "stranger"
    interaction_count: int = 0
    last_interaction: str = ""
    notes: str = ""


class RelationshipManager:
    """Manage user relationships menggunakan SQLite."""

    def __init__(self, db_path: str = "./data/relationships.db"):
        import os
        os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_db()
        logger.info(f"RelationshipManager initialized at {db_path}")

    def _init_db(self) -> None:
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS relationships (
                user_id TEXT PRIMARY KEY,
                username TEXT,
                relationship_type TEXT DEFAULT 'stranger',
                interaction_count INTEGER DEFAULT 0,
                last_interaction TEXT,
                notes TEXT DEFAULT ''
            )
        """)
        self._conn.commit()

    def get(self, user_id: str) -> Optional[Relationship]:
        row = self._conn.execute(
            "SELECT * FROM relationships WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row:
            return Relationship(**dict(row))
        return None

    def get_or_create(self, user_id: str, username: str = "") -> Relationship:
        rel = self.get(user_id)
        if rel:
            return rel
        now = datetime.now().isoformat()
        self._conn.execute(
            "INSERT INTO relationships (user_id, username, last_interaction) VALUES (?, ?, ?)",
            (user_id, username, now),
        )
        self._conn.commit()
        return Relationship(user_id=user_id, username=username)

    def increment_interaction(self, user_id: str) -> None:
        now = datetime.now().isoformat()
        self._conn.execute(
            "UPDATE relationships SET interaction_count = interaction_count + 1, last_interaction = ? WHERE user_id = ?",
            (now, user_id),
        )
        self._conn.commit()

    def update_relationship(self, user_id: str, rel_type: str, notes: str = "") -> bool:
        if rel_type not in RelationshipType.VALID_TYPES:
            return False
        self._conn.execute(
            "UPDATE relationships SET relationship_type = ?, notes = ? WHERE user_id = ?",
            (rel_type, notes, user_id),
        )
        self._conn.commit()
        return True

    def set_relationship(self, user_id: str, rel_type: str) -> bool:
        """Set relationship type manually."""
        normalized = RelationshipType.from_string(rel_type)
        if not normalized:
            return False
        self._conn.execute(
            "UPDATE relationships SET relationship_type = ? WHERE user_id = ?",
            (normalized, user_id),
        )
        self._conn.commit()
        return True

    def list_all(self) -> list[Relationship]:
        rows = self._conn.execute("SELECT * FROM relationships").fetchall()
        return [Relationship(**dict(r)) for r in rows]

    def close(self) -> None:
        self._conn.close()
