"""ClipForge bridge — editing tools for the Misevane MCP server (v2.9.3).

Misevane stays zero-dependency: this module only orchestrates. The actual
cutting is done by ClipForge (the companion local-first clip planner /
renderer) running as a subprocess on the same machine. ClipForge is an
optional companion, not a hard dependency — when it is not installed the
tools return a clear install hint instead of failing obscurely, and every
other Misevane tool keeps working offline.

Safety contract:
- subprocess is always invoked with an argv list (never a shell string),
  so paths and arguments cannot inject commands;
- input paths must exist and be regular files (or a folder for batch);
- output directories are created, never cleaned; refusing the filesystem
  root and refusing to overwrite the input video/transcript itself;
- nothing leaves the machine: no network calls in this module, ClipForge
  itself is local-first (ffmpeg on local files);
- failures are reported as failures (isError), with ClipForge's own
  stderr tail — a tool never claims success without output on disk.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

INSTALL_HINT = (
    "ClipForge is not installed, so the clip tools cannot run. "
    "Install the companion editor (zero dependencies, needs ffmpeg for "
    "rendering):\n"
    "  pip install git+https://github.com/lis022892-dot/clipforge\n"
    "Then restart this MCP server. All other Misevane tools work without it."
)

_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
_TRANSCRIPT_EXTS = (".srt", ".json", ".txt")


class ClipError(Exception):
    """A clip tool failure that must be reported, not hidden."""


def clipforge_argv() -> list[str] | None:
    """How to invoke ClipForge here, or None when it is not installed."""
    exe = shutil.which("clipforge")
    if exe:
        return [exe]
    if importlib.util.find_spec("clipforge") is not None:
        return [sys.executable, "-m", "clipforge.cli"]
    return None


def _require_clipforge() -> list[str]:
    argv = clipforge_argv()
    if argv is None:
        raise ClipError(INSTALL_HINT)
    return argv


def _input_file(raw: object, label: str) -> Path:
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise ClipError(f"{label} must be a non-empty local file path")
    path = Path(raw).expanduser()
    if not path.is_file():
        raise ClipError(f"{label} not found (or not a file): {raw}")
    return path.resolve()


def _input_dir(raw: object, label: str) -> Path:
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise ClipError(f"{label} must be a non-empty local folder path")
    path = Path(raw).expanduser()
    if not path.is_dir():
        raise ClipError(f"{label} not found (or not a folder): {raw}")
    return path.resolve()


def _output_dir(raw: object, protected: list[Path]) -> Path:
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise ClipError("out_dir must be a non-empty local folder path")
    path = Path(raw).expanduser().resolve()
    if path.parent == path:
        raise ClipError("out_dir must not be the filesystem root")
    for item in protected:
        if path == item:
            raise ClipError(f"out_dir would overwrite input: {item}")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _num(args: dict, key: str, default: float, lo: float, hi: float) -> float:
    try:
        value = float(args.get(key, default))
    except (TypeError, ValueError):
        raise ClipError(f"{key} must be a number")
    if not lo <= value <= hi:
        raise ClipError(f"{key} must be between {lo} and {hi}, got {value}")
    return value


def _plan_flags(args: dict) -> list[str]:
    top = int(_num(args, "top", 5, 1, 50))
    min_s = _num(args, "min_seconds", 15, 1, 3600)
    max_s = _num(args, "max_seconds", 60, 1, 7200)
    if max_s < min_s:
        raise ClipError("max_seconds must be >= min_seconds")
    min_score = _num(args, "min_score", 0, 0, 1000)
    return ["--top", str(top), "--min", str(min_s), "--max", str(max_s),
            "--min-score", str(min_score)]


def _run(argv: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ClipError(f"ClipForge timed out after {timeout}s: "
                        f"{' '.join(argv[1:3])} ...")
    except OSError as exc:
        raise ClipError(f"could not start ClipForge: {exc}")


def _checked(proc: subprocess.CompletedProcess, what: str) -> str:
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip()[-600:]
        raise ClipError(f"ClipForge {what} failed (exit {proc.returncode})"
                        + (f": {tail}" if tail else ""))
    return proc.stdout


def _sidecar_transcript(video: Path) -> Path | None:
    for ext in _TRANSCRIPT_EXTS:
        candidate = video.with_suffix(ext)
        if candidate.is_file():
            return candidate
    return None


def _transcript_for(args: dict, video: Path | None) -> Path:
    if args.get("transcript_path"):
        return _input_file(args["transcript_path"], "transcript_path")
    if video is not None:
        sidecar = _sidecar_transcript(video)
        if sidecar is not None:
            return sidecar
        raise ClipError(
            f"no transcript given and no same-name .srt/.json/.txt next to "
            f"{video.name}; pass transcript_path (a storyboard SRT from "
            f"storyboard_srt works too)")
    raise ClipError("transcript_path is required")


def clip_plan(args: dict) -> str:
    """Rank clip candidates; returns ClipForge's JSON plan verbatim."""
    base = _require_clipforge()
    video = (_input_file(args["video_path"], "video_path")
             if args.get("video_path") else None)
    transcript = _transcript_for(args, video)
    proc = _run(base + ["plan", str(transcript), "--format", "json"]
                + _plan_flags(args), timeout=180)
    out = _checked(proc, "plan").strip()
    try:
        json.loads(out)
    except json.JSONDecodeError:
        raise ClipError("ClipForge plan returned non-JSON output: "
                        + out[-300:])
    return out


def _list_outputs(out_dir: Path) -> list[dict]:
    files = []
    for path in sorted(out_dir.rglob("*")):
        if path.is_file():
            files.append({"path": str(path), "bytes": path.stat().st_size})
    return files


def clip_render(args: dict) -> str:
    """Cut real short clips (+captions/cover/publish pack) via ClipForge."""
    base = _require_clipforge()
    video = _input_file(args.get("video_path"), "video_path")
    if video.suffix.lower() not in _VIDEO_EXTS:
        raise ClipError(f"video_path must be a video file "
                        f"({', '.join(sorted(_VIDEO_EXTS))}): {video.name}")
    transcript = _transcript_for(args, video)
    out_dir = _output_dir(args.get("out_dir", "clips"), [video, transcript])
    vertical = str(args.get("vertical", "blur"))
    if vertical not in ("none", "crop", "blur"):
        raise ClipError("vertical must be one of: none, crop, blur")
    argv = base + ["render", str(video), str(transcript),
                   "--out", str(out_dir), "--vertical", vertical]
    if args.get("captions", True):
        argv.append("--captions")
    if args.get("loudnorm", True):
        argv.append("--loudnorm")
    if args.get("cover", True):
        argv.append("--cover")
    argv += _plan_flags(args)
    proc = _run(argv, timeout=1800)
    stdout = _checked(proc, "render")
    outputs = _list_outputs(out_dir)
    videos = [f for f in outputs
              if Path(f["path"]).suffix.lower() in _VIDEO_EXTS]
    if not videos:
        raise ClipError("ClipForge render exited 0 but no video file was "
                        f"written under {out_dir}; stdout tail: "
                        + stdout.strip()[-300:])
    return json.dumps({"out_dir": str(out_dir), "clips": videos,
                       "files": outputs}, ensure_ascii=False, indent=2)


def clip_publish_pack(args: dict) -> str:
    """Write publish.md + publish.json (titles/hooks/hashtags) for clips."""
    base = _require_clipforge()
    video = (_input_file(args["video_path"], "video_path")
             if args.get("video_path") else None)
    transcript = _transcript_for(args, video)
    out_dir = _output_dir(args.get("out_dir", "clips"), [transcript])
    flags = _plan_flags(args)
    md = _checked(_run(base + ["plan", str(transcript),
                               "--format", "publish"] + flags,
                       timeout=180), "publish plan")
    plan_json = _checked(_run(base + ["plan", str(transcript),
                                      "--format", "json"] + flags,
                              timeout=180), "plan")
    try:
        entries = json.loads(plan_json)
    except json.JSONDecodeError:
        raise ClipError("ClipForge plan returned non-JSON output")
    md_path = out_dir / "publish.md"
    json_path = out_dir / "publish.json"
    md_path.write_text(md, encoding="utf-8")
    json_path.write_text(json.dumps(
        {"source": transcript.name, "clips": entries},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return json.dumps({"publish_md": str(md_path),
                       "publish_json": str(json_path),
                       "clips": entries}, ensure_ascii=False, indent=2)


def clip_batch(args: dict) -> str:
    """Run the full go pipeline on every video in a folder."""
    base = _require_clipforge()
    folder = _input_dir(args.get("folder"), "folder")
    out_dir = _output_dir(args.get("out_dir", "clips"), [])
    if out_dir == folder:
        raise ClipError("out_dir must differ from the input folder")
    vertical = str(args.get("vertical", "blur"))
    if vertical not in ("none", "crop", "blur"):
        raise ClipError("vertical must be one of: none, crop, blur")
    argv = base + ["batch", str(folder), "--out", str(out_dir),
                   "--vertical", vertical]
    if not args.get("captions", True):
        argv.append("--no-captions")
    if args.get("force"):
        argv.append("--force")
    argv += _plan_flags(args)
    proc = _run(argv, timeout=3600)
    summary = (proc.stdout or "").strip()
    packs = sorted(str(p) for p in out_dir.rglob("publish.json"))
    if proc.returncode != 0 and not packs:
        tail = (proc.stderr or summary)[-600:]
        raise ClipError(f"ClipForge batch failed (exit {proc.returncode})"
                        + (f": {tail}" if tail else ""))
    return json.dumps({"out_dir": str(out_dir),
                       "exit_code": proc.returncode,
                       "summary": summary.splitlines()[-1:] or [],
                       "publish_packs": packs,
                       "log_tail": summary[-1200:]},
                      ensure_ascii=False, indent=2)


CLIP_TOOLS = {
    "clip_plan": clip_plan,
    "clip_render": clip_render,
    "clip_publish_pack": clip_publish_pack,
    "clip_batch": clip_batch,
}


def call_clip_tool(name: str, args: dict) -> tuple[str, bool]:
    """Dispatch one clip tool; returns (text, is_error). Never raises."""
    try:
        return CLIP_TOOLS[name](args or {}), False
    except ClipError as exc:
        return str(exc), True
    except Exception as exc:  # report, never crash the server loop
        return f"clip tool {name} failed: {exc}", True
