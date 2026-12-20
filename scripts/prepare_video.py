#!/usr/bin/env python3
"""Prepare a video for Claude Code analysis using local FFmpeg + faster-whisper."""
from __future__ import annotations
import argparse
import json
import shutil
import subprocess
from pathlib import Path


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=True, capture_output=True, text=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--model", default="small", help="tiny, base, small, medium, large-v3")
    parser.add_argument("--language", default=None, help="Optional language hint, e.g. ur, en, ar")
    parser.add_argument("--interval", type=int, default=8)
    parser.add_argument("--max-frames", type=int, default=24)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()
    source = args.video.expanduser().resolve()
    if not source.is_file():
        parser.error(f"Video file not found: {source}")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        parser.error("FFmpeg and ffprobe are required and must be available on PATH.")
    out_dir = (args.output_dir or source.parent / f"{source.stem}_claude_analysis").resolve()
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    audio_path = out_dir / "audio.wav"
    metadata = json.loads(run(["ffprobe", "-v", "error", "-show_format", "-show_streams",
                               "-of", "json", str(source)]).stdout)
    run(["ffmpeg", "-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", str(audio_path)])
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        parser.error("Install local transcription dependencies: pip install -r requirements-video.txt")
    model = WhisperModel(args.model, device="auto", compute_type="int8")
    segments, info = model.transcribe(str(audio_path), language=args.language,
                                      vad_filter=True, beam_size=5)
    transcript_lines: list[str] = []
    srt_lines: list[str] = []

    def stamp(seconds: float) -> str:
        ms = int(round(seconds * 1000))
        hours, ms = divmod(ms, 3_600_000)
        minutes, ms = divmod(ms, 60_000)
        secs, ms = divmod(ms, 1000)
        return f"{hours:02}:{minutes:02}:{secs:02},{ms:03}"

    for index, segment in enumerate(segments, start=1):
        text = segment.text.strip()
        transcript_lines.append(f"[{segment.start:.2f}s - {segment.end:.2f}s] {text}")
        srt_lines.extend([str(index), f"{stamp(segment.start)} --> {stamp(segment.end)}", text, ""])
    duration = float(metadata.get("format", {}).get("duration", 0) or 0)
    interval = max(2, args.interval)
    timestamps = list(range(0, max(1, int(duration)), interval))[:max(1, args.max_frames)]
    for index, second in enumerate(timestamps, start=1):
        frame = frames_dir / f"frame_{index:03}.jpg"
        run(["ffmpeg", "-y", "-ss", str(second), "-i", str(source), "-frames:v", "1",
             "-vf", "scale=960:-1", "-q:v", "3", str(frame)])
    (out_dir / "transcript.txt").write_text("\n".join(transcript_lines), encoding="utf-8")
    (out_dir / "transcript.srt").write_text("\n".join(srt_lines), encoding="utf-8")
    manifest = {
        "source": str(source), "duration_seconds": duration,
        "detected_language": getattr(info, "language", None),
        "language_probability": getattr(info, "language_probability", None),
        "model": args.model, "sample_interval_seconds": interval,
        "frames": [str(p) for p in sorted(frames_dir.glob("*.jpg"))],
        "transcript": str(out_dir / "transcript.txt"),
        "subtitles": str(out_dir / "transcript.srt"), "metadata": metadata,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"analysis_dir": str(out_dir), "transcript": manifest["transcript"],
                      "subtitles": manifest["subtitles"], "frames": len(manifest["frames"]),
                      "detected_language": manifest["detected_language"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
