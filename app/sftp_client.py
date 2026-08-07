from __future__ import annotations

import hashlib
import posixpath
from pathlib import Path, PurePosixPath
from typing import Protocol

import paramiko

from app.models import ServerConfig


class TransferClient(Protocol):
    def ensure_directory(self, remote_dir: str) -> None:
        ...

    def upload(self, local_path: Path, remote_path: str) -> None:
        ...

    def sha256(self, remote_path: str) -> str:
        ...

    def rename(self, source: str, target: str) -> None:
        ...

    def remove(self, remote_path: str) -> None:
        ...

    def close(self) -> None:
        ...


def safe_remote_path(remote_root: str, destination: str, file_name: str) -> str:
    if "/" in file_name or "\\" in file_name or file_name in {"", ".", ".."}:
        raise ValueError("Nome de arquivo remoto invalido")

    root = PurePosixPath(remote_root)
    destination_path = PurePosixPath(destination)
    if destination_path.is_absolute() or any(part in {"", ".", ".."} for part in destination_path.parts):
        raise ValueError("Destino remoto invalido")

    return str(root.joinpath(destination_path, file_name))


def remote_dirname(remote_path: str) -> str:
    return posixpath.dirname(remote_path)


class LocalTransferClient:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _resolve(self, remote_path: str) -> Path:
        relative = PurePosixPath(remote_path.lstrip("/"))
        if any(part in {"", ".", ".."} for part in relative.parts):
            raise ValueError("Caminho remoto local invalido")
        path = self.root.joinpath(*relative.parts)
        resolved_root = self.root.resolve()
        resolved_path = path.resolve()
        if resolved_root != resolved_path and resolved_root not in resolved_path.parents:
            raise ValueError("Caminho remoto local fora da raiz configurada")
        return resolved_path

    def ensure_directory(self, remote_dir: str) -> None:
        self._resolve(remote_dir).mkdir(parents=True, exist_ok=True)

    def upload(self, local_path: Path, remote_path: str) -> None:
        destination = self._resolve(remote_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with local_path.open("rb") as source, destination.open("wb") as target:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                target.write(chunk)

    def sha256(self, remote_path: str) -> str:
        digest = hashlib.sha256()
        with self._resolve(remote_path).open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def rename(self, source: str, target: str) -> None:
        source_path = self._resolve(source)
        target_path = self._resolve(target)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.replace(target_path)

    def remove(self, remote_path: str) -> None:
        path = self._resolve(remote_path)
        if path.exists():
            path.unlink()

    def close(self) -> None:
        return None


class SftpTransferClient:
    def __init__(self, config: ServerConfig) -> None:
        self.config = config
        self._ssh: paramiko.SSHClient | None = None
        self._sftp: paramiko.SFTPClient | None = None

    def _connect(self) -> None:
        if self._ssh and self._sftp:
            return

        ssh = paramiko.SSHClient()
        if self.config.known_hosts:
            ssh.load_host_keys(str(self.config.known_hosts))
        else:
            ssh.load_system_host_keys()

        if self.config.missing_host_key_policy == "warning":
            ssh.set_missing_host_key_policy(paramiko.WarningPolicy())
        else:
            ssh.set_missing_host_key_policy(paramiko.RejectPolicy())

        auth = self.config.authentication
        connect_kwargs: dict[str, object] = {
            "hostname": self.config.host,
            "port": self.config.port,
            "username": self.config.username,
            "timeout": 30,
        }
        if auth.type == "password":
            connect_kwargs["password"] = auth.password
        elif auth.type == "private_key" and auth.private_key_path:
            connect_kwargs["key_filename"] = str(auth.private_key_path)
            if auth.private_key_passphrase:
                connect_kwargs["passphrase"] = auth.private_key_passphrase
        else:
            raise ValueError("Configuracao de autenticacao SFTP invalida")

        ssh.connect(**connect_kwargs)
        self._ssh = ssh
        self._sftp = ssh.open_sftp()

    @property
    def sftp(self) -> paramiko.SFTPClient:
        self._connect()
        if self._sftp is None:
            raise RuntimeError("Cliente SFTP nao inicializado")
        return self._sftp

    @property
    def ssh(self) -> paramiko.SSHClient:
        self._connect()
        if self._ssh is None:
            raise RuntimeError("Cliente SSH nao inicializado")
        return self._ssh

    def ensure_directory(self, remote_dir: str) -> None:
        current = ""
        for part in PurePosixPath(remote_dir).parts:
            if part == "/":
                current = "/"
                continue
            current = posixpath.join(current, part)
            try:
                self.sftp.stat(current)
            except OSError:
                self.sftp.mkdir(current)

    def upload(self, local_path: Path, remote_path: str) -> None:
        self.sftp.put(str(local_path), remote_path)

    def sha256(self, remote_path: str) -> str:
        command = f"sha256sum {self._quote(remote_path)}"
        stdin, stdout, stderr = self.ssh.exec_command(command, timeout=30)
        _ = stdin
        exit_status = stdout.channel.recv_exit_status()
        if exit_status != 0:
            error = stderr.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"Falha ao calcular SHA-256 remoto: {error}")
        output = stdout.read().decode("utf-8", errors="replace").strip()
        return output.split()[0]

    def rename(self, source: str, target: str) -> None:
        self.sftp.rename(source, target)

    def remove(self, remote_path: str) -> None:
        try:
            self.sftp.remove(remote_path)
        except FileNotFoundError:
            return

    def close(self) -> None:
        if self._sftp:
            self._sftp.close()
            self._sftp = None
        if self._ssh:
            self._ssh.close()
            self._ssh = None

    @staticmethod
    def _quote(value: str) -> str:
        return "'" + value.replace("'", "'\"'\"'") + "'"
