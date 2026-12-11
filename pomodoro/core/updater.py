from __future__ import annotations

"""Pure-Python GitHub release checker, downloader, verifier, and Windows self-updater."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..version import APP_VERSION, GITHUB_RELEASES_API_URL, GITHUB_RELEASES_PAGE_URL

_SEMVER_RE = re.compile(
    r"^\s*v?(\d+)\.(\d+)(?:\.(\d+))?(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?\s*$"
)
_SHA256_LINE_RE = re.compile(r"^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$")
_CHUNK_SIZE = 64 * 1024
_USER_AGENT = "PomodoroDesktopUpdater/1.0"


class DownloadCancelledError(RuntimeError):
    """Raised when the user cancels an in-progress asset download."""


@dataclass(frozen=True)
class ReleaseInfo:
    tag_name: str
    version: str
    title: str
    notes: str
    html_url: str
    published_at: str
    asset_name: str
    asset_url: str
    asset_size: int
    sha256_url: Optional[str] = None
    expected_sha256: Optional[str] = None


def parse_semver(version_str: Any) -> Optional[Tuple[int, int, int, int, str]]:
    """Parse 'v1.4.0' or '1.4.0-rc1' into comparable tuple (maj, min, pat, is_stable, pre)."""
    if not isinstance(version_str, str):
        return None
    m = _SEMVER_RE.match(version_str)
    if not m:
        return None
    major = int(m.group(1))
    minor = int(m.group(2))
    patch = int(m.group(3) or 0)
    pre = m.group(4) or ""
    is_stable = 1 if not pre else 0
    return major, minor, patch, is_stable, pre


def is_newer_version(remote_ver: str, local_ver: str = APP_VERSION) -> bool:
    """Return True strictly when remote_ver > local_ver."""
    r = parse_semver(remote_ver)
    l = parse_semver(local_ver)
    if r is None or l is None:
        return False
    if r[:4] != l[:4]:
        return r[:4] > l[:4]
    if r[3] == 0 and l[3] == 0:
        return r[4] > l[4]
    return False


def parse_sha256_manifest(text: str, asset_name: str) -> Optional[str]:
    """Extract lowercase SHA256 hex digest matching asset_name from checksum text."""
    if not text:
        return None
    target_lower = (asset_name or "").strip().lower()
    fallback_hash: Optional[str] = None
    lines = [ln for ln in text.splitlines() if ln.strip()]
    for line in lines:
        m = _SHA256_LINE_RE.match(line)
        if not m:
            pure = line.strip()
            if len(lines) == 1 and re.fullmatch(r"[0-9a-fA-F]{64}", pure):
                return pure.lower()
            continue
        digest, fname = m.group(1).lower(), Path(m.group(2).strip()).name.lower()
        if fname == target_lower:
            return digest
        if len(lines) == 1:
            fallback_hash = digest
    return fallback_hash


def parse_github_release_payload(payload: Dict[str, Any]) -> Optional[ReleaseInfo]:
    """Parse GitHub /releases/latest JSON dict into ReleaseInfo; skip draft/prerelease."""
    if not isinstance(payload, dict):
        return None
    if payload.get("draft") or payload.get("prerelease"):
        return None

    tag_name = str(payload.get("tag_name") or "").strip()
    parsed = parse_semver(tag_name)
    if parsed is None:
        return None
    norm_version = f"{parsed[0]}.{parsed[1]}.{parsed[2]}" + (
        f"-{parsed[4]}" if parsed[4] else ""
    )

    assets = payload.get("assets") or []
    exe_assets = [
        a
        for a in assets
        if isinstance(a, dict)
        and str(a.get("name") or "").lower().endswith(".exe")
        and str(a.get("browser_download_url") or "").strip()
    ]
    if not exe_assets:
        return None

    def _asset_priority(item: Dict[str, Any]) -> Tuple[int, str]:
        name = str(item.get("name") or "")
        return (0 if "番茄钟" in name else 1, name.lower())

    exe_assets.sort(key=_asset_priority)
    chosen = exe_assets[0]
    asset_name = str(chosen.get("name") or "番茄钟.exe")
    asset_url = str(chosen.get("browser_download_url") or "").strip()
    try:
        asset_size = max(0, int(chosen.get("size") or 0))
    except (TypeError, ValueError):
        asset_size = 0

    sha_url: Optional[str] = None
    for a in assets:
        if not isinstance(a, dict):
            continue
        nm = str(a.get("name") or "").lower()
        url = str(a.get("browser_download_url") or "").strip()
        if url and (nm in ("sha256sums.txt", "sha256.txt") or nm.endswith(".sha256")):
            sha_url = url
            break

    return ReleaseInfo(
        tag_name=tag_name,
        version=norm_version,
        title=str(payload.get("name") or tag_name).strip(),
        notes=str(payload.get("body") or "").strip(),
        html_url=str(payload.get("html_url") or GITHUB_RELEASES_PAGE_URL).strip(),
        published_at=str(payload.get("published_at") or "").strip(),
        asset_name=asset_name,
        asset_url=asset_url,
        asset_size=asset_size,
        sha256_url=sha_url,
        expected_sha256=None,
    )


def should_auto_prompt(
    remote_version: str,
    local_version: str = APP_VERSION,
    skipped_version: str = "",
    last_prompt_iso: str = "",
    now: Optional[datetime] = None,
    cooldown_hours: int = 24,
) -> bool:
    """Return True if background check should show the gentle update nudge card."""
    if not is_newer_version(remote_version, local_version):
        return False
    skip_norm = parse_semver(skipped_version)
    rem_norm = parse_semver(remote_version)
    if skip_norm is not None and rem_norm is not None and skip_norm[:4] == rem_norm[:4]:
        if skip_norm[4] == rem_norm[4]:
            return False

    if last_prompt_iso:
        try:
            last_dt = datetime.fromisoformat(last_prompt_iso.strip())
            current = now or datetime.now()
            if (current - last_dt) < timedelta(hours=max(1, int(cooldown_hours))):
                return False
        except ValueError:
            pass
    return True


def _http_get_bytes(url: str, timeout: int = 12, accept: str = "*/*") -> bytes:
    req = Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept": accept,
        },
    )
    with urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_latest_release(
    api_url: str = GITHUB_RELEASES_API_URL,
    timeout: int = 10,
) -> Tuple[Optional[ReleaseInfo], Optional[str]]:
    """Query GitHub latest release cleanly; returns (ReleaseInfo|None, error_msg|None)."""
    try:
        raw = _http_get_bytes(
            api_url, timeout=timeout, accept="application/vnd.github+json"
        )
        payload = json.loads(raw.decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 403:
            return None, "GitHub API 请求受限（请稍后再试或前往浏览器查看）"
        if exc.code == 404:
            return None, "暂未找到可下载的发布版本"
        return None, f"GitHub 返回 HTTP {exc.code}"
    except (URLError, TimeoutError, OSError):
        return None, "网络连接超时或无法连接 GitHub"
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, "版本元数据解析失败"

    info = parse_github_release_payload(payload)
    if info is None:
        return None, "当前最新发布版暂未附带可执行程序"

    if info.sha256_url:
        try:
            sha_raw = _http_get_bytes(info.sha256_url, timeout=8)
            digest = parse_sha256_manifest(sha_raw.decode("utf-8", errors="ignore"), info.asset_name)
            if digest:
                info = ReleaseInfo(
                    tag_name=info.tag_name,
                    version=info.version,
                    title=info.title,
                    notes=info.notes,
                    html_url=info.html_url,
                    published_at=info.published_at,
                    asset_name=info.asset_name,
                    asset_url=info.asset_url,
                    asset_size=info.asset_size,
                    sha256_url=info.sha256_url,
                    expected_sha256=digest,
                )
        except Exception:
            pass

    return info, None


def verify_downloaded_exe(
    file_path: Path,
    expected_size: int = 0,
    expected_sha256: Optional[str] = None,
) -> Tuple[bool, str]:
    """Three-layer integrity check: file size, PE 'MZ' header, and optional SHA256."""
    if not file_path.exists() or not file_path.is_file():
        return False, "下载文件不存在"

    actual_size = file_path.stat().st_size
    if actual_size < 1024:
        return False, "下载文件过小，可能已损坏"
    if expected_size > 0 and actual_size != expected_size:
        return False, f"文件大小校验未通过（期望 {expected_size} 字节，实际 {actual_size} 字节）"

    with file_path.open("rb") as fh:
        magic = fh.read(2)
        if magic != b"MZ":
            return False, "文件不是有效的 Windows 可执行程序（缺少 MZ 文件头）"

    if expected_sha256:
        h = hashlib.sha256()
        with file_path.open("rb") as fh:
            while True:
                chunk = fh.read(_CHUNK_SIZE)
                if not chunk:
                    break
                h.update(chunk)
        actual_hex = h.hexdigest().lower()
        if actual_hex != expected_sha256.strip().lower():
            return False, "SHA256 校验和不匹配，文件可能不完整"

    return True, "校验通过"


def download_release_asset(
    release: ReleaseInfo,
    dest_dir: Optional[Path] = None,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    timeout: int = 25,
) -> Path:
    """Download release exe to dest_dir/.part, verify integrity, and atomically rename."""
    target_dir = Path(dest_dir) if dest_dir else Path(tempfile.gettempdir()) / "pomodoro_update"
    target_dir.mkdir(parents=True, exist_ok=True)

    safe_name = Path(release.asset_name or "番茄钟.exe").name
    part_path = target_dir / f"{safe_name}.{release.version}.part"
    final_path = target_dir / f"{release.version}_{safe_name}"

    for p in (part_path, final_path):
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass

    req = Request(
        release.asset_url,
        headers={"User-Agent": _USER_AGENT, "Accept": "application/octet-stream"},
    )
    downloaded = 0
    try:
        with urlopen(req, timeout=timeout) as resp:
            header_len = resp.headers.get("Content-Length")
            total = int(header_len) if header_len and header_len.isdigit() else int(release.asset_size or 0)
            with part_path.open("wb") as out:
                while True:
                    if cancel_check is not None and cancel_check():
                        raise DownloadCancelledError("已取消下载")
                    chunk = resp.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb is not None:
                        progress_cb(downloaded, total)
    except Exception:
        if part_path.exists():
            try:
                part_path.unlink()
            except OSError:
                pass
        raise

    ok, err = verify_downloaded_exe(
        part_path,
        expected_size=release.asset_size,
        expected_sha256=release.expected_sha256,
    )
    if not ok:
        try:
            part_path.unlink()
        except OSError:
            pass
        raise ValueError(err)

    os.replace(str(part_path), str(final_path))
    return final_path


def is_frozen_executable() -> bool:
    """Return True when running from a PyInstaller-packaged executable."""
    return bool(getattr(sys, "frozen", False))


def can_replace_current_exe(target_exe: Optional[Path] = None) -> Tuple[bool, str]:
    """Check if running as packaged exe and target directory allows write/replace."""
    if not is_frozen_executable():
        return False, "当前为源码运行模式，请前往 GitHub 下载新版程序"
    exe_path = Path(target_exe) if target_exe else Path(sys.executable)
    parent = exe_path.parent
    if not parent.exists():
        return False, "程序所在目录不存在"
    probe = parent / f".pomodoro_write_probe_{os.getpid()}.tmp"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError:
        return False, f"当前目录无写入权限（{parent}），请手动覆盖更新"
    return True, ""


def build_windows_replace_script(
    current_pid: int,
    target_exe: Path,
    new_exe: Path,
    log_path: Optional[Path] = None,
) -> str:
    """Generate a UTF-8 batch script that waits for exit, swaps exe with rollback, and relaunches."""
    target_str = str(Path(target_exe).resolve())
    new_str = str(Path(new_exe).resolve())
    bak_str = f"{target_str}.bak"
    script_log = str(
        log_path or (Path(tempfile.gettempdir()) / "pomodoro_self_update.log")
    )

    return "\r\n".join(
        [
            "@echo off",
            "chcp 65001 > nul",
            f"set \"LOG={script_log}\"",
            f"set \"TARGET={target_str}\"",
            f"set \"NEW_EXE={new_str}\"",
            f"set \"BAK_EXE={bak_str}\"",
            f"set \"OLD_PID={int(current_pid)}\"",
            "set /a WAIT_COUNT=0",
            ":wait_exit",
            "tasklist /FI \"PID eq %OLD_PID%\" 2>nul | find \"%OLD_PID%\" >nul",
            "if errorlevel 1 goto do_swap",
            "ping 127.0.0.1 -n 2 > nul",
            "set /a WAIT_COUNT+=1",
            "if %WAIT_COUNT% LSS 30 goto wait_exit",
            "echo [ERROR] Timed out waiting for PID %OLD_PID% to exit.>> \"%LOG%\"",
            "exit /b 1",
            "",
            ":do_swap",
            "if exist \"%BAK_EXE%\" del /f /q \"%BAK_EXE%\" >nul 2>&1",
            "if exist \"%TARGET%\" (",
            "    move /Y \"%TARGET%\" \"%BAK_EXE%\" >nul 2>&1",
            "    if errorlevel 1 (",
            "        echo [ERROR] Failed to backup existing executable.>> \"%LOG%\"",
            "        exit /b 1",
            "    )",
            ")",
            "move /Y \"%NEW_EXE%\" \"%TARGET%\" >nul 2>&1",
            "if errorlevel 1 (",
            "    echo [ERROR] Failed to move new executable into place; rolling back.>> \"%LOG%\"",
            "    if exist \"%BAK_EXE%\" move /Y \"%BAK_EXE%\" \"%TARGET%\" >nul 2>&1",
            "    exit /b 1",
            ")",
            "if exist \"%BAK_EXE%\" del /f /q \"%BAK_EXE%\" >nul 2>&1",
            "start \"\" \"%TARGET%\"",
            "(goto) 2>nul & del \"%~f0\"",
            "",
        ]
    )


def launch_windows_self_update(
    new_exe: Path,
    target_exe: Optional[Path] = None,
    pid: Optional[int] = None,
) -> Path:
    """Write self-replace batch helper and spawn it detached with hidden console."""
    target = Path(target_exe) if target_exe else Path(sys.executable)
    proc_pid = int(pid if pid is not None else os.getpid())
    script_dir = Path(tempfile.gettempdir()) / "pomodoro_update"
    script_dir.mkdir(parents=True, exist_ok=True)
    bat_path = script_dir / f"apply_update_{proc_pid}.bat"
    bat_path.write_text(
        build_windows_replace_script(proc_pid, target, new_exe),
        encoding="utf-8",
    )

    creationflags = 0
    if sys.platform == "win32":
        creationflags = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    subprocess.Popen(
        ["cmd.exe", "/c", str(bat_path)],
        close_fds=True,
        creationflags=creationflags,
    )
    return bat_path
