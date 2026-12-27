"""ClipForge bridge tools (v2.9.3): clip_plan / clip_render /
clip_publish_pack / clip_batch orchestrate the optional ClipForge
companion as a subprocess. These tests fake the subprocess — the real
end-to-end cut is verified separately with ffmpeg on a test video.
Contract: missing ClipForge returns an install hint as an error,
bad paths/numbers are rejected before any subprocess runs, failures
are reported as failures, and clip_render never claims success
without a video file on disk."""
from __future__ import annotations

import json
import subprocess

import pytest

from promptforge import clipbridge
from promptforge.mcp_server import TOOLS, handle

CLIP_NAMES = {"clip_plan", "clip_render", "clip_publish_pack", "clip_batch"}
WRITE_NAMES = {"clip_render", "clip_publish_pack", "clip_batch"}


def _tool(name):
    return next(t for t in TOOLS if t["name"] == name)


# --- tool list / annotations -------------------------------------------------

def test_clip_tools_registered():
    names = [t["name"] for t in TOOLS]
    assert CLIP_NAMES <= set(names)
    assert len(names) == 37  # 33 + 4 clip bridge tools (v2.9.3)


def test_clip_annotations_match_behaviour():
    plan = _tool("clip_plan")["annotations"]
    assert plan == {"readOnlyHint": True, "destructiveHint": False,
                    "idempotentHint": True, "openWorldHint": False}
    for name in WRITE_NAMES:
        ann = _tool(name)["annotations"]
        assert ann["readOnlyHint"] is False, name
        assert ann["destructiveHint"] is False, name
        assert ann["idempotentHint"] is False, name
        assert ann["openWorldHint"] is False, name


def test_clip_schemas_declare_required_inputs():
    assert _tool("clip_render")["inputSchema"]["required"] == ["video_path"]
    assert _tool("clip_batch")["inputSchema"]["required"] == ["folder"]


# --- missing ClipForge -------------------------------------------------------

def test_missing_clipforge_returns_install_hint(monkeypatch):
    monkeypatch.setattr(clipbridge, "clipforge_argv", lambda: None)
    for name in CLIP_NAMES:
        text, is_error = clipbridge.call_clip_tool(name, {})
        assert is_error is True, name
        assert "ClipForge is not installed" in text, name
        assert "pip install" in text, name


def test_missing_clipforge_via_mcp_handle(monkeypatch):
    monkeypatch.setattr(clipbridge, "clipforge_argv", lambda: None)
    resp = handle({"method": "tools/call", "id": 7, "params": {
        "name": "clip_plan", "arguments": {"transcript_path": "x.srt"}}})
    assert resp["result"]["isError"] is True
    assert "not installed" in resp["result"]["content"][0]["text"]


# --- fake subprocess harness -------------------------------------------------

class FakeRun:
    """Records argv lists; replies from a queue of (rc, stdout, stderr)."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, argv, timeout):
        assert isinstance(argv, list)  # never a shell string
        self.calls.append((argv, timeout))
        rc, out, err = self.replies.pop(0)
        return subprocess.CompletedProcess(argv, rc, out, err)


@pytest.fixture
def fake(monkeypatch):
    def install(replies):
        run = FakeRun(replies)
        monkeypatch.setattr(clipbridge, "clipforge_argv",
                            lambda: ["clipforge"])
        monkeypatch.setattr(clipbridge, "_run", run)
        return run
    return install


@pytest.fixture
def media(tmp_path):
    video = tmp_path / "talk.mp4"
    video.write_bytes(b"\x00" * 64)
    srt = tmp_path / "talk.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:05,000\nhello\n",
                   encoding="utf-8")
    return video, srt


# --- clip_plan ---------------------------------------------------------------

def test_clip_plan_returns_json_verbatim(fake, media):
    _video, srt = media
    run = fake([(0, '[{"rank": 1, "start": 0, "end": 20}]', "")])
    text, is_error = clipbridge.call_clip_tool(
        "clip_plan", {"transcript_path": str(srt), "top": 3})
    assert is_error is False
    assert json.loads(text)[0]["rank"] == 1
    argv, timeout = run.calls[0]
    assert argv[:2] == ["clipforge", "plan"]
    assert "--format" in argv and "json" in argv
    assert argv[argv.index("--top") + 1] == "3"
    assert timeout == 180


def test_clip_plan_sidecar_transcript(fake, media):
    video, _srt = media
    fake([(0, "[]", "")])
    _text, is_error = clipbridge.call_clip_tool(
        "clip_plan", {"video_path": str(video)})
    assert is_error is False


def test_clip_plan_non_json_is_error(fake, media):
    _video, srt = media
    fake([(0, "not json at all", "")])
    text, is_error = clipbridge.call_clip_tool(
        "clip_plan", {"transcript_path": str(srt)})
    assert is_error is True
    assert "non-JSON" in text


def test_clipforge_failure_surfaces_stderr(fake, media):
    _video, srt = media
    fake([(2, "", "boom: bad transcript")])
    text, is_error = clipbridge.call_clip_tool(
        "clip_plan", {"transcript_path": str(srt)})
    assert is_error is True
    assert "exit 2" in text and "boom" in text


# --- path / number validation (no subprocess may run) ------------------------

def test_missing_input_file_rejected(fake, tmp_path):
    run = fake([])
    text, is_error = clipbridge.call_clip_tool(
        "clip_render", {"video_path": str(tmp_path / "nope.mp4")})
    assert is_error is True and "not found" in text
    assert run.calls == []


def test_non_video_extension_rejected(fake, media):
    _video, srt = media
    run = fake([])
    text, is_error = clipbridge.call_clip_tool(
        "clip_render", {"video_path": str(srt)})
    assert is_error is True and "video file" in text
    assert run.calls == []


def test_out_dir_root_and_input_overwrite_rejected(fake, media):
    video, _srt = media
    run = fake([])
    text, is_error = clipbridge.call_clip_tool(
        "clip_render", {"video_path": str(video), "out_dir": "/"})
    assert is_error is True and "root" in text
    text, is_error = clipbridge.call_clip_tool(
        "clip_render", {"video_path": str(video),
                        "out_dir": str(video.resolve())})
    assert is_error is True and "overwrite" in text
    assert run.calls == []


def test_number_bounds_rejected(fake, media):
    _video, srt = media
    run = fake([])
    for args in ({"top": 0}, {"top": 999}, {"min_seconds": 90,
                 "max_seconds": 30}, {"top": "many"}):
        text, is_error = clipbridge.call_clip_tool(
            "clip_plan", {"transcript_path": str(srt), **args})
        assert is_error is True, args
    assert run.calls == []


def test_bad_vertical_rejected(fake, media):
    video, _srt = media
    run = fake([])
    text, is_error = clipbridge.call_clip_tool(
        "clip_render", {"video_path": str(video), "vertical": "diagonal"})
    assert is_error is True and "vertical" in text
    assert run.calls == []


def test_batch_out_equals_in_rejected(fake, tmp_path):
    run = fake([])
    text, is_error = clipbridge.call_clip_tool(
        "clip_batch", {"folder": str(tmp_path), "out_dir": str(tmp_path)})
    assert is_error is True and "differ" in text
    assert run.calls == []


def test_no_transcript_anywhere_is_clear_error(fake, tmp_path):
    video = tmp_path / "lonely.mp4"
    video.write_bytes(b"\x00" * 8)
    fake([])
    text, is_error = clipbridge.call_clip_tool(
        "clip_plan", {"video_path": str(video)})
    assert is_error is True and "transcript_path" in text


# --- clip_render / publish pack / batch with fake subprocess -----------------

def test_clip_render_lists_written_files(fake, media, tmp_path, monkeypatch):
    video, _srt = media
    out = tmp_path / "clips"

    def run(argv, timeout):
        out.mkdir(parents=True, exist_ok=True)
        (out / "clip-01.mp4").write_bytes(b"\x00" * 128)
        (out / "clip-01.jpg").write_bytes(b"\xff\xd8" * 16)
        return subprocess.CompletedProcess(argv, 0, "done", "")

    monkeypatch.setattr(clipbridge, "clipforge_argv", lambda: ["clipforge"])
    monkeypatch.setattr(clipbridge, "_run", run)
    text, is_error = clipbridge.call_clip_tool(
        "clip_render", {"video_path": str(video), "out_dir": str(out)})
    assert is_error is False
    payload = json.loads(text)
    assert len(payload["clips"]) == 1
    assert payload["clips"][0]["bytes"] == 128
    assert len(payload["files"]) == 2


def test_clip_render_no_output_is_error_not_success(fake, media, tmp_path):
    video, _srt = media
    fake([(0, "all good trust me", "")])
    text, is_error = clipbridge.call_clip_tool(
        "clip_render", {"video_path": str(video),
                        "out_dir": str(tmp_path / "empty")})
    assert is_error is True
    assert "no video file" in text


def test_clip_publish_pack_writes_md_and_json(fake, media, tmp_path):
    _video, srt = media
    out = tmp_path / "pack"
    fake([(0, "# publish\n", ""), (0, '[{"rank": 1}]', "")])
    text, is_error = clipbridge.call_clip_tool(
        "clip_publish_pack", {"transcript_path": str(srt),
                              "out_dir": str(out)})
    assert is_error is False
    assert (out / "publish.md").read_text(encoding="utf-8") == "# publish\n"
    pack = json.loads((out / "publish.json").read_text(encoding="utf-8"))
    assert pack["clips"] == [{"rank": 1}]
    assert json.loads(text)["clips"] == [{"rank": 1}]


def test_clip_batch_reports_packs(fake, tmp_path, monkeypatch):
    src = tmp_path / "in"
    src.mkdir()
    out = tmp_path / "out"

    def run(argv, timeout):
        pack = out / "talk" / "publish.json"
        pack.parent.mkdir(parents=True, exist_ok=True)
        pack.write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "1 done\n", "")

    monkeypatch.setattr(clipbridge, "clipforge_argv", lambda: ["clipforge"])
    monkeypatch.setattr(clipbridge, "_run", run)
    text, is_error = clipbridge.call_clip_tool(
        "clip_batch", {"folder": str(src), "out_dir": str(out)})
    assert is_error is False
    payload = json.loads(text)
    assert payload["exit_code"] == 0
    assert len(payload["publish_packs"]) == 1


def test_clip_batch_total_failure_is_error(fake, tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    fake([(1, "", "ffmpeg missing")])
    text, is_error = clipbridge.call_clip_tool(
        "clip_batch", {"folder": str(src),
                       "out_dir": str(tmp_path / "out")})
    assert is_error is True and "ffmpeg missing" in text
