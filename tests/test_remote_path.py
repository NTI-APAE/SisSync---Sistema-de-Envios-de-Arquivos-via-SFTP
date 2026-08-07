import pytest

from app.sftp_client import safe_remote_path


def test_safe_remote_path_builds_expected_path() -> None:
    assert safe_remote_path("/APAE", "TSH/RETORNO", "resultado.A25") == "/APAE/TSH/RETORNO/resultado.A25"


@pytest.mark.parametrize(
    ("destination", "file_name"),
    [
        ("../TSH", "resultado.A25"),
        ("/TSH/RETORNO", "resultado.A25"),
        ("TSH/RETORNO", "../resultado.A25"),
        ("TSH/RETORNO", "sub/resultado.A25"),
    ],
)
def test_safe_remote_path_rejects_traversal(destination: str, file_name: str) -> None:
    with pytest.raises(ValueError):
        safe_remote_path("/APAE", destination, file_name)
