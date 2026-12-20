Work on the video the user has attached or identified. Follow the repository's CLAUDE.md rules.

1. Confirm the input file is accessible in this Claude Code session.
2. Prepare it with `python scripts/prepare_video.py "<input-file>"`. If dependencies are missing, explain how to install requirements-video.txt. Do not fall back to a paid API without permission.
3. Read the transcript and inspect sampled frames. Base every edit decision and caption on the actual audio and visuals.
4. Propose a timestamped edit plan before rendering if the request is ambiguous or involves selecting highlights.
5. Render the requested output(s) with FFmpeg, preserve the source, and save outputs under output/.
6. Verify the output and report its exact path, duration, aspect ratio, and limitations.

User request: $ARGUMENTS
