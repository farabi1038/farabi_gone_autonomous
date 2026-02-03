"""Memory storage backend for persistent agent memory."""

import json
import logging
import sqlite3
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any
import hashlib

logger = logging.getLogger(__name__)


class MemoryType(str, Enum):
    """Types of memories the agent can store."""
    FACT = "fact"              # User facts (name, preferences, etc.)
    PREFERENCE = "preference"  # User preferences
    ROUTINE = "routine"        # Learned routines/patterns
    CONVERSATION = "conversation"  # Important conversation snippets
    TASK = "task"              # Pending/completed tasks
    CONTEXT = "context"        # Contextual information
    RELATIONSHIP = "relationship"  # Relationships between entities


@dataclass
class Memory:
    """A single memory entry."""
    id: str
    type: MemoryType
    content: str
    metadata: dict
    importance: float  # 0.0 to 1.0
    created_at: str
    updated_at: str
    access_count: int = 0
    last_accessed: str | None = None
    embedding: list[float] | None = None
    
    def to_dict(self) -> dict:
        d = asdict(self)
        d["type"] = self.type.value
        return d
    
    @classmethod
    def from_dict(cls, data: dict) -> "Memory":
        data["type"] = MemoryType(data["type"])
        return cls(**data)


class MemoryStore:
    """SQLite-based persistent memory store."""
    
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _init_db(self) -> None:
        """Initialize the database schema."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata TEXT DEFAULT '{}',
                    importance REAL DEFAULT 0.5,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    access_count INTEGER DEFAULT 0,
                    last_accessed TEXT,
                    embedding TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_type ON memories(type)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_importance ON memories(importance)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_updated ON memories(updated_at)")
            conn.commit()
    
    def _generate_id(self, content: str, mem_type: MemoryType) -> str:
        """Generate a unique ID for a memory."""
        data = f"{mem_type.value}:{content}:{datetime.utcnow().isoformat()}"
        return hashlib.sha256(data.encode()).hexdigest()[:16]
    
    def store(self, mem_type: MemoryType, content: str, metadata: dict = None,
              importance: float = 0.5, embedding: list[float] = None) -> Memory:
        """Store a new memory."""
        now = datetime.utcnow().isoformat()
        memory = Memory(
            id=self._generate_id(content, mem_type),
            type=mem_type,
            content=content,
            metadata=metadata or {},
            importance=max(0.0, min(1.0, importance)),
            created_at=now,
            updated_at=now,
            embedding=embedding,
        )
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO memories 
                (id, type, content, metadata, importance, created_at, updated_at, embedding)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                memory.id, memory.type.value, memory.content,
                json.dumps(memory.metadata), memory.importance,
                memory.created_at, memory.updated_at,
                json.dumps(memory.embedding) if memory.embedding else None,
            ))
            conn.commit()
        
        logger.debug(f"Stored memory: {memory.id} ({mem_type.value})")
        return memory
