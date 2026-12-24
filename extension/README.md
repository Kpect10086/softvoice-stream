# 轻语流 · SoftVoice Stream

在 Windows 上让桌宠开口说中、英、日语。语音在本机生成，桌宠说长句时可以边合成边播放。启用后常驻模型，复用音色特征，空闲时保持就绪。

**[听 17.87 秒的日语小猫故事](https://raw.githubusercontent.com/Kpect10086/softvoice-stream/main/examples/kitten.ja.mp3)**　·　[在线播放器和技术文章](https://kpect10086.github.io/posts/softvoice-stream-latency/)　·　[引擎源码和复现实验](https://github.com/Kpect10086/softvoice-stream)

第 16 秒的「ふふっ、かわいいでしょ」由同一次合成生成。示例按四句编排，句间停顿另设。这段录音保留了旧版的种子 21。

**0.1.1 的语气变化**　中文、英语和日语都使用采样种子 56，自动识别和手动指定语言都生效。音色和语速设置保持原样。种子会影响停顿、轻笑和句尾走向，实际效果也取决于文字和推理环境。升级后重新挂载扩展或重启宿主即可启用，无需重新下载模型。

## 其他平台（0.2.1 文档补充）

主项目已合并两个独立运行入口：

- [Linux x86-64 CLI / 回环 HTTP（实验性，CPU / Vulkan）](https://github.com/Kpect10086/softvoice-stream/blob/main/linux/README.md)
- [Apple Silicon Mac 离线试听与本机编译（预览版）](https://github.com/Kpect10086/softvoice-stream/blob/main/macos/preview/README.md)，以及 [Mac 源码安装指南](https://github.com/Kpect10086/softvoice-stream/blob/main/macos/README.md)。试听包的正式签名、公证及实体 Mac 复测仍待完成。

**本 npm Cortico 扩展仍只支持 Windows x64。** 上述独立入口不是扩展在其他平台上的适配。0.2.1 仅更新说明，不修改扩展的运行代码、配置、音色或模型。

## 导入自己的音色（0.2.0）

已有轻核 0.5.8 运行包就能用。保留内置音色时无需下载、无需改动配置。自定义音色沿用种子 56，支持中英日合成。种子只控制采样，同一句话换个音色仍会有不同的语气。

1. 准备一段自己录制或获准使用的中文单人人声，建议 5–10 秒，支持 3–15 秒。选完整、清晰、没有音乐和重叠人声的句子。导出 **24 kHz、单声道、PCM16 WAV**。
2. 在轻语流设置的 **自定义音色文件** 填入本机绝对路径，例如 `D:\Voices\demo.wav`。在 **参考录音的逐字稿** 填入录音原话，包括语气词。已有[轻核 ZIP 音色包](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/blob/main/docs/VOICE_PACKS.md) 时直接填 ZIP 路径，逐字稿使用包内的版本。
3. 新录音首次使用时勾选 **允许为未缓存的音色下载编码器片段**。保存后重新挂载扩展或重启宿主。等待就绪，先用一句短句试听。新音色生成后可关闭下载许可。
4. **恢复内置音色** 时清空自定义音色文件并重新挂载。指定的文件出错时扩展会提示失败，避免误用其他声音。更换音色会重建进程和整句缓存。

### 首次导入与离线使用

上游[精简模型](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/blob/main/docs/SPEECH_ONLY.md)缺少录音分析权重。本扩展向 [Hugging Face 固定版本](https://huggingface.co/Serveurperso/Qwen3-TTS-GGUF/tree/b7ee2e8c7459c3bea99da23e3d178125a7d1713c) 请求 5 个片段，合计约 114 MiB。仅下载模型数据，不上传参考音频、逐字稿或特征。需要支持 HTTPS 分段下载的网络、至少 4 GiB 可用内存及缓存盘约 1.6 GiB 临时空间。重组后的两个完整模型通过原始 SHA-256 校验后用于提取，正常结束或报错时自动清理临时文件。合成仍使用原有的精简模型。

音频和文本共同决定缓存键。默认目录为 `%LOCALAPPDATA%\SoftVoice-Stream\voices`，其中的 **.svvoice 包含音色特征和逐字稿，请按私人录音保管**。相同输入会复用已有文件。也可把 .svvoice 移到本机其他目录，直接填入设置，离线使用。要删除音色，请先切换到内置音色，再移除对应的缓存和自留副本。请只使用可信来源的文件。

网络慢或宿主限制启动时间时，可在扩展安装目录用 PowerShell 单独准备。替换路径和逐字稿，完成后将输出的 .svvoice 路径填入设置。ZIP 可省略 `--text`。

```powershell
& 'D:\SoftVoice\runtime\python\python.exe' -I -B -X utf8 .\src\import_voice.py --input 'D:\Voices\demo.wav' --text '这里填录音中实际说出的原话。' --directory 'D:\Voices' --download
```

## 实测表现（内置音色）

RTX 4060 8 GB，Windows，轻核 0.5.8，Qwen3-TTS 0.6B Q8，Vulkan，fast 模式。以下为原版引擎（种子 21）的历史基准，来自本机流式接口和 VTuber 客户端，未计入桌宠获取台词、聊天模型、声卡和扬声器耗时。

| 测试 | 实测结果 |
| --- | --- |
| 71 条未命中整句缓存的新请求 | 预计起音中位数 **83 ms**，95 分位 **128 ms** |
| 36 句中英日台词，各跑两轮，双方均关闭整句缓存 | 预计起音中位数从 210 ms 降到 **84 ms**，缩短约 60% |
| 23 次相同台词命中内存缓存 | 预计起音中位数 19 ms |
| 生成 9.82 秒中文长句的一次测量 | 预计 79 ms 起音，1.72 秒生成完 |
| 语音进程显存 | 两轮采样峰值约 1.07 和 1.28 GiB |

预计起音按首包收到的时间加上到首个约 1% 满幅样本的音频时长计算。数据来自热机。首次启用需要检查文件、加载模型和预热。驱动、显卡占用和文本都会影响速度。详见[测量方法与限制](https://kpect10086.github.io/posts/softvoice-stream-latency/)。

## 安装

需要 Windows 10/11 x64、Vulkan 驱动、Node.js 22 或更新版和支持 World API 6 的 Cortico 宿主。模型另装，预留约 4 GB 磁盘空间。已安装**轻核语音 0.5.8 Windows 完整运行包**可以直接复用。

1. 在 Cortico 或兼容桌宠的扩展市场选择手动安装，输入 `cortico-world-softvoice-stream`，安装后重启宿主。
2. 尚未安装模型时，下载 [Asryto 的轻核 0.5.8 完整 ZIP](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/download/v0.5.8/coopanion-local-voice-0.5.8-windows-x64.zip)，解压到可信的本地目录。也可使用 [SoftVoice Stream 的 Setup.cmd](https://github.com/Kpect10086/softvoice-stream/releases/tag/v0.1.0-rc.1) 下载并校验。请保留整个目录。
3. 在轻语流设置里填入含有 `portable-manifest.json`、`python`、`models` 的运行目录，例如 `D:\SoftVoice\runtime`。也可在启动宿主前设置环境变量 `SOFTVOICE_RUNTIME`。多显卡时按引擎的 Vulkan 设备编号选择显卡，默认 0。
4. 保存后启用 World。**自动朗读默认开启**，请关闭其他扩展同时朗读同一条桌宠发言的功能。修改目录、显卡或自动朗读开关后重新挂载 World，音量和整句缓存支持热改。

## 两种用法

- **桌宠朗读**　需要兼容的桌宠提供 `pet_say` 和当前进程的 Cortico 工具记录。成功的发言经动作标记过滤后流式输出至系统默认音频设备，默认音量 65%。普通聊天文本不会自动播放。队列最多等待 3 条。暂停时清空待播放内容。
- **生成附件**　使用 `softvoice_stream_synthesize` 工具，提供 `text` 以及可选的 `language`（`auto`、`zh`、`en`、`ja`），返回 24 kHz 单声道 PCM16 WAV 的宿主文件句柄。工具本身不外放，也不发送到聊天平台。不使用桌宠也可单独使用。

每次最多 300 个字符，超过 60 字符会优先按句末、标点和空格拆分后依次合成。建议在长句中保留自然标点。英文单词请勿超过 60 个字符。没有语音内容、时长过长或设备不可用时会报告失败或跳过。

## 运行与隐私

安装时没有下载脚本。启用后通过单独的本机 Python 工作进程加载固定参考特征，使用标准输入输出通信，无需 API 密钥。模型在启用期间常驻，手动停用 World 或退出宿主可释放资源。整句缓存只存在内存里，最大 8 MiB。关闭缓存后下一次请求会清空它。桌宠朗读开启时只跟踪本次运行新追加的工具记录，仅读出成功的 `pet_say`。语音附件由宿主按自身规则保存。

本扩展为独立适配，采用 MIT 许可。感谢 [Asryto 的轻核语音](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/tag/v0.5.8)。模型、参考音色和原运行环境按各自许可另行取得。本包使用 Vulkan，未包含 CUDA 试验构建。参见 [第三方许可](THIRD_PARTY_NOTICES.md)。

