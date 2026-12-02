"""PEP 578 audit hook enforcing network and filesystem rules in the child."""

from contextlib import contextmanager
import os
import sys
from typing import Any, Iterator
from src.sandbox.models import SandboxConfig

# Network events unconditionally blocked while untrusted code runs
NETWORK_EVENTS = frozenset({
    "socket.__new__",
    "socket.connect",
    "socket.bind",
    "socket.sendmsg",
    "socket.sendto",
    "socket.getaddrinfo",
    "socket.gethostbyname",
    "socket.gethostbyaddr",
    "socket.getnameinfo",
    "socket.sethostname",
    "urllib.Request",
    "http.client.connect",
    "http.client.send",
    "ftplib.connect",
    "smtplib.connect",
    "imaplib.open",
    "poplib.connect",
    "telnetlib.open",
    "webbrowser.open",
})

# Process-spawning events unconditionally blocked while untrusted code runs
PROCESS_EVENTS = frozenset({
    "subprocess.Popen",
    "os.system",
    "os.exec",
    "os.posix_spawn",
    "os.fork",
    "os.forkpty",
    "os.spawn",
    "pty.spawn",
})

# Read-only filesystem events whose first argument is a path
READ_PATH_EVENTS = frozenset({
    "os.listdir",
    "os.scandir",
    "os.chdir",
    "os.listxattr",
    "os.getxattr",
    "glob.glob",
    "pathlib.Path.glob",
    "pathlib.Path.rglob",
})

# Mutating filesystem events whose first argument is a path
WRITE_PATH_EVENTS = frozenset({
    "os.remove",
    "os.rmdir",
    "os.mkdir",
    "os.chmod",
    "os.chown",
    "os.truncate",
    "os.utime",
    "os.chflags",
    "os.setxattr",
    "os.removexattr",
    "shutil.rmtree",
    "shutil.chown",
})

# Two-path events: (source_writable, dest_writable)
TWO_PATH_EVENTS: dict[str, tuple[bool, bool]] = {
    "os.rename": (True, True),
    "os.link": (False, True),
    "os.symlink": (False, True),
    "shutil.copyfile": (False, True),
    "shutil.copymode": (False, True),
    "shutil.copystat": (False, True),
    "shutil.copytree": (False, True),
    "shutil.move": (True, True),
    "shutil.make_archive": (True, False),
    "shutil.unpack_archive": (False, True),
}

# Bitmask of os.open() flags that request write/create/modify access
WRITE_OPEN_FLAGS = (
    os.O_WRONLY
    | os.O_RDWR
    | os.O_CREAT
    | os.O_TRUNC
    | os.O_APPEND
)


def _open_is_write(args: tuple[Any, ...]) -> bool:
    """Return True if an `open` audit event requests write access."""
    mode = args[1] if len(args) > 1 else None
    flags = args[2] if len(args) > 2 else None
    if isinstance(mode, str) and any(c in mode for c in "wax+"):
        return True
    if isinstance(flags, int) and (flags & WRITE_OPEN_FLAGS):
        return True
    return False


class SandboxAudit:
    """Enforces network and filesystem restrictions via sys.addaudithook."""

    def __init__(self, config: SandboxConfig) -> None:
        self._rw_roots: tuple[str, ...] = tuple(
            os.path.realpath(directory)
            for directory in config.allowed_directories
        )
        self._ro_roots: tuple[str, ...] = tuple(
            os.path.realpath(directory)
            for directory in config.read_only_directories
        )
        self._enforcing = False
        self._trusted_fs_depth = 0
        self._in_hook = False

    def install(self) -> None:
        """Register the audit hook with the CPython interpreter."""
        sys.addaudithook(self._hook)

    @contextmanager
    def enforcing(self) -> Iterator[None]:
        """Enable policy enforcement for the duration of untrusted exec()."""
        prev = self._enforcing
        self._enforcing = True
        try:
            yield
        finally:
            self._enforcing = prev

    @contextmanager
    def trusted_fs(self) -> Iterator[None]:
        """Temporarily allow stdlib filesystem reads (e.g. safe_import)."""
        self._trusted_fs_depth += 1
        try:
            yield
        finally:
            self._trusted_fs_depth -= 1

    def _is_in_roots(self, resolved: str, roots: tuple[str, ...]) -> bool:
        """Return True if resolved path is inside any of the given roots."""
        for root in roots:
            if root == os.sep:
                return True
            if resolved == root or resolved.startswith(root + os.sep):
                return True
        return False

    def _is_allowed_path(self, raw_path: Any, write: bool) -> bool:
        """Return True if raw_path is allowed for read or write access."""
        roots = self._rw_roots if write else (self._rw_roots + self._ro_roots)
        if not roots:
            return False
        if isinstance(raw_path, int):
            return raw_path in (0, 1, 2)
        if not isinstance(raw_path, (str, bytes, os.PathLike)):
            return False
        try:
            resolved = os.path.realpath(os.fsdecode(raw_path))
        except (OSError, ValueError, TypeError):
            return False
        return self._is_in_roots(resolved, roots)

    def _check_path(self, raw_path: Any, event: str, write: bool) -> None:
        """Raise PermissionError if raw_path is denied for this access mode."""
        if raw_path is None:
            raw_path = os.getcwd()
        if not self._is_allowed_path(raw_path, write=write):
            access = "Write" if write else "Filesystem"
            raise PermissionError(
                f"{access} access via '{event}' to {raw_path!r} "
                "is not allowed in the sandbox."
            )

    def _hook(self, event: str, args: tuple[Any, ...]) -> None:
        """PEP 578 audit callback invoked by CPython before sensitive ops."""
        if not self._enforcing or self._in_hook:
            return
        self._in_hook = True
        try:
            if event in NETWORK_EVENTS:
                raise PermissionError(
                    f"Network access via '{event}' is blocked in the sandbox."
                )
            if event in PROCESS_EVENTS:
                raise PermissionError(
                    f"Process execution via '{event}' is blocked "
                    "in the sandbox."
                )
            if self._trusted_fs_depth > 0:
                return
            if event == "open" and args:
                self._check_path(args[0], event, write=_open_is_write(args))
            elif event in READ_PATH_EVENTS and args:
                self._check_path(args[0], event, write=False)
            elif event in WRITE_PATH_EVENTS and args:
                self._check_path(args[0], event, write=True)
            elif event in TWO_PATH_EVENTS and len(args) >= 2:
                src_w, dst_w = TWO_PATH_EVENTS[event]
                self._check_path(args[0], event, write=src_w)
                self._check_path(args[1], event, write=dst_w)
        finally:
            self._in_hook = False
