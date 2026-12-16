import getpass
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

_LINUX_ENGINE_NAMES = ("acestreamengine", "start-engine", "acestreamplayer.engine")


def _wine_executable() -> str | None:
    return shutil.which("wine") or shutil.which("wine-stable")


def _linux_engine_candidates() -> list[Path]:
    home = Path.home()
    found = [
        Path("/snap/bin/acestreamplayer.engine"),
        Path("/usr/bin/acestreamengine"),
        Path("/usr/local/bin/acestreamengine"),
        Path("/opt/acestream/start-engine"),
        Path("/opt/acestream/acestreamengine"),
        home / ".local" / "share" / "acestream" / "start-engine",
        home / ".local" / "share" / "acestream" / "acestreamengine",
        home / "acestream" / "start-engine",
        home / "acestream" / "acestreamengine",
    ]
    if _wine_executable():
        prefix = Path(os.environ.get("WINEPREFIX") or (home / ".wine"))
        user = getpass.getuser()
        for folder in ("Roaming", "Local"):
            found.append(
                prefix
                / "drive_c"
                / "users"
                / user
                / "AppData"
                / folder
                / "ACEStream"
                / "engine"
                / "ace_engine.exe"
            )
    return found


def engine_candidates(platform: str = sys.platform) -> list[Path]:
    """Where Ace Stream Media puts its engine on Windows or Linux."""
    if platform != "win32":
        return _linux_engine_candidates()
    found = []
    for name in ("APPDATA", "LOCALAPPDATA"):
        if root := os.environ.get(name):
            found.append(Path(root) / "ACEStream" / "engine" / "ace_engine.exe")
    roots = {os.environ.get(name) for name in ("ProgramFiles", "ProgramFiles(x86)")}
    for root in sorted(filter(None, roots)):
        found.append(Path(root) / "ACEStream" / "engine" / "ace_engine.exe")
    return found


def find_engine_executable(
    candidates: Iterable[Path] | None = None, *, platform: str = sys.platform
) -> str | None:
    """Path of the installed engine executable, if Ace Stream is installed."""
    for candidate in engine_candidates(platform) if candidates is None else candidates:
        if candidate.is_file():
            return str(candidate)
    if candidates is None and platform != "win32":
        for name in _LINUX_ENGINE_NAMES:
            if found := shutil.which(name):
                return found
    return None


class EngineStartError(Exception):
    """The engine executable could not be launched."""


def engine_command(executable: Path, *, platform: str = sys.platform) -> list[str]:
    """Command line to launch the engine on this platform."""
    if platform == "win32":
        return [str(executable)]
    if executable.suffix.lower() == ".exe":
        wine = _wine_executable()
        if not wine:
            raise EngineStartError("wine is required to run a Windows engine executable")
        return [wine, str(executable)]
    if executable.name in _LINUX_ENGINE_NAMES:
        return [str(executable), "--client-console"]
    return [str(executable)]


def start_engine(
    path: str,
    *,
    launcher: Callable[..., subprocess.Popen] = subprocess.Popen,
    platform: str = sys.platform,
) -> None:
    """Launches the installed engine and returns at once; it takes a few seconds to answer."""
    executable = Path(path)
    if not executable.is_file():
        raise EngineStartError(f"engine executable not found: {path}")
    command = engine_command(executable, platform=platform)
    detach: dict[str, object] = (
        {"creationflags": getattr(subprocess, "DETACHED_PROCESS", 0)}
        if platform == "win32"
        else {"start_new_session": True}
    )
    try:
        # An argument list and no shell; detached so it outlives AceList, like VLC.
        launcher(
            command,
            cwd=str(executable.parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            **detach,
        )
    except OSError as exc:
        raise EngineStartError(f"could not start the engine: {exc}") from exc
