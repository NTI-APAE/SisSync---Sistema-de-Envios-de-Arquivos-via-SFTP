from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.models import DiscoveredFile, FileStatus


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    exam TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    local_path TEXT NOT NULL,
                    remote_path TEXT,
                    file_size INTEGER NOT NULL,
                    modified_at REAL NOT NULL,
                    sha256 TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    attempts INTEGER DEFAULT 0,
                    detected_at DATETIME,
                    sent_at DATETIME,
                    last_attempt_at DATETIME,
                    error_message TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_files_sent_hash "
                "ON files(exam, file_name, sha256, status)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_files_status_attempts "
                "ON files(status, attempts, last_attempt_at)"
            )

    def register_detected(self, file: DiscoveredFile) -> int:
        existing = self.find_active_by_path(file.path)
        if existing:
            return int(existing["id"])

        already_registered = self.find_latest_by_path(file.path)
        if (
            already_registered
            and already_registered["status"] == FileStatus.SENT.value
            and int(already_registered["file_size"]) == file.file_size
            and float(already_registered["modified_at"]) == file.modified_at
        ):
            return int(already_registered["id"])

        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO files (
                    exam, file_name, local_path, file_size, modified_at,
                    status, detected_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    file.exam,
                    file.file_name,
                    str(file.path),
                    file.file_size,
                    file.modified_at,
                    FileStatus.DETECTED.value,
                    utc_now(),
                ),
            )
            return int(cursor.lastrowid)

    def find_active_by_path(self, path: Path) -> sqlite3.Row | None:
        with self.connect() as connection:
            return connection.execute(
                """
                SELECT * FROM files
                WHERE local_path = ?
                  AND status IN (?, ?, ?, ?, ?)
                ORDER BY id DESC
                LIMIT 1
                """,
                (
                    str(path),
                    FileStatus.DETECTED.value,
                    FileStatus.WAITING_STABILITY.value,
                    FileStatus.PENDING.value,
                    FileStatus.SENDING.value,
                    FileStatus.TRANSFER_ERROR.value,
                ),
            ).fetchone()

    def find_latest_by_path(self, path: Path) -> sqlite3.Row | None:
        with self.connect() as connection:
            return connection.execute(
                """
                SELECT * FROM files
                WHERE local_path = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (str(path),),
            ).fetchone()

    def already_sent(self, exam: str, file_name: str, sha256: str) -> bool:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM files
                WHERE exam = ? AND file_name = ? AND sha256 = ? AND status = ?
                LIMIT 1
                """,
                (exam, file_name, sha256, FileStatus.SENT.value),
            ).fetchone()
            return row is not None

    def list_processable(self, maximum_attempts: int) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return list(
                connection.execute(
                    """
                    SELECT * FROM files
                    WHERE status IN (?, ?, ?, ?, ?)
                      AND attempts < ?
                    ORDER BY detected_at ASC, id ASC
                    """,
                    (
                        FileStatus.DETECTED.value,
                        FileStatus.WAITING_STABILITY.value,
                        FileStatus.PENDING.value,
                        FileStatus.TRANSFER_ERROR.value,
                        FileStatus.INTEGRITY_ERROR.value,
                        maximum_attempts,
                    ),
                )
            )

    def update_status(
        self,
        file_id: int,
        status: FileStatus,
        *,
        sha256: str | None = None,
        remote_path: str | None = None,
        error_message: str | None = None,
        increment_attempts: bool = False,
        sent: bool = False,
    ) -> None:
        assignments = ["status = ?", "last_attempt_at = ?"]
        values: list[object] = [status.value, utc_now()]

        if sha256 is not None:
            assignments.append("sha256 = ?")
            values.append(sha256)
        if remote_path is not None:
            assignments.append("remote_path = ?")
            values.append(remote_path)
        if error_message is not None:
            assignments.append("error_message = ?")
            values.append(error_message[:1000])
        if increment_attempts:
            assignments.append("attempts = attempts + 1")
        if sent:
            assignments.append("sent_at = ?")
            values.append(utc_now())

        values.append(file_id)
        with self.connect() as connection:
            connection.execute(
                f"UPDATE files SET {', '.join(assignments)} WHERE id = ?",
                values,
            )
