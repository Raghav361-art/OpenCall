# Third-Party Notices

OpenCall's own source code is licensed under the **MIT License** (see `LICENSE`).
The runtime dependencies below are distributed under their own licenses:

| Package | Version | License | Notes |
| --- | --- | --- | --- |
| `py-tgcalls` | `3.0.1` | LGPL-3.0-or-later | Telegram calling library (dynamically imported) |
| `ntgcalls` | `3.0.7` | LGPL-3.0-or-later | Native WebRTC core used by `py-tgcalls` |
| `telethon` | `1.46.0` | MIT | Telegram MTProto client |
| `kokoro-onnx` | `0.6.1` | MIT | Local ONNX TTS wrapper |
| `phonemizer` | `3.6.0` | GPL-3.0-or-later | Transitive dep of `kokoro-onnx` (calls eSpeak NG) |
| `espeakng-loader` | `0.2.4` | GPL-3.0 (bundles `libespeak-ng.dylib` 1.52.0) | Transitive dep of `kokoro-onnx`; loaded at runtime |
| `onnxruntime` | `1.32.0` | MIT | CPU inference runtime |
| `aiohttp` | `3.14.5` | Apache-2.0 AND MIT | Async HTTP server & client |
| `numpy` | `2.5.5` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | Audio array processing |
| `soundfile` | `0.14.0` | BSD-3-Clause | WAV file writing |

## Important LGPL Note

`py-tgcalls` and `ntgcalls` are licensed under the **GNU Lesser General Public License v3.0 (or later)**.
If you redistribute OpenCall together with bundled binaries or wheels of these packages, you must
comply with the LGPL-3.0 requirements (including preserving license notices and allowing users to
replace the LGPL-licensed libraries).

## Important GPL-3.0 Note (`phonemizer` / `libespeak-ng.dylib`)

`kokoro-onnx` (MIT) pulls in **`phonemizer` (`3.6.0`, GPL-3.0-or-later)** and **`espeakng-loader`
(`0.2.4`, which loads `libespeak-ng.dylib` 1.52.0, GPL-3.0)** at runtime inside the call worker
process. This does **not** restrict personal/local use, and OpenCall's own source code remains MIT.
However, if you **redistribute a bundled `.app` / binary** that includes `phonemizer` and
`libespeak-ng.dylib` in the same process, the combined distributed work is subject to GPL-3.0
copyleft obligations (you must license the combined distribution under GPL-3.0 and provide
corresponding source code). See your project decisions before shipping any bundled release.
