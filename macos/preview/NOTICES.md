# SoftVoice · Apple Silicon preview

This preview bundles additional runtime components. The source adapter's notices
refer to the source-only distribution. The following list describes the app.

- SoftVoice Stream, its Cocoa launcher and Python glue are provided under the
  repository MIT license. This wrapper disables checksum receipts for read-only
  operation and plays one phrase per worker.
- QingHe 0.5.8 provides the fixed public synthetic reference soft-child-design-2,
  features, manifest, and speech-only Q8 model and codec. See QingHe/LICENSE,
  QingHe/THIRD_PARTY_NOTICES.md and QingHe/licenses/models-APACHE-2.0.txt.
  This is synthetic Qwen VoiceDesign output. No custom voice is required.
- The Qwen3-TTS 0.6B Base weights were quantized and trimmed upstream. The
  app copies the two speech-only files unchanged. See the included manifest
  and the sources linked in THIRD_PARTY_NOTICES.md.
- The native library is built from patched qwentts.cpp and ggml. The MIT notices
  for the native sources and original adapter are in native/. Exact revisions
  are recorded in Resources/.macos/build.json.
- CPython 3.12.13 (python-build-standalone, 20260602, arm64) and NumPy 2.5.5
  are bundled with their notices in Python.txt and NumPy/. Build tools are
  not bundled. Sources and dependency information:
  [CPython](https://github.com/python/cpython/tree/v3.12.13),
  [python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20260602),
  [NumPy](https://github.com/numpy/numpy/tree/v2.5.5).
