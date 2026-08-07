from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class FileStatus(StrEnum):
    DETECTED = "DETECTED"
    WAITING_STABILITY = "WAITING_STABILITY"
    PENDING = "PENDING"
    SENDING = "SENDING"
    SENT = "SENT"
    INTEGRITY_ERROR = "INTEGRITY_ERROR"
    TRANSFER_ERROR = "TRANSFER_ERROR"


@dataclass(frozen=True)
class ExamConfig:
    name: str
    source: Path
    destination: str


@dataclass(frozen=True)
class MonitorConfig:
    scan_interval_seconds: int
    stability_seconds: int


@dataclass(frozen=True)
class RetryConfig:
    maximum_attempts: int
    interval_seconds: int


@dataclass(frozen=True)
class ServerAuthConfig:
    type: str
    password: str | None = None
    private_key_path: Path | None = None
    private_key_passphrase: str | None = None


@dataclass(frozen=True)
class ServerConfig:
    host: str
    port: int
    username: str
    authentication: ServerAuthConfig
    remote_root: str
    known_hosts: Path | None
    missing_host_key_policy: str


@dataclass(frozen=True)
class LoggingConfig:
    file: Path
    level: str


@dataclass(frozen=True)
class AppConfig:
    transport: str
    server: ServerConfig
    local_destination_root: Path
    monitor: MonitorConfig
    retry: RetryConfig
    exams: dict[str, ExamConfig]
    database_path: Path
    logging: LoggingConfig


@dataclass(frozen=True)
class DiscoveredFile:
    exam: str
    path: Path
    destination: str
    file_name: str
    file_size: int
    modified_at: float
