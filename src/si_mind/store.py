"""SQLite persistence: conversations, knowledge, feedback and dataset export."""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

TOKEN_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)
QUALITY_ROLES = ("user", "assistant")


@contextmanager
def connect(path: Path | str) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(path, timeout=10)
    db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
    except BaseException:
        db.rollback()
        raise
    else:
        db.commit()
    finally:
        db.close()


def _fts_ready(db: sqlite3.Connection) -> bool:
    row = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_fts'"
    ).fetchone()
    return row is not None


def init_db(path: Path | str) -> None:
    with connect(path) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.execute(
            "CREATE TABLE IF NOT EXISTS conversations ("
            "id TEXT PRIMARY KEY, title TEXT NOT NULL, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP, "
            "updated_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS messages ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, "
            "role TEXT NOT NULL CHECK(role IN ('user','assistant')), "
            "content TEXT NOT NULL, provider TEXT, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS knowledge ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, "
            "content TEXT NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS feedback ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, "
            "message_id INTEGER, rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), "
            "note TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_conversation "
            "ON messages(conversation_id, id)"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_feedback_conversation "
            "ON feedback(conversation_id, message_id)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS audit ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, "
            "decision TEXT NOT NULL, risk TEXT, reason TEXT, "
            "created_at DATETIME DEFAULT CURRENT_TIMESTAMP)"
        )
        try:
            db.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5("
                "title, content, content='knowledge', content_rowid='id', "
                "tokenize='unicode61')"
            )
            db.execute(
                "CREATE TRIGGER IF NOT EXISTS knowledge_ai AFTER INSERT ON knowledge BEGIN "
                "INSERT INTO knowledge_fts(rowid, title, content) "
                "VALUES (new.id, new.title, new.content); END"
            )
            db.execute(
                "CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE ON knowledge BEGIN "
                "INSERT INTO knowledge_fts(knowledge_fts, rowid, title, content) "
                "VALUES ('delete', old.id, old.title, old.content); END"
            )
            db.execute("INSERT INTO knowledge_fts(knowledge_fts) VALUES ('rebuild')")
        except sqlite3.OperationalError:
            # FTS5 unavailable in this build; search falls back to LIKE scoring.
            pass


def create_conversation(path: Path | str, title: str = "محادثة جديدة") -> str:
    conversation_id = str(uuid.uuid4())
    with connect(path) as db:
        db.execute(
            "INSERT INTO conversations(id, title) VALUES (?, ?)",
            (conversation_id, title[:100]),
        )
    return conversation_id


def conversation_exists(path: Path | str, conversation_id: str) -> bool:
    with connect(path) as db:
        row = db.execute(
            "SELECT 1 FROM conversations WHERE id=?", (conversation_id,)
        ).fetchone()
    return row is not None


def list_conversations(path: Path | str) -> list[dict]:
    with connect(path) as db:
        rows = db.execute(
            "SELECT c.id, c.title, c.created_at, c.updated_at, "
            "(SELECT content FROM messages m WHERE m.conversation_id=c.id "
            "ORDER BY m.id DESC LIMIT 1) "
            "FROM conversations c ORDER BY c.updated_at DESC, c.created_at DESC"
        ).fetchall()
    return [
        {
            "id": row[0],
            "title": row[1],
            "created_at": row[2],
            "updated_at": row[3],
            "preview": row[4] or "",
        }
        for row in rows
    ]


def get_messages(path: Path | str, conversation_id: str) -> list[dict]:
    with connect(path) as db:
        rows = db.execute(
            "SELECT id, role, content, provider, created_at FROM messages "
            "WHERE conversation_id=? ORDER BY id",
            (conversation_id,),
        ).fetchall()
    return [
        {
            "id": row[0],
            "role": row[1],
            "content": row[2],
            "provider": row[3],
            "created_at": row[4],
        }
        for row in rows
    ]


def load_history(
    path: Path | str,
    conversation_id: str,
    limit: int = 20,
    char_budget: int = 12000,
) -> list[dict]:
    with connect(path) as db:
        rows = db.execute(
            "SELECT role, content FROM messages WHERE conversation_id=? "
            "ORDER BY id DESC LIMIT ?",
            (conversation_id, limit),
        ).fetchall()
    history = [{"role": role, "content": content} for role, content in reversed(rows)]
    trimmed: list[dict] = []
    remaining = max(char_budget, 0)
    for item in reversed(history):
        if remaining <= 0:
            break
        content = item["content"][-remaining:]
        if content:
            trimmed.append({"role": item["role"], "content": content})
            remaining -= len(content)
    return list(reversed(trimmed))


def save_exchange(
    path: Path | str,
    conversation_id: str,
    user_message: str,
    response: str,
    provider: str | None,
) -> int:
    with connect(path) as db:
        db.execute(
            "INSERT INTO messages(conversation_id, role, content) VALUES (?, 'user', ?)",
            (conversation_id, user_message),
        )
        cursor = db.execute(
            "INSERT INTO messages(conversation_id, role, content, provider) "
            "VALUES (?, 'assistant', ?, ?)",
            (conversation_id, response, provider),
        )
        db.execute(
            "UPDATE conversations SET updated_at=CURRENT_TIMESTAMP, "
            "title=CASE WHEN title='محادثة جديدة' THEN ? ELSE title END WHERE id=?",
            (user_message[:80], conversation_id),
        )
        return int(cursor.lastrowid)


def delete_conversation(path: Path | str, conversation_id: str) -> bool:
    with connect(path) as db:
        cursor = db.execute("DELETE FROM conversations WHERE id=?", (conversation_id,))
        return cursor.rowcount > 0


def add_knowledge(
    path: Path | str,
    title: str,
    content: str,
    max_documents: int = 200,
    max_chars: int = 40000,
) -> int | None:
    """Insert a document atomically, refusing to exceed the document limit."""
    title = title.strip()[:120]
    content = content.strip()
    if not title or not content or len(content) > max_chars:
        return None
    with connect(path) as db:
        cursor = db.execute(
            "INSERT INTO knowledge(title, content) SELECT ?, ? "
            "WHERE (SELECT COUNT(*) FROM knowledge) < ?",
            (title, content, max_documents),
        )
        if cursor.rowcount == 0:
            return None
        return int(cursor.lastrowid)


def list_knowledge(path: Path | str) -> list[dict]:
    with connect(path) as db:
        rows = db.execute(
            "SELECT id, title, substr(content, 1, 180), created_at "
            "FROM knowledge ORDER BY id DESC"
        ).fetchall()
    return [
        {"id": row[0], "title": row[1], "preview": row[2], "created_at": row[3]}
        for row in rows
    ]


def delete_knowledge(path: Path | str, document_id: int) -> bool:
    with connect(path) as db:
        cursor = db.execute("DELETE FROM knowledge WHERE id=?", (document_id,))
        return cursor.rowcount > 0


def search_knowledge(path: Path | str, query: str, limit: int = 3) -> list[dict]:
    tokens = [token for token in TOKEN_PATTERN.findall((query or "").casefold()) if len(token) >= 2]
    if not tokens:
        return []
    with connect(path) as db:
        if _fts_ready(db):
            match = " OR ".join(f'"{token}"' for token in tokens)
            try:
                rows = db.execute(
                    "SELECT k.id, k.title, k.content FROM knowledge_fts f "
                    "JOIN knowledge k ON k.id = f.rowid "
                    "WHERE knowledge_fts MATCH ? ORDER BY bm25(knowledge_fts) LIMIT ?",
                    (match, limit),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = []
            if rows:
                return [
                    {"id": row[0], "title": row[1], "content": row[2][:4000]}
                    for row in rows
                ]
        documents = db.execute("SELECT id, title, content FROM knowledge").fetchall()
    ranked = []
    for document_id, title, content in documents:
        searchable = f"{title}\n{content}".casefold()
        score = sum(searchable.count(token) for token in tokens)
        if score:
            ranked.append((score, document_id, title, content))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return [
        {"id": document_id, "title": title, "content": content[:4000]}
        for _, document_id, title, content in ranked[:limit]
    ]


def add_feedback(
    path: Path | str,
    conversation_id: str,
    rating: int,
    message_id: int | None = None,
    note: str | None = None,
) -> int | None:
    if not 1 <= int(rating) <= 5:
        return None
    with connect(path) as db:
        if not db.execute(
            "SELECT 1 FROM conversations WHERE id=?", (conversation_id,)
        ).fetchone():
            return None
        cursor = db.execute(
            "INSERT INTO feedback(conversation_id, message_id, rating, note) "
            "VALUES (?, ?, ?, ?)",
            (conversation_id, message_id, int(rating), (note or "")[:500] or None),
        )
        return int(cursor.lastrowid)


def dataset_stats(path: Path | str) -> dict:
    with connect(path) as db:
        conversations = db.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
        messages = db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        documents = db.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0]
        feedback = db.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
        rated = db.execute(
            "SELECT rating, COUNT(*) FROM feedback GROUP BY rating ORDER BY rating"
        ).fetchall()
    return {
        "conversations": conversations,
        "messages": messages,
        "knowledge_documents": documents,
        "feedback": feedback,
        "ratings": {str(rating): count for rating, count in rated},
    }


def export_training_jsonl(
    path: Path | str,
    destination: Path | str,
    min_rating: int | None = None,
    system_prompt: str | None = None,
) -> int:
    """Write user/assistant pairs as chat-format JSONL and return the line count."""
    lines: list[str] = []
    with connect(path) as db:
        conversations = db.execute("SELECT id FROM conversations").fetchall()
        for (conversation_id,) in conversations:
            rows = db.execute(
                "SELECT id, role, content FROM messages WHERE conversation_id=? ORDER BY id",
                (conversation_id,),
            ).fetchall()
            ratings = dict(
                db.execute(
                    "SELECT message_id, rating FROM feedback "
                    "WHERE conversation_id=? AND message_id IS NOT NULL",
                    (conversation_id,),
                ).fetchall()
            )
            pending_user: str | None = None
            for message_id, role, content in rows:
                if role == "user":
                    pending_user = content
                    continue
                if role != "assistant" or pending_user is None:
                    continue
                rating = ratings.get(message_id)
                if min_rating is not None and (rating is None or rating < min_rating):
                    pending_user = None
                    continue
                messages = []
                if system_prompt:
                    messages.append({"role": "system", "content": system_prompt})
                messages.append({"role": "user", "content": pending_user})
                messages.append({"role": "assistant", "content": content})
                record: dict = {"messages": messages}
                if rating is not None:
                    record["rating"] = rating
                lines.append(json.dumps(record, ensure_ascii=False))
                pending_user = None
    Path(destination).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return len(lines)


def record_audit(
    path: Path | str,
    action: str,
    decision: str,
    risk: str | None = None,
    reason: str | None = None,
) -> int:
    """Append one autonomy decision. Never raises on unknown action text."""
    with connect(path) as db:
        cursor = db.execute(
            "INSERT INTO audit(action, decision, risk, reason) VALUES (?, ?, ?, ?)",
            (str(action)[:120], str(decision)[:20], risk, (reason or None)),
        )
        return int(cursor.lastrowid)


def list_audit(path: Path | str, limit: int = 50) -> list[dict]:
    with connect(path) as db:
        rows = db.execute(
            "SELECT id, action, decision, risk, reason, created_at "
            "FROM audit ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit), 500)),),
        ).fetchall()
    return [
        {
            "id": row[0],
            "action": row[1],
            "decision": row[2],
            "risk": row[3],
            "reason": row[4],
            "created_at": row[5],
        }
        for row in rows
    ]
