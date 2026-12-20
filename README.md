# Claude Listening Power

An audio + visual video understanding and editing assistant. Upload a video, transcribe speech, inspect sampled frames with Claude, describe the changes you want, and generate a safe FFmpeg editing plan.

## Features
- MP4/MOV/MKV/WebM upload with a configurable size limit.
- Audio extraction and multilingual speech-to-text with OpenAI Whisper.
- Sampled-frame visual analysis with Claude vision.
- Natural-language editing instructions converted into a validated JSON plan.
- Safe FFmpeg operations: trim, resize, mute, and extract audio.
- Downloadable edited output.

## Requirements
- Python 3.11+
- FFmpeg installed and available on PATH
- Anthropic API key
- OpenAI API key

## Quick start
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Copy .env.example to .env and add your API keys
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000/docs.

## API workflow
1. `POST /videos` multipart field `file` -> returns `video_id`.
2. `POST /videos/{video_id}/analyze` -> transcript and visual summary.
3. `POST /videos/{video_id}/instructions` JSON `{"instruction":"Trim the first 5 seconds and resize to vertical 9:16"}` -> validates and applies supported edits.
4. `GET /videos/{video_id}/download` -> download the result.

## Safety and limitations
- The model proposes an edit plan; the server validates it against a strict allowlist before running FFmpeg.
- Large files and long videos require appropriate resource limits.
- Initial version does not support arbitrary timeline editing, object removal, generative fill, or perfect lip-sync.
- Visual analysis samples frames at intervals; it is not continuous frame-by-frame understanding.
- Do not upload private videos to third-party APIs without permission.

Keep `.env` private; it is ignored by Git.
