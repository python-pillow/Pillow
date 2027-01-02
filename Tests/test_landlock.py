from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading

import pytest

from PIL import _landlock

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

pytestmark = pytest.mark.skipif(
    not _landlock.abi_version(), reason="Landlock not available"
)

# What is needed to start a program
SYSTEM = ["/bin", "/etc/ld.so.cache", "/lib", "/lib64", "/nix/store", "/usr"]


def test_read(tmp_path: Path) -> None:
    path = str(tmp_path / "file")
    with open(path, "w") as f:
        f.write("data")

    _landlock.check_call(["cat", path], [*SYSTEM, path], [])
    _landlock.check_call(["cat", path], [*SYSTEM, str(tmp_path)], [])
    with pytest.raises(subprocess.CalledProcessError):
        _landlock.check_call(["cat", path], SYSTEM, [])

    # Only the program was restricted
    with open(path) as f:
        assert f.read() == "data"


def test_write(tmp_path: Path) -> None:
    for name in ("allowed", "denied"):
        (tmp_path / name).mkdir()
    allowed = str(tmp_path / "allowed")
    command = ["sh", "-c", 'echo > "$1/file" && echo > "$1/file" && rm "$1/file"', "sh"]

    _landlock.check_call([*command, allowed], SYSTEM, [allowed])
    for read in ([], [str(tmp_path)]):
        with pytest.raises(subprocess.CalledProcessError):
            _landlock.check_call(
                [*command, str(tmp_path / "denied")], [*SYSTEM, *read], [allowed]
            )
    assert not os.listdir(tmp_path / "denied")


@pytest.mark.skipif(_landlock.abi_version() < 4, reason="Requires Linux 6.7")
def test_tcp() -> None:
    script = "import socket, sys; socket.create_connection(('127.0.0.1', sys.argv[1]))"
    read = [*SYSTEM, sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix]
    with socket.create_server(("127.0.0.1", 0)) as server:
        command = [sys.executable, "-c", script, str(server.getsockname()[1])]
        subprocess.check_call(command)
        _landlock.check_call([sys.executable, "-c", "import socket"], read, [])
        with pytest.raises(subprocess.CalledProcessError):
            _landlock.check_call(command, read, [])


def test_env() -> None:
    command = ["sh", "-c", 'test "$VARIABLE" = value']
    _landlock.check_call(command, SYSTEM, [], {"VARIABLE": "value"})
    with pytest.raises(subprocess.CalledProcessError):
        _landlock.check_call(command, SYSTEM, [], {})


def test_missing_program() -> None:
    with pytest.raises(FileNotFoundError):
        _landlock.check_call(["/missing/program"], [*SYSTEM, "/missing"], [])


def test_not_available(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "file"
    path.touch()
    monkeypatch.setattr(_landlock, "abi_version", lambda: 0)

    _landlock.check_call(["cat", str(path)], SYSTEM, [])


def test_same_thread(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # gevent and eventlet replace threads, so that this process would be restricted
    path = tmp_path / "file"
    path.touch()

    class Thread:
        def __init__(self, target: Callable[[], None]) -> None:
            self.start = target

        def join(self) -> None:
            pass

    monkeypatch.setattr(threading, "Thread", Thread)
    _landlock.check_call(["cat", str(path)], SYSTEM, [])
    assert path.read_bytes() == b""
