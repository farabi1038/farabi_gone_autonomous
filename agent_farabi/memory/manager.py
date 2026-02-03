"""Memory manager for intelligent memory operations."""

import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .store import MemoryStore, Memory, MemoryType

logger = logging.getLogger(__name__)


class MemoryManager:
    """High-level memory management with retrieval and consolidation."""
    
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
        self.store = MemoryStore(workspace_dir / "memory" / "memories.db")
    
    def remember(self, content: str, mem_type: MemoryType = MemoryType.FACT,
                 metadata: dict = None, importance: float = 0.5) -> Memory:
        """Store a new memory."""
        return self.store.store(mem_type, content, metadata, importance)
    
    def recall(self, query: str = None, mem_type: MemoryType = None,
               limit: int = 10, min_importance: float = 0.0) -> list[Memory]:
        """Recall memories matching criteria."""
        with sqlite3.connect(self.store.db_path) as conn:
            conn.row_factory = sqlite3.Row
            
            sql = "SELECT * FROM memories WHERE importance >= ?"
            params: list[Any] = [min_importance]
            
            if mem_type:
                sql += " AND type = ?"
                params.append(mem_type.value)
            
            if query:
                sql += " AND content LIKE ?"
                params.append(f"%{query}%")
            
            sql += " ORDER BY importance DESC, updated_at DESC LIMIT ?"
            params.append(limit)
            
            rows = conn.execute(sql, params).fetchall()
            
            memories = []
            for row in rows:
                memories.append(Memory(
                    id=row["id"],
                    type=MemoryType(row["type"]),
                    content=row["content"],
                    metadata=json.loads(row["metadata"]),
                    importance=row["importance"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    access_count=row["access_count"],
                    last_accessed=row["last_accessed"],
                    embedding=json.loads(row["embedding"]) if row["embedding"] else None,
                ))
            
            # Update access counts
            if memories:
                now = datetime.utcnow().isoformat()
                ids = [m.id for m in memories]
                conn.execute(f"""
                    UPDATE memories SET access_count = access_count + 1, last_accessed = ?
                    WHERE id IN ({','.join('?' * len(ids))})
                """, [now] + ids)
                conn.commit()
            
            return memories
    
    def forget(self, memory_id: str) -> bool:
        """Remove a specific memory."""
        with sqlite3.connect(self.store.db_path) as conn:
            cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            conn.commit()
            return cursor.rowcount > 0
    
    def get_user_facts(self) -> list[Memory]:
        """Get all stored facts about the user."""
        return self.recall(mem_type=MemoryType.FACT, limit=50)
    
    def get_preferences(self) -> list[Memory]:
        """Get user preferences."""
        return self.recall(mem_type=MemoryType.PREFERENCE, limit=50)
    
    def get_context_summary(self, max_tokens: int = 500) -> str:
        """Get a summary of relevant memories for context injection."""
        facts = self.recall(mem_type=MemoryType.FACT, limit=5, min_importance=0.6)
        prefs = self.recall(mem_type=MemoryType.PREFERENCE, limit=5, min_importance=0.6)
        recent = self.recall(limit=5, min_importance=0.7)
        
        lines = []
        if facts:
            lines.append("User facts: " + "; ".join(m.content for m in facts))
        if prefs:
            lines.append("Preferences: " + "; ".join(m.content for m in prefs))
        if recent:
            lines.append("Recent context: " + "; ".join(m.content for m in recent[:3]))
        
        return "\n".join(lines) if lines else ""
    
    def consolidate(self, older_than_days: int = 7) -> int:
        """Consolidate old, low-importance memories."""
        cutoff = (datetime.utcnow() - timedelta(days=older_than_days)).isoformat()
        
        with sqlite3.connect(self.store.db_path) as conn:
            # Delete old, low-importance, rarely accessed memories
            cursor = conn.execute("""
                DELETE FROM memories 
                WHERE updated_at < ? AND importance < 0.3 AND access_count < 2
            """, (cutoff,))
            deleted = cursor.rowcount
            conn.commit()
        
        if deleted:
            logger.info(f"Consolidated {deleted} old memories")
        return deleted
    
    def get_stats(self) -> dict:
        """Get memory statistics."""
        with sqlite3.connect(self.store.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            by_type = dict(conn.execute(
                "SELECT type, COUNT(*) FROM memories GROUP BY type"
            ).fetchall())
            avg_importance = conn.execute(
                "SELECT AVG(importance) FROM memories"
            ).fetchone()[0] or 0
        
        return {
            "total_memories": total,
            "by_type": by_type,
            "average_importance": round(avg_importance, 2),
        }
