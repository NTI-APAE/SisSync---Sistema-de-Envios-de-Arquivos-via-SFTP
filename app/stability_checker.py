from __future__ import annotations

import time
from pathlib import Path


class StabilityChecker:
    def __init__(self, stability_seconds: int) -> None:
        self.stability_seconds = stability_seconds

    def is_stable(self, path: Path) -> bool:
        try:
            first = path.stat()
            time.sleep(self.stability_seconds)
            second = path.stat()
        except FileNotFoundError:
            return False

        return first.st_size == second.st_size and first.st_mtime == second.st_mtime
