from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from backend.app.config import Settings


class LocalRepository:
    def __init__(self, settings: Settings):
        self.settings = settings
        db_path = settings.storage_path / "insuracast.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self.json_dir = settings.storage_path / "assessment_metadata"
        self.json_dir.mkdir(parents=True, exist_ok=True)
        self.sqlite_available = True
        try:
            self._init()
        except sqlite3.Error:
            self.sqlite_available = False

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS assessments (
                    assessment_id TEXT PRIMARY KEY,
                    company_id TEXT NOT NULL,
                    company_name TEXT,
                    payload TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def save_assessment(self, assessment_id: str, company_id: str, company_name: str, payload: dict[str, Any]) -> None:
        if not self.sqlite_available:
            self.save_json(self.json_dir / f"{assessment_id}.json", payload)
            return
        with self._connect() as conn:
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO assessments (assessment_id, company_id, company_name, payload) VALUES (?, ?, ?, ?)",
                    (assessment_id, company_id, company_name, json.dumps(payload)),
                )
            except sqlite3.Error:
                self.sqlite_available = False
                self.save_json(self.json_dir / f"{assessment_id}.json", payload)

    def get_assessment(self, assessment_id: str) -> dict[str, Any] | None:
        if not self.sqlite_available:
            path = self.json_dir / f"{assessment_id}.json"
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        with self._connect() as conn:
            try:
                row = conn.execute("SELECT payload FROM assessments WHERE assessment_id = ?", (assessment_id,)).fetchone()
            except sqlite3.Error:
                path = self.json_dir / f"{assessment_id}.json"
                return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        return json.loads(row[0]) if row else None

    def save_json(self, path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
