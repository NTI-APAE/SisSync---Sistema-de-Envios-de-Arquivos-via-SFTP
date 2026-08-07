from pathlib import Path

from app.database import Database
from app.models import DiscoveredFile, FileStatus


def test_already_sent_uses_exam_name_and_hash(tmp_path: Path) -> None:
    db = Database(tmp_path / "integrador.db")
    db.initialize()
    file_path = tmp_path / "resultado.A25"
    file_path.write_text("conteudo", encoding="utf-8")
    stat = file_path.stat()
    file_id = db.register_detected(
        DiscoveredFile("TSH", file_path, "TSH/RETORNO", file_path.name, stat.st_size, stat.st_mtime)
    )
    db.update_status(file_id, FileStatus.SENT, sha256="hash-a", sent=True)

    assert db.already_sent("TSH", "resultado.A25", "hash-a") is True
    assert db.already_sent("TSH", "resultado.A25", "hash-b") is False


def test_changed_file_after_sent_creates_new_record(tmp_path: Path) -> None:
    db = Database(tmp_path / "integrador.db")
    db.initialize()
    file_path = tmp_path / "resultado.A25"
    file_path.write_text("v1", encoding="utf-8")
    stat = file_path.stat()
    first_id = db.register_detected(
        DiscoveredFile("TSH", file_path, "TSH/RETORNO", file_path.name, stat.st_size, stat.st_mtime)
    )
    db.update_status(first_id, FileStatus.SENT, sha256="hash-v1", sent=True)

    file_path.write_text("versao 2", encoding="utf-8")
    stat = file_path.stat()
    second_id = db.register_detected(
        DiscoveredFile("TSH", file_path, "TSH/RETORNO", file_path.name, stat.st_size, stat.st_mtime)
    )

    assert second_id != first_id
