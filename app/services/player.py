import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from urllib.parse import urlsplit

from app.acestream.client import EngineClient, StreamSession
from app.acestream.content_id import IdKind, parse_content_id
from app.acestream.errors import EngineError
from app.config import VLC_PATH


class PlayerError(Exception):
    """The player could not be started."""


class VlcNotFoundError(PlayerError):
    pass


def vlc_candidates(platform: str = sys.platform) -> list[Path]:
    """Where VLC is installed on Windows, macOS, or Linux (outside PATH)."""
    if platform == "win32":
        roots = {
            os.environ.get(name) for name in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")
        }
        return [Path(root) / "VideoLAN" / "VLC" / "vlc.exe" for root in sorted(filter(None, roots))]
    if platform == "darwin":
        return [Path("/Applications/VLC.app/Contents/MacOS/VLC")]
    return [Path("/snap/bin/vlc")]


def find_vlc(
    configured: str | None = VLC_PATH,
    *,
    candidates: Iterable[Path] | None = None,
    platform: str = sys.platform,
) -> str | None:
    """Path of the VLC executable: the setting, the usual install folders, or PATH."""
    if configured:
        return configured if Path(configured).is_file() else None
    for candidate in vlc_candidates(platform) if candidates is None else candidates:
        if candidate.is_file():
            return str(candidate)
    return shutil.which("vlc")


def open_in_player(
    client: EngineClient,
    content_id: str,
    *,
    kind: IdKind | None = None,
    title: str | None = None,
    vlc_path: str | None = None,
    launcher: Callable[..., subprocess.Popen] = subprocess.Popen,
    platform: str = sys.platform,
) -> StreamSession:
    """Starts the stream on the engine and opens its playback URL in VLC.

    VLC is looked up first, so a missing player never starts an engine session.
    Raises `PlayerError` (or `VlcNotFoundError`) and the engine's `EngineError`s.
    The session is left running: VLC is now reading it. `kind` is how the engine
    loaded the identifier before, if known; the returned session says how it did now.
    """
    content_id = parse_content_id(content_id)
    vlc = vlc_path or find_vlc()
    if not vlc:
        raise VlcNotFoundError("VLC not found: install it or set ACELIST_VLC_PATH")

    stream = client.start_stream(content_id, kind)
    if urlsplit(stream.playback_url).scheme not in ("http", "https"):
        _stop_quietly(client, stream)
        raise PlayerError("playback URL must be http or https")

    # An argument list with no shell; the title is glued to its option so it can
    # never be read as an option of its own.
    command = [vlc]
    if title:
        command.append(f"--meta-title={title}")
    command.append(stream.playback_url)
    detach: dict[str, object] = (
        {"creationflags": getattr(subprocess, "DETACHED_PROCESS", 0)}
        if platform == "win32"
        else {"start_new_session": True}
    )
    try:
        launcher(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            # Detached so VLC outlives AceList's console on Windows and POSIX alike.
            **detach,
        )
    except OSError as exc:
        _stop_quietly(client, stream)
        raise PlayerError(f"could not start VLC: {exc}") from exc
    return stream


def _stop_quietly(client: EngineClient, stream: StreamSession) -> None:
    # Cleanup after a failure: the original error is the one worth reporting.
    try:
        client.stop(stream)
    except EngineError:
        pass
