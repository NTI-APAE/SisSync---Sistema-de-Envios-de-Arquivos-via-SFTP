from pathlib import Path

from app.stability_checker import StabilityChecker


def test_stability_checker_returns_true_when_file_does_not_change(tmp_path: Path) -> None:
    file_path = tmp_path / "resultado.A25"
    file_path.write_text("estavel", encoding="utf-8")

    assert StabilityChecker(stability_seconds=0).is_stable(file_path) is True


def test_stability_checker_returns_false_when_file_is_missing(tmp_path: Path) -> None:
    assert StabilityChecker(stability_seconds=0).is_stable(tmp_path / "ausente.A25") is False
