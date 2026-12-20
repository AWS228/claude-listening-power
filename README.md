# Claude Listening Power

**A Claude Code video-listening and editing workspace — not a separate AI web app.**

Connect this GitHub repository to Claude Code, provide a video file that is accessible in the Claude Code session, and tell Claude what you want done. Claude should listen to the audio, inspect sampled video frames, understand the content, plan edits, and render outputs with local media tools.

## Intended workflow inside Claude Code

1. Open [Claude Code](https://claude.ai/code) and connect this repository: `AWS228/claude-listening-power`.
2. Make the video file available to the Claude Code session/workspace. A repository connection alone does not upload a video; the file must actually be attached or placed in an accessible workspace path.
3. Give a natural-language instruction, e.g. "Listen to this video, identify the three strongest moments, and create three vertical Reels with accurate subtitles."
4. Claude follows `CLAUDE.md`: it prepares the media, reads the transcript, inspects sampled frames, and bases captions and edit decisions on the actual content.
5. Claude renders edits with FFmpeg and saves outputs under `output/` (or a clearly reported output folder).

Use the `/video-edit` custom command in Claude Code for a repeatable workflow. It is defined in `.claude/commands/video-edit.md`.

## Included

- `CLAUDE.md`: instructions requiring audio + visual analysis before edits.
- `scripts/prepare_video.py`: extracts audio, transcribes locally with faster-whisper, creates SRT subtitles, samples frames, and writes a media manifest.
- `scripts/render_reel.py`: renders a selected time range in 9:16, 1:1, 16:9, or original aspect ratio, optionally burning in SRT subtitles.
- `requirements-video.txt`: optional local transcription dependency.

## One-time local setup

Requirements: Python 3.10+, FFmpeg and ffprobe on PATH, and Claude Code access to this repository and the video file.

```bash
python -m pip install -r requirements-video.txt
```

Prepare a video:

```bash
python scripts/prepare_video.py path/to/video.mp4
```

The first faster-whisper run downloads the selected model (default: `small`). This may take time and disk space. Use `--model base` on lower-resource computers or a larger model for potentially better transcription. This preparation step runs locally; no OpenAI or Anthropic API key is needed.

The script creates `<video-name>_claude_analysis/` containing `transcript.txt`, `transcript.srt`, sampled stills in `frames/`, `manifest.json`, and extracted `audio.wav`.

Render a selected vertical clip:

```bash
python scripts/render_reel.py path/to/video.mp4 --start 12.5 --end 42 --output output/reel-1.mp4 --subtitle path/to/transcript.srt --aspect 9:16
```

## Required behaviour

- **Listen first:** do not invent captions, highlights, or edits before transcript and frame inspection.
- **Ground captions:** use the words actually spoken and preserve the original language unless translation is requested.
- **Use visual context:** frame sampling is representative stills, not continuous frame-by-frame understanding.
- **Preserve source:** never overwrite the original video.
- **Verify output:** inspect the rendered file and report its actual path and limitations.
- **No automatic publishing:** do not upload or publish outputs without explicit permission.

## Legacy API prototype

The older `app/` FastAPI service is retained as a legacy experimental API prototype. It calls Anthropic and OpenAI APIs and is **not required** for the Claude Code workflow above. API keys are not required for local preparation and rendering.

## Limitations

Claude Code can only analyse files actually accessible in its current session/workspace. Connecting the repository does not itself attach a video. Transcription quality depends on language, noise, and model size. The frame sampler does not provide full frame-by-frame understanding or automatic subject tracking.
