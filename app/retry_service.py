from __future__ import annotations

from app.transfer_service import TransferService


class RetryService:
    """Compatibilidade futura: as retentativas da V1 ficam no TransferService."""

    def __init__(self, transfer_service: TransferService) -> None:
        self.transfer_service = transfer_service

    def process(self) -> None:
        self.transfer_service.process_pending()
