from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Literal

import anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from openai import OpenAI
from pydantic import BaseModel, Field

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
STORAGE = Path(os.getenv("STORAGE_DIR", "storage"))
if not STORAGE.is_absolute():
    STORAGE = BASE_DIR / STORAGE
STORAGE.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "500"))
FRAME_SAMPLE_SECONDS = max(2, int(os.getenv("FRAME_SAMPLE_SECONDS", "8")))
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}

app = FastAPI(title="Claude Listening Power", version="0.1.0",
              description="Understand video audio and visuals, then apply safe edits.")
anthropic_client = anthropic.Anthropic() if os.getenv("ANTHROPIC_API_KEY") else None
openai_client = OpenAI() if os.getenv("OPENAI_API_KEY") else None


class InstructionRequest(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)


class EditPlan(BaseModel):
    action: Literal["trim", "resize", "mute", "extract_audio"]
    start_seconds: float | None = Field(default=None, ge=0)
    end_seconds: float | None = Field(default=None, gt=0)
    width: int | None = Field(default=None, ge=144, le=3840)
    height: int | None = Field(default=None, ge=144, le=3840)


def run_ffmpeg(args: list[str]) -> None:
    if not shutil.which("ffmpeg"):
        raise HTTPException(500, "FFmpeg is not installed or is not on PATH.")
    result = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
                            capture_output=True, text=True, timeout=900)
    if result.returncode:
        raise HTTPException(422, f"FFmpeg failed: {result.stderr[-1200:]}")


def video_dir(video_id: str) -> Path:
    if not video_id.isalnum():
        raise HTTPException(400, "Invalid video ID.")
    folder = STORAGE / video_id
    if not folder.exists():
        raise HTTPException(404, "Video not found.")
    return folder


def extract_frames(video_path: Path, folder: Path) -> list[Path]:
    frames_dir = folder / "frames"
    frames_dir.mkdir(exist_ok=True)
    pattern = frames_dir / "frame_%03d.jpg"
    run_ffmpeg(["-i", str(video_path), "-vf",
                f"fps=1/{FRAME_SAMPLE_SECONDS},scale=768:-1",
                "-frames:v", "12", str(pattern)])
    return sorted(frames_dir.glob("frame_*.jpg"))


@app.get("/")
def root():
    return {"name": "Claude Listening Power", "version": "0.1.0", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok", "ffmpeg_available": bool(shutil.which("ffmpeg")),
            "anthropic_configured": bool(anthropic_client),
            "openai_configured": bool(openai_client)}


@app.post("/videos")
async def upload_video(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(415, "Supported formats: MP4, MOV, MKV, WebM, M4V.")
    video_id = uuid.uuid4().hex
    folder = STORAGE / video_id
    folder.mkdir(parents=True)
    destination = folder / f"source{suffix}"
    total = 0
    try:
        with destination.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(413, f"Maximum upload size is {MAX_UPLOAD_MB} MB.")
                out.write(chunk)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return {"video_id": video_id, "filename": file.filename, "bytes": total,
            "next": f"/videos/{video_id}/analyze"}


@app.post("/videos/{video_id}/analyze")
def analyze_video(video_id: str):
    folder = video_dir(video_id)
    sources = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in ALLOWED_EXTENSIONS]
    if not sources:
        raise HTTPException(404, "Source video is missing.")
    if not openai_client or not anthropic_client:
        raise HTTPException(503, "Set OPENAI_API_KEY and ANTHROPIC_API_KEY in .env, then restart.")
    source = sources[0]
    audio = folder / "audio.mp3"
    run_ffmpeg(["-i", str(source), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "64k", str(audio)])
    with audio.open("rb") as f:
        transcript_result = openai_client.audio.transcriptions.create(
            model=os.getenv("OPENAI_TRANSCRIPTION_MODEL", "whisper-1"), file=f)
    transcript = transcript_result.text
    frames = extract_frames(source, folder)
    content: list[dict] = [{"type": "text", "text":
        "Analyze these sampled video frames. Describe the scenes, visible text, objects, and sequence. "
        "Then summarize the video together with this speech transcript. Transcript:\n" + transcript}]
    for frame in frames:
        encoded = base64.b64encode(frame.read_bytes()).decode("ascii")
        content.append({"type": "image", "source": {"type": "base64",
                         "media_type": "image/jpeg", "data": encoded}})
    response = anthropic_client.messages.create(
        model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
        max_tokens=1200, messages=[{"role": "user", "content": content}])
    visual_summary = "".join(block.text for block in response.content if getattr(block, "type", "") == "text")
    (folder / "analysis.json").write_text(json.dumps(
        {"transcript": transcript, "visual_summary": visual_summary}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return {"video_id": video_id, "transcript": transcript,
            "visual_summary": visual_summary, "sampled_frames": len(frames)}


@app.post("/videos/{video_id}/instructions")
def apply_instruction(video_id: str, request: InstructionRequest):
    folder = video_dir(video_id)
    if not anthropic_client:
        raise HTTPException(503, "Set ANTHROPIC_API_KEY in .env.")
    analysis_file = folder / "analysis.json"
    if not analysis_file.exists():
        raise HTTPException(409, "Analyze the video before giving editing instructions.")
    analysis = json.loads(analysis_file.read_text(encoding="utf-8"))
    prompt = f"""Convert the user's video editing request into JSON only.
Supported actions: trim, resize, mute, extract_audio.
Return exactly one object with keys action, start_seconds, end_seconds, width, height.
Use null for unused fields. For trim, start_seconds and end_seconds are required.
For resize, width and height are required. Do not invent unsupported actions.
Transcript: {analysis['transcript'][:6000]}
Visual analysis: {analysis['visual_summary'][:4000]}
User instruction: {request.instruction}"""
    response = anthropic_client.messages.create(
        model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
        max_tokens=300, messages=[{"role": "user", "content": prompt}])
    raw = "".join(block.text for block in response.content if getattr(block, "type", "") == "text")
    try:
        data = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
        plan = EditPlan.model_validate(data)
    except Exception as exc:
        raise HTTPException(422, f"Could not create a valid supported edit plan: {exc}")
    source_list = [p for p in folder.iterdir() if p.is_file() and p.name.startswith("source")]
    if not source_list:
        raise HTTPException(404, "Source video not found.")
    source = source_list[0]
    output = folder / "edited_output.mp4"
    if plan.action == "trim":
        if plan.end_seconds is None or plan.start_seconds is None or plan.end_seconds <= plan.start_seconds:
            raise HTTPException(422, "Trim needs end_seconds greater than start_seconds.")
        run_ffmpeg(["-ss", str(plan.start_seconds), "-i", str(source), "-t",
                    str(plan.end_seconds - plan.start_seconds), "-c:v", "libx264",
                    "-c:a", "aac", str(output)])
    elif plan.action == "resize":
        if not plan.width or not plan.height:
            raise HTTPException(422, "Resize needs width and height.")
        run_ffmpeg(["-i", str(source), "-vf",
                    f"scale={plan.width}:{plan.height}:force_original_aspect_ratio=decrease,"
                    f"pad={plan.width}:{plan.height}:(ow-iw)/2:(oh-ih)/2",
                    "-c:v", "libx264", "-c:a", "aac", str(output)])
    elif plan.action == "mute":
        run_ffmpeg(["-i", str(source), "-c:v", "copy", "-an", str(output)])
    elif plan.action == "extract_audio":
        output = folder / "extracted_audio.mp3"
        run_ffmpeg(["-i", str(source), "-vn", "-b:a", "192k", str(output)])
    return {"video_id": video_id, "plan": plan.model_dump(),
            "output": output.name, "download_url": f"/videos/{video_id}/download"}


@app.get("/videos/{video_id}/download")
def download_output(video_id: str):
    folder = video_dir(video_id)
    candidates = [folder / "edited_output.mp4", folder / "extracted_audio.mp3"]
    output = next((p for p in candidates if p.exists()), None)
    if not output:
        raise HTTPException(404, "No edited output yet. Submit an editing instruction first.")
    return FileResponse(output, filename=output.name)
