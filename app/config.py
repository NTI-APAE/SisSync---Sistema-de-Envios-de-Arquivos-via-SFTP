from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml

from app.models import (
    AppConfig,
    ExamConfig,
    LoggingConfig,
    MonitorConfig,
    RetryConfig,
    ServerAuthConfig,
    ServerConfig,
)


_ENV_PATTERN = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)\}$")


def load_config(path: Path) -> AppConfig:
    if not path.exists():
        raise FileNotFoundError(
            f"Arquivo de configuracao nao encontrado: {path}. "
            "Copie config.example.yaml para config.yaml e ajuste os caminhos."
        )

    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    base_dir = path.resolve().parent
    transport = str(raw.get("transport", "local")).lower()
    if transport not in {"local", "sftp"}:
        raise ValueError("transport deve ser 'local' ou 'sftp'")

    server_raw = raw.get("server", {})
    auth_raw = server_raw.get("authentication", {})
    auth = ServerAuthConfig(
        type=str(auth_raw.get("type", "password")),
        password=_resolve_secret(auth_raw.get("password")),
        private_key_path=_optional_path(auth_raw.get("private_key_path"), base_dir),
        private_key_passphrase=_resolve_secret(auth_raw.get("private_key_passphrase")),
    )
    server = ServerConfig(
        host=str(server_raw.get("host", "")),
        port=int(server_raw.get("port", 22)),
        username=str(server_raw.get("username", "")),
        authentication=auth,
        remote_root=str(server_raw.get("remote_root", "/")),
        known_hosts=_optional_path(server_raw.get("known_hosts"), base_dir),
        missing_host_key_policy=str(server_raw.get("missing_host_key_policy", "reject")).lower(),
    )

    monitor_raw = raw.get("monitor", {})
    retry_raw = raw.get("retry", {})
    logging_raw = raw.get("logging", {})
    database_raw = raw.get("database", {})

    exams = {
        str(name): ExamConfig(
            name=str(name),
            source=_path(exam_raw["source"], base_dir),
            destination=str(exam_raw["destination"]),
        )
        for name, exam_raw in (raw.get("exams") or {}).items()
    }
    if not exams:
        raise ValueError("Configure ao menos um exame em exams")

    return AppConfig(
        transport=transport,
        server=server,
        local_destination_root=_path(raw.get("local_destination_root", "runtime/remote"), base_dir),
        monitor=MonitorConfig(
            scan_interval_seconds=int(monitor_raw.get("scan_interval_seconds", 10)),
            stability_seconds=int(monitor_raw.get("stability_seconds", 30)),
        ),
        retry=RetryConfig(
            maximum_attempts=int(retry_raw.get("maximum_attempts", 5)),
            interval_seconds=int(retry_raw.get("interval_seconds", 60)),
        ),
        exams=exams,
        database_path=_path(database_raw.get("path", "data/integrador.db"), base_dir),
        logging=LoggingConfig(
            file=_path(logging_raw.get("file", "logs/integrador.log"), base_dir),
            level=str(logging_raw.get("level", "INFO")),
        ),
    )


def _path(value: Any, base_dir: Path) -> Path:
    path = Path(str(value))
    if not path.is_absolute():
        path = base_dir / path
    return path


def _optional_path(value: Any, base_dir: Path) -> Path | None:
    if not value:
        return None
    return _path(value, base_dir)


def _resolve_secret(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    match = _ENV_PATTERN.match(text)
    if not match:
        return text
    return os.getenv(match.group(1))
