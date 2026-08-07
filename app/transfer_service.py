from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from app.database import Database
from app.hash_service import sha256_file
from app.models import AppConfig, DiscoveredFile, FileStatus
from app.sftp_client import TransferClient, remote_dirname, safe_remote_path
from app.stability_checker import StabilityChecker


class TransferService:
    def __init__(
        self,
        config: AppConfig,
        database: Database,
        transfer_client: TransferClient,
    ) -> None:
        self.config = config
        self.database = database
        self.transfer_client = transfer_client
        self.stability_checker = StabilityChecker(config.monitor.stability_seconds)
        self.logger = logging.getLogger(__name__)

    def register_detected_files(self, files: list[DiscoveredFile]) -> None:
        for file in files:
            file_id = self.database.register_detected(file)
            self.logger.info("Arquivo detectado: %s/%s (id=%s)", file.exam, file.file_name, file_id)

    def process_pending(self) -> None:
        rows = self.database.list_processable(self.config.retry.maximum_attempts)
        for row in rows:
            try:
                self._process_row(row)
            except Exception as exc:
                self.logger.exception("Falha inesperada ao processar id=%s", row["id"])
                self.database.update_status(
                    int(row["id"]),
                    FileStatus.TRANSFER_ERROR,
                    error_message=str(exc),
                    increment_attempts=True,
                )

    def _process_row(self, row: sqlite3.Row) -> None:
        file_id = int(row["id"])
        local_path = Path(str(row["local_path"]))
        if not local_path.exists():
            raise FileNotFoundError(f"Arquivo local removido: {local_path}")

        self.database.update_status(file_id, FileStatus.WAITING_STABILITY)
        if not self.stability_checker.is_stable(local_path):
            self.logger.info("Arquivo ainda em gravacao: %s", local_path.name)
            return

        self.logger.info("Arquivo estavel: %s", local_path.name)
        local_hash = sha256_file(local_path)
        self.logger.info("SHA256 local: %s", local_hash)

        exam = str(row["exam"])
        file_name = str(row["file_name"])
        if self.database.already_sent(exam, file_name, local_hash):
            self.logger.info("Arquivo ja enviado, ignorando: %s/%s", exam, file_name)
            self.database.update_status(file_id, FileStatus.SENT, sha256=local_hash, sent=True)
            return

        destination = self.config.exams[exam].destination
        remote_path = safe_remote_path(self.config.server.remote_root, destination, file_name)
        part_path = f"{remote_path}.part"

        self.database.update_status(file_id, FileStatus.SENDING, sha256=local_hash, remote_path=remote_path)
        try:
            self._upload_and_validate(local_path, remote_path, part_path, local_hash)
        except IntegrityError as exc:
            self.database.update_status(
                file_id,
                FileStatus.INTEGRITY_ERROR,
                error_message=str(exc),
                increment_attempts=True,
            )
            self.logger.error("Falha de integridade ao enviar %s: %s", file_name, exc)
            return
        except Exception as exc:
            self.database.update_status(
                file_id,
                FileStatus.TRANSFER_ERROR,
                error_message=str(exc),
                increment_attempts=True,
            )
            self.logger.error("Falha ao enviar %s: %s", file_name, exc)
            return

        self.database.update_status(
            file_id,
            FileStatus.SENT,
            sha256=local_hash,
            remote_path=remote_path,
            sent=True,
        )
        self.logger.info("Arquivo enviado com sucesso: %s", file_name)

    def _upload_and_validate(
        self,
        local_path: Path,
        remote_path: str,
        part_path: str,
        local_hash: str,
    ) -> None:
        self.logger.info("Iniciando envio: %s", local_path.name)
        self.transfer_client.ensure_directory(remote_dirname(remote_path))
        self.transfer_client.upload(local_path, part_path)
        self.logger.info("Upload concluido: %s", local_path.name)

        remote_hash = self.transfer_client.sha256(part_path)
        self.logger.info("SHA256 remoto: %s", remote_hash)
        if local_hash != remote_hash:
            self.transfer_client.remove(part_path)
            self.logger.error("Integridade divergente para %s", local_path.name)
            raise IntegrityError("SHA-256 remoto diferente do SHA-256 local")

        self.logger.info("Integridade confirmada: %s", local_path.name)
        self.transfer_client.rename(part_path, remote_path)


class IntegrityError(RuntimeError):
    pass
