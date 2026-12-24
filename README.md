# SoftVoice Stream

[Linux x86-64 命令行与 HTTP（Vulkan / CPU，实验性）](linux/README.md) · [Linux 实测](results/linux-x86_64.md) · Cortico 扩展尚未适配 Linux。

[Mac 离线试听包指南（预览版）](macos/preview/README.md) · [Apple Silicon Mac 源码安装与试听（Metal、Core Audio）](macos/README.md) · [M4 测试报告](results/apple-silicon-m4.md)

**[下载 Windows x64 完整安装包（含模型，支持离线导入音色）](https://github.com/Kpect10086/softvoice-stream/releases/latest/download/SoftVoice-Stream-Windows-x64-Full.zip)**　·　[轻量包](https://github.com/Kpect10086/softvoice-stream/releases/latest/download/SoftVoice-Stream-Windows-x64-Lite.zip)　·　[安装和导入指南](INSTALL.md)

完整解压，双击 **Start.cmd**，按 **1** 试听，按 **2** 导入 WAV、轻核 ZIP 或 .svvoice。完整包内置轻核 0.5.8 运行环境、Q8 权重与音色编码器片段。中英日合成使用种子 56。使用 Windows 10/11 x64，显卡需要支持 Vulkan。模型与第三方软件许可见[发行说明](DISTRIBUTION.md)。

**[▶ 先听 17.87 秒的日语小猫故事](https://raw.githubusercontent.com/Kpect10086/softvoice-stream/main/examples/kitten.ja.mp3)**　·　[原始日语台词与复现参数](examples/kitten.ja.json)

[安装轻语流扩展（npm）](https://www.npmjs.com/package/cortico-world-softvoice-stream)　·　[在博客中播放并阅读实验全文](https://kpect10086.github.io/posts/softvoice-stream-latency/)　·　[下载 Windows 源码与启动器](https://github.com/Kpect10086/softvoice-stream/releases/download/v0.1.0-rc.1/softvoice-stream-0.1.0-rc.1.zip)

> 小猫跟着我走。我一停，它也停。我试着退了一步，你猜怎么着？它也退了一步。

留意第 **16 秒**的「ふふっ、かわいいでしょ」。笑声和后半句由同一次合成生成。四句之间留了停顿，句内没有剪字，没有插入笑声音效，也没有加快语速。

这是为 Windows 本地对话制作的轻核语音非官方适配器，基于 [Asryto 的轻核语音 0.5.8](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/tag/v0.5.8)。用相同的模型，可以预览中、英、日语，也能把音频边生成边交给本机应用。

**示例用的是默认 fast 配置。** 底模为 Qwen3-TTS-12Hz-0.6B-Base 的 Q8 版本，沿用上游 soft-child-design-2 合成音色与完整参考条件（full-ICL）。正文和语气都由同一引擎生成，使用日语语言标记、种子 21、温度 0.81 和 0.68。对照选项 `--baseline` 同样固定这组采样参数，只恢复 55 帧参考并关闭 Flash Attention。它和轻核原包出厂设置有区别。

## 实际要等多久

在一张 RTX 4060 8 GB 上，把 36 句中、英、日台词各跑两遍。**新台词预计起音的中位数从 210 毫秒降到 84 毫秒，缩短约 60%。** 两边都关了整句缓存。每组 72 次合成，第二轮对调先后顺序。

| 同一套适配器，只有两项设置不同 | 基线 | 加速版 |
|---|---:|---:|
| 客户端拿到第一块音频，中位数 | 131 ms | **71 ms** |
| 预计听到第一声，中位数 | 210 ms | **84 ms** |
| 预计第一声，95 分位 | 289 ms | **103 ms** |
| 预计在 0.1 秒内开口 | 0 / 72 | **66 / 72** |
| 生成 1 秒语音平均要算多久 | 216 ms | **188 ms** |

基线沿用原参考长度并关闭 Flash Attention。加速版打开 Flash Attention，在固定参考编码最后的安静部分补 8 帧，让模型更早起音。两组都用同一套起播缓冲。这里比较两项改动的合并效果，不能据此分别判断每一项的贡献。两组可能产生不同的语调和时长。

单独加载加速版重新测了 36 句，预计起音中位数 **84.7 ms**。原句立即重复命中内存缓存为 **20.5 ms**。本轮加载与预热约 1.47 秒。新目录首次校验模型时，另一次加载约 4.19 秒，预热约 0.29 秒。

[逐请求原始数据](results/rtx4060-paired.json) · [单实例复测](results/rtx4060-single.json) · [统计方法](results/README.md)

## 日常使用

以下是开发阶段在一张 RTX 4060 8 GB 上的实测。完整句子提交到本机，模型已加载，按实际收包时间推算开始发声的时刻。不同机器和显卡负载会影响结果。

| 你关心的问题 | 这台机器上的结果 |
|---|---|
| 说一句从没生成过的话要等多久？ | 71 条新请求的中位数为 **83 毫秒**，约 0.08 秒。95 分位为 128 毫秒，最慢 207 毫秒。 |
| 长句要全部合成才出声吗？ | 小猫长句生成了 9.82 秒音频，约 79 毫秒开始出声，1.72 秒生成完。 |
| 占多少显存？ | 单进程两轮采样峰值约 1.07 和 1.28 GiB，另需给系统和其他软件留余量。 |
| 第二次说同一句呢？ | 23 次整句命中的中位数为 19 毫秒，单独统计。 |
| 刚打开呢？ | 其中一轮模型加载约 1.63 秒，预热约 0.30 秒。 |

“预计起音”取第一包到达时间加上音频中首个绝对幅度超过约 1% 满幅的样本偏移。它不含聊天模型、声卡或扬声器延迟。这组 94 次请求按到达时间推算没有缓冲耗尽，实际机器在高负载下仍可能出现断续。

## Cortico

[轻语流 · SoftVoice Stream 0.2.0](https://www.npmjs.com/package/cortico-world-softvoice-stream/v/0.2.0) 支持自定义音色、World API 6、Windows x64、Node.js 22 及以上版本，使用 Vulkan。[从 npm 官方仓库直接获取扩展](https://registry.npmjs.org/cortico-world-softvoice-stream/-/cortico-world-softvoice-stream-0.2.0.tgz) · [扩展源码和设置](extension/README.md)

1. 解压 Windows 安装包后，在扩展市场选择「手动安装 → 从本机目录安装」，选择 `extension` 文件夹。也可以选择 npm 来源，填入 `cortico-world-softvoice-stream`。两种方式选一种，安装后重启宿主。
2. 已有[轻核语音 0.5.8 完整运行包](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/tag/v0.5.8)可以直接复用。首次使用可按下方前两步运行 `Setup.cmd`。在轻语流设置中填入含 `portable-manifest.json` 的目录，通常是解压位置里的 `runtime`。
3. 启用后模型常驻，默认流式朗读桌宠成功调用的 `pet_say`。若原版也在自动朗读，请只保留一个朗读入口。需要静音导出时，用 `softvoice_stream_synthesize` 生成 24 kHz WAV 附件。

扩展在宿主内启动独立工作进程，无需另开 `Run.cmd --serve`。上面的起音数据测自引擎和流式客户端，桌宠读取台词及声卡播放还会增加等待时间。

## 三步试听

1. 在 Windows 10/11 x64 上解压[发行包](https://github.com/Kpect10086/softvoice-stream/releases/tag/v0.1.0-rc.1)。建议使用全英文目录，预留 4 GB 磁盘空间，需要支持 Vulkan 的显卡及驱动。
2. 双击 **Setup.cmd**，确认后从上游下载约 1.09 GiB 的原版完整包并校验。已有官方 0.5.8 完整 ZIP 时，直接将它拖到 Setup.cmd 上。不需要另装 Python、桌宠或 Bot。
3. 双击 **Demo.cmd**，多张显卡时选择编号。在 output 文件夹打开生成的 WAV。双击 **Run.cmd** 可以连续输入自己的台词，每句最多 60 个字符，空行退出。只保存音频，不自动外放。

如果 GitHub 下载较慢，可手动下载[指定版本的完整 ZIP](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/download/v0.5.8/coopanion-local-voice-0.5.8-windows-x64.zip)。安装器遇到已有 runtime 会停止，避免覆盖。已有原版运行目录的用户也可设置环境变量 SOFTVOICE_RUNTIME 指向包含 portable-manifest.json 的目录，跳过安装。

## 常用命令

```powershell
.\Run.cmd --devices
.\Run.cmd --device 0 --lang ja --text "ねえ、ちょっと聞いて。"
.\Run.cmd --bench
.\Run.cmd --test
.\Run.cmd --serve
```

- 默认模式会根据显卡最近生成下一块音频的速度留出起播缓冲。开口以后连续转交原样本。显卡繁忙时可试 `--stable`，愿意多等一会儿换取更多余量。
- `--bench` 用[公开测试句](examples/prompts.json)测本机 HTTP 流，输出 JSON。加 `--no-cache` 关闭整句缓存。`--compare` 会同时加载两个引擎上下文做配对实验，占用更多显存。
- `--serve` 仅监听 127.0.0.1，Ctrl+C 退出。不自动接管现有软件。仅供本机可信应用使用，不能直接代理到公网。
- 内存缓存上限 8 MiB，退出清空。HTTP 服务不保存台词文件。命令行保存的 WAV 与基准 JSON 会保留在 output。
- 自动语种识别按文字推断。日语纯汉字、混合语言请显式指定语种。遇到重复或过长生成请改写台词。流已发出后无法撤回早期样本，接收方需要识别中断。

## 本机接口

向 `http://127.0.0.1:18029/v1/audio/speech` 提交 JSON，Content-Type 设为 application/json。

```json
{"input":"雨、もう止んだかな？","language":"ja","stream":true,"response_format":"pcm"}
```

响应是 24 kHz、单声道、小端 16 位有符号 PCM。获取完整 WAV 时设置 stream 为 false、response_format 为 wav。language 可选 zh、en、ja 或 auto。GET /health 检查状态。一次只合成一个请求，忙时返回 429。

## 许可和边界

本适配器采用 [MIT](LICENSE)，保留[原作者声明与依赖说明](THIRD_PARTY_NOTICES.md)。仓库包含示例成品、台词和源码，模型、参考音色、特征和引擎另从上游取得。同一份日语示例已在开发机复现到逐采样点一致，其他 GPU 与驱动可能存在差异。
