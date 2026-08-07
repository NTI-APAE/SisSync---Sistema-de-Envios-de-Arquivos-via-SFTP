from __future__ import annotations

from pathlib import Path

from app.config import load_config
from app.database import Database
from app.models import DiscoveredFile, FileStatus
from app.transfer_service import TransferService


class FakeClient:
    def __init__(self, remote_hash: str | None = None) -> None:
        self.remote_hash = remote_hash
        self.renamed = False
        self.removed = False
        self.uploaded = False

    def ensure_directory(self, remote_dir: str) -> None:
        self.remote_dir = remote_dir

    def upload(self, local_path: Path, remote_path: str) -> None:
        self.uploaded = True
        self.remote_path = remote_path

    def sha256(self, remote_path: str) -> str:
        if self.remote_hash is None:
            from app.hash_service import sha256_file

            return sha256_file(self.local_path)
        return self.remote_hash

    def rename(self, source: str, target: str) -> None:
        self.renamed = True

    def remove(self, remote_path: str) -> None:
        self.removed = True

    def close(self) -> None:
        return None


def make_config(tmp_path: Path):
    config_file = tmp_path / "config.yaml"
    config_file.write_text(
        """
transport: local
server:
  remote_root: /APAE
local_destination_root: remote
monitor:
  scan_interval_seconds: 1
  stability_seconds: 0
retry:
  maximum_attempts: 5
  interval_seconds: 1
database:
  path: integrador.db
logging:
  file: integrador.log
exams:
  TSH:
    source: source/TSH
    destination: TSH/RETORNO
""",
        encoding="utf-8",
    )
    return load_config(config_file)


def get_latest_status(db: Database, path: Path) -> str:
    row = db.find_latest_by_path(path)
    assert row is not None
    return str(row["status"])


def test_transfer_marks_sent_when_hashes_match(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    db = Database(config.database_path)
    db.initialize()
    local_file = tmp_path / "source" / "TSH" / "resultado.A25"
    local_file.parent.mkdir(parents=True)
    local_file.write_text("ok", encoding="utf-8")
    stat = local_file.stat()
    db.register_detected(DiscoveredFile("TSH", local_file, "TSH/RETORNO", local_file.name, stat.st_size, stat.st_mtime))
    client = FakeClient()
    client.local_path = local_file

    TransferService(config, db, client).process_pending()

    assert get_latest_status(db, local_file) == FileStatus.SENT.value
    assert client.renamed is True


def test_transfer_marks_integrity_error_when_hashes_differ(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    db = Database(config.database_path)
    db.initialize()
    local_file = tmp_path / "source" / "TSH" / "resultado.A25"
    local_file.parent.mkdir(parents=True)
    local_file.write_text("ok", encoding="utf-8")
    stat = local_file.stat()
    db.register_detected(DiscoveredFile("TSH", local_file, "TSH/RETORNO", local_file.name, stat.st_size, stat.st_mtime))
    client = FakeClient(remote_hash="hash-remoto-diferente")

    TransferService(config, db, client).process_pending()

    assert get_latest_status(db, local_file) == FileStatus.INTEGRITY_ERROR.value
    assert client.removed is True
