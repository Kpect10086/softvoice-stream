# 来源和许可

本项目是独立的第三方适配器，与上游作者没有隶属关系。

- 适配器的原创代码、脚本与文档采用 [MIT](LICENSE)。原生加载、参考特征处理和流式接口参考或改编自 Asryto 的 [coopanion-soft-voice v0.5.8](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/tree/v0.5.8)。版权归原作者的部分保留其[完整 MIT 声明](LICENSES/coopanion-soft-voice-MIT.txt)。
- [官方 Windows 完整运行包](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/tag/v0.5.8)由用户另行下载。Python、NumPy、音频组件、运行库、DLL 和权重没有打入这个源码包。其版本、版权和许可详见[原包第三方声明](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/blob/v0.5.8/THIRD_PARTY_NOTICES.md)与原包内许可证。
- 底模 [Qwen3-TTS-12Hz-0.6B-Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) 标注 Apache-2.0。上游使用 [Qwen3-TTS-GGUF](https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF) 的精简权重，以及经修改的 [qwentts.cpp](https://github.com/ServeurpersoCom/qwentts.cpp/tree/51512f129a7419567f4b8abfb06801451789b8f1) 和 [ggml](https://github.com/ggml-org/ggml/tree/2eddaf94a8cdbbf1c30017d28313cd661a9da543)，后两者采用 MIT。
- 示例 kitten.ja.mp3 为合成语音成品。参考音色 soft-child-design-2 依上游说明由 Qwen VoiceDesign 生成。本项目不分发参考 WAV、特征或独立音色包。试听仅展示本例结果。适配器的 MIT 许可不改变外部模型、音色或运行环境的授权。

macOS 构建使用的原生源码及补丁保留 [qwentts.cpp MIT 声明](LICENSES/qwentts.cpp-MIT.txt)和 [ggml MIT 声明](LICENSES/ggml-MIT.txt)。构建时从固定版本源码生成动态库，仓库不分发 macOS 运行时或权重。
