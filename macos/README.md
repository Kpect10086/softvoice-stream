# 在 Apple Silicon 上运行 SoftVoice Stream

从源码构建，使用 Mac 默认 Metal 设备。入口是仓库根目录的 Python 命令行和本机 HTTP 接口。支持中、英、日文、流式 PCM、WAV 导出和可选的 Core Audio 播放。沿用命令行的默认参考特征、种子 21 和 24 kHz 单声道 PCM16。Windows 启动器、扩展、音色导入和 Intel Mac 不在此适配范围。

[M4 整机报告](../results/apple-silicon-m4.md) · [逐句测量](../results/apple-silicon-m4.csv) · [第三方许可](../THIRD_PARTY_NOTICES.md)

只想输入一句话听声音，可以看[离线试听与本机编译](preview/README.md)。0.3 试听包无需另装开发工具。在测试虚拟机里，下载后首次双击被系统拦截。仅为该应用确认「仍要打开」并通过管理员验证后，CPU 兼容模式可断网播放。详见[验收结果](../results/macos-preview.md)。

## 安装

从包含本补丁的分支或源码包开始，进入能看到 `macos/` 和 `run.py` 的目录。下面的步骤只在仓库内创建虚拟环境、构建目录和输出文件。Python、Git 和编译器可能使用各自的缓存。

准备原生 arm64 Python 3.11 或更新版（实测 3.12）、Git、Xcode Command Line Tools 和可用的 Metal 设备。先下载 Asryto 的[轻核语音 0.5.8 原包](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/download/v0.5.8/coopanion-local-voice-0.5.8-windows-x64.zip)，保留 ZIP 原文件。构建脚本校验 SHA-256，仅从中提取清单、公开参考特征和两份 Q8 权重，不运行 Windows 程序。

在仓库根目录执行以下命令。按实际下载位置调整最后一个参数。

```bash
python3 -c 'import platform, sys; print(platform.machine(), sys.version)'
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r macos/requirements.txt
python macos/setup.py "$HOME/Downloads/coopanion-local-voice-0.5.8-windows-x64.zip"
./macos/run.sh --devices
./macos/run.sh --test
```

第一行应显示 `arm64`。安装成功后，最后两条命令应列出 `MTL0 (Metal)` 并以 `OK` 结束。安装时需要访问 GitHub，构建脚本以固定提交拉取[轻核语音](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/tree/74dc93ab7fb614b719f9da5ed2d2beec61fbc2f0)、[qwentts.cpp](https://github.com/ServeurpersoCom/qwentts.cpp/tree/51512f129a7419567f4b8abfb06801451789b8f1) 和 [ggml](https://github.com/ggml-org/ggml/tree/2eddaf94a8cdbbf1c30017d28313cd661a9da543)。五份轻核补丁的顺序和 ZIP 摘要见 [setup.py](setup.py)。脚本在临时目录构建嵌入 Metal 内核的动态库与 Core Audio 输出模块，成功后将运行时装入仓库内的 `.macos/`。本机生成的 `build.json` 记录源码版本和两个动态库的校验值，用于发现文件意外改变。它不能认证第三方发来的构建产物。

再次打开终端时先进入仓库并执行 `source .venv/bin/activate`。安装完成后合成可以离线运行。若要重建，先关闭进程并将 `.macos/` 移到仓库外备份。构建脚本不会覆盖现有安装。无需后台服务或修改系统输出设备。

如果第一行显示 `x86_64`，先换用原生终端和 arm64 Python，再创建虚拟环境。找不到 clang 或 Git 时，运行 `xcode-select --install` 后等工具安装完成。ZIP 校验失败时核对文件版本和完整性，不要关闭校验。已存在 `.macos/` 时脚本会停止，请保留原件，另建目录验证新版。

## 试听和调用

```bash
./macos/run.sh --text "今天风很轻，去散步吧。"
./macos/run.sh --silent-play --text "先做一次静音检查。"
./macos/run.sh --play
./macos/run.sh --stable --serve
```

- 第一条只在 `output/` 写 WAV。每次 `--text` 都重新加载模型。交互模式和 HTTP 服务预热后可连续使用。
- 直接播放的两个选项均自动启用 `--stable` 的起播缓冲。HTTP 服务和基准沿用原有默认策略，按需指定 `--stable`。
- `--silent-play` 让系统输出回调正常消费音频，送到设备的采样全部置零。它也会写 WAV。欠载时返回失败，适合先检查本机。不会修改系统音量。
- `--play` 从当前默认输出实际播放，逐句输入，每句最多 60 字符，空行退出。单句持有最多 30 秒 PCM，回调不分配内存、不等待 Python。播放结束会报告欠载次数和缺失毫秒数。应用内的预计起音没有计入设备或蓝牙延迟。
- `--serve` 仅监听本机 `127.0.0.1:18029`，由客户端负责播放。沿用[原有 API](../README.md)，请勿代理到公网。按 Ctrl+C 退出。需要禁用整句缓存时加 `--no-cache`。

示例客户端在另一终端进入同一目录后请求裸 PCM，按小端、有符号 16 位、单声道、24 kHz 读取。

```bash
mkdir -p output
curl --fail --silent --show-error http://127.0.0.1:18029/v1/audio/speech \
  -H 'Content-Type: application/json' \
  -d '{"input":"你好，今天过得怎么样？","language":"zh","stream":true,"response_format":"pcm"}' \
  -o output/example.pcm
```

## 复测

```bash
./macos/run.sh --stable --bench --no-cache
```

仓库的基准使用公开台词和回环 HTTP。预计起音按第一块到达时间加上第一个绝对幅度超过 327 的 PCM16 采样位置计算。欠载模拟假设收到首包立即播放。实际声卡、蓝牙、系统混音器、模型加载及生成待朗读文本的时间均另计。请分别报告首次启动和预热后的请求。

权重、参考条件和外部代码的许可见[第三方说明](../THIRD_PARTY_NOTICES.md)。不要把安装目录、权重或本机生成的音频加入提交。

## 可选 Metal 优化

```bash
SOFTVOICE_METAL_FAST=1 ./macos/run.sh --play
python -B macos/validate.py --count 3
python -B macos/validate.py
```

默认使用普通 Metal 路径。只在当前进程设置 `SOFTVOICE_METAL_FAST=1` 可试用以下优化。去掉环境变量即可恢复，无需重编译。这个开关独立于原有的 `--baseline` 和 `--stable`。

- CodePredictor 单列推理把 Q/K/V、门投影与上投影分别拼接，减少矩阵运算的提交次数。加载时沿行方向组织原有 Q8 数据，预填充仍可读单独的视图。
- 对满足布局和对齐条件的 CodePredictor Q8 矩阵使用四行 Metal 核。对较短的注意力窗口减少工作组拆分。
- 单流播放保留不同块宽度的 Codec 图。切换宽度时清理临时缓冲区。复用会增加常驻内存。没有跳过码本，也没有改模型权重、采样参数或音频速度。

`validate.py` 在独立进程中按普通、优化、优化、普通的顺序运行，后两批颠倒台词顺序。每批预热后使用 `--stable` 对应的缓冲策略，禁用整句缓存。每次检查 HTTP 输出是否为原始 PCM16 去掉允许裁剪的极弱前缀后的连续后缀。按台词和播放顺序比较裁剪前 PCM16 摘要。详细记录在 `output/metal-*/`，不会播放音频。出现摘要差异时脚本以非零状态退出，请先关闭实验选项。

完整的两轮数据、短句与 60 字输入、设备回调、慢请求和未通过的缓冲方案见 [M4 整机报告](../results/apple-silicon-m4.md)。做比较时务必使用相同音色和开关，分开报告缓存和新合成。

### 独立的输出设备检查

下面的四批测试不走 HTTP。它们按中英日交错的固定顺序输入同一批文本，使用命令行自动选择语言。合成后逐句写入 `output/` 并静音播放，保留 144 个 WAV。运行时不要切换设备。若要实际听声音，单独执行上面的 `--play` 示例。

```bash
for flag in 0 1 1 0; do
  python -c 'import json; p=json.load(open("examples/prompts.json", encoding="utf-8")); print(*(s for group in zip(*p.values()) for s in group), "", sep="\n")' |
    SOFTVOICE_METAL_FAST="$flag" ./macos/run.sh --silent-play --no-cache || break
done
```

## 回退与清理

1. 退出进程，执行 `unset SOFTVOICE_METAL_FAST`。重新运行 `./macos/run.sh --play` 即使用普通 Metal。HTTP 服务也要重启才会改变设置。
2. 如果只需要生成文件，省略播放选项即可。若静音测试出现欠载，先检查默认设备，再以普通模式复测。请记录芯片、系统、是否预热、开关和计数。分享日志前去除绝对路径和输入内容。
3. 停止进程并退出虚拟环境后，可以移走仓库中的 `.macos/`、`.venv/` 和 `.cache/`。下次运行需要重新安装或校验。命令行录出的 WAV 和基准数据保留在 `output/`，不会自动清理。请先备份需保留的内容。没有注册后台服务，也没有改动 Windows 包。
