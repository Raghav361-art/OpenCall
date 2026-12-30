# Third-Party Notices

OpenCall's own source code is licensed under the **MIT License** (see `LICENSE`).
The runtime dependencies below are distributed under their own licenses:

| Package | Version | License | Notes |
| --- | --- | --- | --- |
| `py-tgcalls` | `3.0.1` | LGPL-3.0-or-later | Telegram calling library (dynamically imported) |
| `ntgcalls` | `3.0.7` | LGPL-3.0-or-later | Native WebRTC core used by `py-tgcalls` |
| `telethon` | `1.46.0` | MIT | Telegram MTProto client |
| `kokoro-onnx` | `0.6.1` | MIT | Local ONNX TTS wrapper |
| `onnxruntime` | `1.32.0` | MIT | CPU inference runtime |
| `aiohttp` | `3.14.5` | Apache-2.0 AND MIT | Async HTTP server & client |
| `numpy` | `2.5.5` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | Audio array processing |
| `soundfile` | `0.14.0` | BSD-3-Clause | WAV file writing |

## Important LGPL Note

`py-tgcalls` and `ntgcalls` are licensed under the **GNU Lesser General Public License v3.0 (or later)**.
If you redistribute OpenCall together with bundled binaries or wheels of these packages, you must
comply with the LGPL-3.0 requirements (including preserving license notices and allowing users to
replace the LGPL-licensed libraries).
