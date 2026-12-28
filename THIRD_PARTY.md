# Third-party dependencies and license review

This repository is intended to contain project source only. Install dependencies separately and consult their distributions' LICENSE and NOTICE files.

## Direct Python packages

Installed distribution metadata on the development machine reported:

| Package | Installed version | Declared license / status |
| --- | --- | --- |
| NumPy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| opencv-python-headless | 5.1.0.95 | Apache 2.0 (wheel also contains third-party components) |
| SciPy | 1.18.1 | Metadata contains copyright notice; review the package LICENSE before redistribution |
| librosa | 1.1.0 | ISC |
| ONNX Runtime | 1.32.0 | MIT |
| PySceneDetect (scenedetect) | Not installed at review | Verify its release license; required by the deep analysis path |

Python/Tkinter, FFmpeg/ffprobe, and their bundled components have separate terms. The installed FFmpeg full build has GPL and version3 enabled. Do not redistribute it as part of this project without satisfying its applicable license obligations.

## Unbundled optional components

- YOLOX and YuNet ONNX model weights: exact artifact provenance and redistribution rights not established.
- RIFE ncnn Vulkan distribution: exact release contents and notices not audited.
- OmniRoute, provider models and Claude CLI: independently installed services/tools; their licenses and service terms apply.

No copy of these components, model weights, reference content or binary packages is included. Review transitive dependencies and any future packaged distribution separately. This is a preliminary inventory, not a legal opinion, and does not certify all redistribution rights.