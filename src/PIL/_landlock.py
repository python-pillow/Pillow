"""
Start a program that can only access the files it needs.

This uses Landlock, which has been part of Linux since version 5.13:
https://docs.kernel.org/userspace-api/landlock.html
"""

from __future__ import annotations

import ctypes
import os
import stat
import struct
import subprocess
import sys
import threading

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

# System calls, the same numbers on all architectures except for Alpha and MIPS.
# On MIPS, they are not valid.
_CREATE_RULESET = 444
_ADD_RULE = 445
_RESTRICT_SELF = 446

_PR_SET_NO_NEW_PRIVS = 38

_CREATE_RULESET_VERSION = 1
_RULE_PATH_BENEATH = 1

_EXECUTE = 1 << 0
_WRITE_FILE = 1 << 1
_READ_FILE = 1 << 2
_READ_DIR = 1 << 3
_REMOVE_FILE = 1 << 5
_MAKE_REG = 1 << 8
_TRUNCATE = 1 << 14
_IOCTL_DEV = 1 << 15

# The rights that a rule for a file, rather than a directory, may contain
_FILE_RIGHTS = _EXECUTE | _WRITE_FILE | _READ_FILE | _TRUNCATE | _IOCTL_DEV

_READ = _EXECUTE | _READ_FILE | _READ_DIR
_WRITE = _READ_FILE | _READ_DIR | _WRITE_FILE | _TRUNCATE | _MAKE_REG | _REMOVE_FILE


def _call(name: str, *args: int | bytes | None) -> int:
    function = getattr(ctypes.CDLL(None, use_errno=True), name)
    function.restype = ctypes.c_long if name == "syscall" else ctypes.c_int
    result: int = function(
        *(ctypes.c_long(arg) if isinstance(arg, int) else arg for arg in args)
    )
    if result < 0:
        errno = ctypes.get_errno()
        raise OSError(errno, os.strerror(errno))
    return result


def _syscall(number: int, *args: int | bytes | None) -> int:
    return _call("syscall", number, *args)


def abi_version() -> int:
    """
    :returns: The version of Landlock, or 0 if it is not available.
    """
    if sys.platform != "linux" or hasattr(sys, "getandroidapilevel"):
        # Android ends a process that uses an unexpected system call
        return 0
    if os.uname().machine == "alpha":
        return 0
    try:
        return _syscall(_CREATE_RULESET, None, 0, _CREATE_RULESET_VERSION)
    except OSError:
        return 0


def _create_ruleset(version: int, read: Iterable[str], write: Iterable[str]) -> int:
    # Everything that is not allowed by a rule is denied
    rights = (1 << {1: 13, 2: 14, 3: 15, 4: 15}.get(version, 16)) - 1
    # Do not bind or connect TCP sockets
    network = 0b11 if version >= 4 else 0
    # Do not connect to abstract Unix sockets or send signals to other processes
    scope = 0b11 if version >= 6 else 0

    attributes = struct.pack("=QQQ", rights, network, scope)
    ruleset = _syscall(_CREATE_RULESET, attributes, len(attributes), 0)
    try:
        for paths, access in ((read, _READ), (write, _WRITE)):
            for path in paths:
                try:
                    fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
                except OSError:
                    continue
                try:
                    allowed = access & rights
                    if not stat.S_ISDIR(os.fstat(fd).st_mode):
                        allowed &= _FILE_RIGHTS
                    rule = struct.pack("=Qi", allowed, fd)
                    _syscall(_ADD_RULE, ruleset, _RULE_PATH_BENEATH, rule, 0)
                finally:
                    os.close(fd)
    except BaseException:
        os.close(ruleset)
        raise
    return ruleset


def check_call(
    command: Sequence[str],
    read: Iterable[str],
    write: Iterable[str],
    env: Mapping[str, str] | None = None,
) -> None:
    """
    Like :py:func:`subprocess.check_call`, but the program can only read and execute
    the files in ``read`` and write to the files in ``write``, including everything
    inside of directories. It cannot use TCP either, if Linux is recent enough.

    If Landlock is not available, the program is started without restrictions.
    """
    ruleset = None
    if version := abi_version():
        try:
            ruleset = _create_ruleset(version, read, write)
        except OSError:
            pass

    if ruleset is None:
        subprocess.check_call(command, env=env)
        return

    # A thread that restricts itself does not affect the other threads, only the
    # processes that it starts. So this does not need preexec_fn, which is not safe if
    # there are other threads.
    caller = threading.get_native_id()
    process: subprocess.Popen[bytes] | None = None
    error: BaseException | None = None

    def start() -> None:
        nonlocal process, error
        try:
            # If threads have been replaced by gevent or eventlet, this is not a new
            # thread and must not be restricted
            if threading.get_native_id() != caller:
                try:
                    _call("prctl", _PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
                    _syscall(_RESTRICT_SELF, ruleset, 0)
                except OSError:
                    pass
            process = subprocess.Popen(command, env=env)
        except BaseException as e:
            error = e

    try:
        thread = threading.Thread(target=start)
        thread.start()
        thread.join()
    finally:
        os.close(ruleset)

    if error is not None:
        raise error
    assert process is not None
    with process:
        try:
            returncode = process.wait()
        except BaseException:
            process.kill()
            raise
    if returncode:
        raise subprocess.CalledProcessError(returncode, command)
