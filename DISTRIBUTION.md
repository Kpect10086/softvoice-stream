# Windows 发行组件和许可证

本项目是独立适配器。启动器、原创适配代码采用 [MIT](LICENSE)。扩展的第三方声明见 [extension/THIRD_PARTY_NOTICES.md](extension/THIRD_PARTY_NOTICES.md)。本页说明 Windows 安装 ZIP 额外包含的文件。第三方组件按各自许可证分发。

完整包原样收录 [Asryto 的轻核语音 Windows v0.5.8](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/tag/v0.5.8) 运行包。保留 runtime 目录下的 LICENSE、THIRD_PARTY_NOTICES.md、licenses 及各组件原有声明，包括 Python、NumPy、音频库、原生引擎及内置合成参考音色。轻量包由使用者选择或下载原始运行包。无需运行 runtime 内的上游桌宠安装器。

权重来自 [Qwen3-TTS-12Hz-0.6B-Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) 和 [Serveurperso 的 Q8 GGUF](https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF/tree/b7ee2e8c7459c3bea99da23e3d178125a7d1713c)。模型采用 Apache License 2.0，完整许可文本在完整包 runtime/licenses/models-APACHE-2.0.txt。原始模型由上游转换、量化，轻核维护者裁剪了合成权重中的分析模块，文件哈希及来源见 runtime/portable-manifest.json。完整包额外将原 GGUF 的两个头部和三个缺失权重区间分别保存为 encoders/part0.bin 至 part4.bin，未改动这些区间中的权重数值。重组后逐文件校验原始 SHA-256。扩展与启动器的 MIT 许可不改变模型许可。

未包含 Cortico 主程序、用户账号、私人音色、聊天数据或专用 CUDA 构建。

## Apple Silicon 预览版

[试听应用](macos/preview/README.md)的组件与 Windows 包不同，许可证随应用存放在 Contents/Resources/Licenses。详细清单见 [NOTICES](macos/preview/NOTICES.md)。兼容版对解码图做设备能力检查，保留上游模型和参考音色。仅可选编译套件包含额外的构建工具，未将其放入试听应用。

- [CMake 4.5.1](https://pypi.org/project/cmake/4.5.1/) 包含程序、模块和模板，声明见 Sources/tools/share/cmake-4.5/Licenses 和 Sources/tools/notices/cmake-4.5.1。
- [Ninja 1.13.2](https://pypi.org/project/ninja/1.13.2/) 的声明见 Sources/tools/notices/ninja-1.13.2。
- 经过补丁处理的 qwentts.cpp 与 ggml 分别保留 Sources/qwen/LICENSE 和 Sources/qwen/ggml/LICENSE。套件自带的运行环境及模型声明位于 Sources/base/Resources/Licenses。
