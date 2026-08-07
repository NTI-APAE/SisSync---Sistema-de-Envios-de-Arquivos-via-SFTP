from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

from app.config import load_config
from app.database import Database
from app.logger import configure_logging
from app.scanner import Scanner
from app.sftp_client import LocalTransferClient, SftpTransferClient
from app.transfer_service import TransferService


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Integrador de exames SISNEO")
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Caminho do arquivo YAML de configuracao.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Executa uma varredura/processamento e encerra.",
    )
    return parser


def main() -> int:
    args = build_arg_parser().parse_args()
    config = load_config(Path(args.config))
    configure_logging(config.logging)
    logger = logging.getLogger(__name__)

    database = Database(config.database_path)
    database.initialize()

    scanner = Scanner(config.exams)
    if config.transport == "local":
        client = LocalTransferClient(config.local_destination_root)
    else:
        client = SftpTransferClient(config.server)

    service = TransferService(
        config=config,
        database=database,
        transfer_client=client,
    )

    logger.info("Integrador iniciado em modo %s", config.transport)
    try:
        while True:
            discovered = scanner.scan()
            service.register_detected_files(discovered)
            service.process_pending()

            if args.once:
                return 0

            time.sleep(config.monitor.scan_interval_seconds)
    except KeyboardInterrupt:
        logger.info("Encerramento solicitado pelo usuario")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
