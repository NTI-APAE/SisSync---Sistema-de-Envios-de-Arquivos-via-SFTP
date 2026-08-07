from pathlib import Path

from app.hash_service import sha256_file


def test_sha256_file(tmp_path: Path) -> None:
    file_path = tmp_path / "resultado.A25"
    file_path.write_text("abc", encoding="utf-8")

    assert sha256_file(file_path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
