# ReelStudio Ultimate

A Windows-first, local-video editing toolkit for creating short-form videos from your own raw footage and an editing reference. ReelStudio combines a Tkinter desktop UI, Python editing logic, FFmpeg, and optional model-assisted decisions through a local OmniRoute gateway.

## Features

- Reference-driven timeline planning, target-duration matching, shot selection and framing.
- Faithful offline editing and optional Auto, Cinematic and Energetic modes.
- Local motion, color and audio analysis; optional subject detection and interpolation.
- Draft previews, master and Instagram exports, job checkpoints and cached analysis.
- Optional gateway authentication checks, free-model routing and provider-reported token usage when available.
- Stdio MCP editor interface for integrations.

Exact reproduction of arbitrary effects, perfect scene matching and model availability are not guaranteed. The project is under active development; validate the export before publishing.

## Quick start (Windows)

Requirements: Python 3.13 with Tkinter, Git, and a full FFmpeg build including ffprobe and libx264 on PATH.

```powershell
git clone https://github.com/namanmehrotra1/ReelStudio-Ultimate.git
cd ReelStudio-Ultimate
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
'Raw','Reference','Edited','Jobs','AnalysisCache','Models','Tools' | ForEach-Object { New-Item -ItemType Directory -Force $_ | Out-Null }
.\.venv\Scripts\python.exe -I -u studio.py
```

Alternatively, after installing dependencies into the active Python environment, use Start-ReelStudio.cmd.

1. Put your own source footage inside Raw/ and your reference video inside Reference/.
2. Open the desktop app; select Faithful to edit without a gateway, or choose another available mode.
3. Preview the edit, then export and inspect the master and Instagram versions in Edited/.

Only use media, music and references you have permission to use. Keep sufficient raw footage for the full reference duration.

## Optional local tools and gateway

- YOLOX ONNX detection: compatible 640x640 model with the expected images input and raw output layout, placed at Models/yolox.onnx.
- YuNet ONNX face detection: compatible OpenCV model at Models/yunet.onnx.
- RIFE interpolation: compatible Windows ncnn Vulkan release (20221029), extracted to Tools/rife-ncnn-vulkan-20221029-windows/. Optical-flow fallback is available for unsupported sources.
- OmniRoute: configure your own local instance at http://127.0.0.1:20128 and a reelstudio-auto combo. Provide the session key in the app, not in source code. Free route discovery uses the local OmniRoute database and depends on configuration; provider quotas and model availability can change.
- Claude CLI integration is optional and requires a separately installed/authenticated CLI. Review provider costs before enabling it.

Model files, binaries, gateway data and credentials are intentionally not distributed. See THIRD_PARTY.md for review notes.

## Architecture

| Module | Responsibility |
| --- | --- |
| studio.py | Desktop UI, gateway checks and workflow coordination |
| editor.py | FFmpeg operations, exports and MCP interface |
| autocut.py, timeline.py | Shot selection and reference timing |
| reference_match.py, adaptive.py, advanced.py | Media and reference analysis |
| tracking.py, subjects.py, interpolation.py | Optional local vision and motion |
| controller.py, workflow.py, creative.py, ranking.py | Editing decisions and checkpoints |

## Development and tests

```powershell
python -m compileall -q .
python test_studio.py
python test_timeline.py
python test_delivery.py
python test_ultimate.py
```

Tests use synthetic media or mocked gateway responses; some render tests can take substantial time. No personal footage is required. Gateway behavior depends on local configuration.

## Security and privacy

Media, analysis caches, export jobs, model weights, tokens and local configuration are excluded from Git. The optional gateway sends analysis/decision inputs to configured model providers; check their privacy and billing policies. Report suspected credential leaks privately to the maintainer. Do not commit real secrets.

## Contributing and licensing

Issues and pull requests are welcome once the repository is published. Use synthetic or openly licensed test fixtures; do not upload personal clips, provider keys or third-party binaries. Project source is licensed under the [MIT License](LICENSE). This license applies only to the original project source, not to separately installed third-party components. Third-party components retain their own licenses.