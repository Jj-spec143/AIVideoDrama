# FFmpeg episode assembly spike

## Scope

This spike provides deterministic assembly of an ordered list of local video clips with an optional soundtrack. It normalizes video dimensions, frame rate, and pixel format, concatenates clips, muxes AAC audio (or generated silence), then validates output streams, dimensions, and duration with `ffprobe`.

The assembler is a manifest-driven, short-lived worker process. It is not yet connected to Temporal, a production queue, object storage, or the episode production API.

## Runtime requirement

Install FFmpeg with `ffmpeg` and `ffprobe` available on `PATH`. The backend test workflow installs the Ubuntu FFmpeg package before running the integration tests.

## Manifest

Paths are local filesystem paths and are resolved from the worker's current working directory.

```json
{
  "clips": [
    "/media/episode-1/shot-001.mp4",
    "/media/episode-1/shot-002.mp4"
  ],
  "audio": "/media/episode-1/dialogue-mix.wav",
  "output": "/exports/episode-1.mp4",
  "width": 1280,
  "height": 720,
  "frame_rate": 30,
  "validation_tolerance_seconds": 0.25
}
```

The `audio` field is optional. If omitted, the output receives a silent stereo track so the output stream contract remains consistent.

## Run

From the `backend/` directory after installing the project:

```bash
python -m app.services.media_assembly /path/to/manifest.json
```

The process exits with status 0 and prints a JSON result after validation. It exits nonzero and writes a clear error to stderr on invalid inputs, FFmpeg failures, or output validation failures.

## Failure and cleanup behavior

- Missing, corrupt, or non-video source clips fail before rendering begins.
- Audio inputs must contain an audio stream.
- A candidate output is written to a temporary workspace; an existing output is not replaced until the candidate passes stream, dimension, and duration validation.
- Successful workspaces are removed after the validated candidate is moved into place.
- Workspaces from failures during rendering or output validation are retained for diagnosis.
- Re-running the same manifest produces a newly validated output at the same destination.

## CI fixtures and limitations

The tests generate short color-bar video clips and a sine-wave audio fixture at runtime with FFmpeg. These are synthetic test assets created by the project, not downloaded third-party footage. Tests cover concatenation, audio muxing, metadata/duration validation, missing and corrupt inputs, repeat execution, cleanup, and the CLI entrypoint.

This is a technical spike, not production media infrastructure. Before production use, add a dedicated worker image with a pinned FFmpeg build, resource/time limits, cancellation and progress reporting, object-storage staging, checksums/provenance, codec/profile configuration, and integration with durable job state.
