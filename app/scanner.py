from __future__ import annotations

import logging
from pathlib import Path

from app.models import DiscoveredFile, ExamConfig


class Scanner:
    def __init__(self, exams: dict[str, ExamConfig]) -> None:
        self.exams = exams
        self.logger = logging.getLogger(__name__)

    def scan(self) -> list[DiscoveredFile]:
        files: list[DiscoveredFile] = []
        for exam, exam_config in self.exams.items():
            source = exam_config.source
            if not source.exists():
                self.logger.warning("Pasta de origem nao encontrada: %s", source)
                continue
            for path in source.iterdir():
                if not path.is_file() or path.name.endswith(".part"):
                    continue
                stat = path.stat()
                files.append(
                    DiscoveredFile(
                        exam=exam,
                        path=path,
                        destination=exam_config.destination,
                        file_name=path.name,
                        file_size=stat.st_size,
                        modified_at=stat.st_mtime,
                    )
                )
        return files
