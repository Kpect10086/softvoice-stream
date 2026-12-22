# 在 Linux x86-64 上从源码运行轻语流

这是实验性的**独立命令行与本机 HTTP 服务**。可以用轻核 0.5.8 自带的固定参考音色生成中、英、日语 WAV，或在 127.0.0.1 上流式取 PCM。**Cortico 扩展尚未适配 Linux**。本入口不含音色导入、桌面启动器、直接播放、CUDA 或 ARM64 支持。

[Linux 实测与限制](../results/linux-x86_64.md) 包含冷启动、预热后起音、总耗时和缓存结果。

## 准备

需要原生 x86-64 Linux、Bash、Python 3.11+（含 venv 和 pip）、Git、可用的 C/C++ 编译器及数 GiB 空闲空间。构建需要联网获取固定版本的源码。下载 [Asryto 轻核语音 0.5.8 完整 ZIP](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/download/v0.5.8/coopanion-local-voice-0.5.8-windows-x64.zip)，保留原压缩包。文件名里有 Windows，安装脚本只取清单、参考特征和两份 Q8 权重，不执行里面的程序。

在本仓库根目录运行，之后每次开终端也要重新激活虚拟环境。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r linux/requirements.txt
archive=/path/to/coopanion-local-voice-0.5.8-windows-x64.zip
```

## 选一种构建

有可用的 Vulkan 驱动时，另备 Vulkan 头文件、加载器、glslc、带 CMake 配置的 SPIRV-Headers 和 vulkaninfo。例如 Debian 13 可查找 libvulkan-dev、vulkan-tools、[glslc](https://packages.debian.org/trixie/glslc)、[spirv-headers](https://packages.debian.org/trixie/all/spirv-headers/filelist)。Arch 系对应 vulkan-headers、vulkan-icd-loader、vulkan-tools、[shaderc](https://archlinux.org/packages/extra/x86_64/shaderc/files/) 和 spirv-headers。驱动须与显卡匹配。先确认 vulkaninfo 列出的是真实硬件，留意 llvmpipe 等软件实现。

```bash
vulkaninfo --summary
glslc --version
python linux/setup.py "$archive" --backend vulkan -j 4
```

没有 Vulkan 或想完全去掉这一依赖时，单独构建 CPU 版。省略后端参数也会选 CPU。

```bash
python linux/setup.py "$archive" --backend cpu -j 4
```

安装不会覆盖已有的 `.linux/`。切换构建时先将它移到仓库外备份。编译时内存紧张可用 `-j 2`。构建完成后合成可离线运行。

## 选择设备、导出 WAV

```bash
./linux/run.sh --test
./linux/run.sh --devices
device=0  # 按上一条输出替换
./linux/run.sh --device "$device" --text '窗外的雨停了吗？' --lang zh
./linux/run.sh --device "$device" --text 'Can you hear the rain outside?' --lang en
./linux/run.sh --device "$device" --text '雨、もう止んだかな？' --lang ja
```

- Vulkan 版按 ggml 实际注册的编号列出 GPU，另列 `-1` 供 CPU 回退。CPU 版只有 `0`。多设备时脚本调用请显式选设备。指定不存在的 GPU 会报错。Vulkan 版即便用 CPU 也需要系统的 Vulkan 加载器。
- 加 `--verbose` 可核对原生输出中的 `Talker backend`。双显卡机器请根据实际输出选，别照抄其他机器的序号。
- 每条最多 60 个字符，输出在 `output/`。单次 `--text` 不预热，驱动首次编译着色器可能等数十秒。本机使用空的 NVIDIA 着色器缓存时预热约 19 秒，已有缓存时约 0.4 秒。连续使用建议让服务常驻。

## 本机 HTTP 和测试

```bash
./linux/run.sh --device "$device" --serve
```

等终端打印本机地址后，在另一个终端运行以下命令。仅供可信本机应用访问，请勿转发到公网。

```bash
mkdir -p output
url=http://127.0.0.1:18029
curl -fsS "$url/health"
curl -fsS -N "$url/v1/audio/speech" -H 'Content-Type: application/json' \
  -d '{"input":"Hello.","language":"en","stream":true,"response_format":"pcm"}' \
  -o output/hello.pcm
curl -fsS "$url/v1/audio/speech" -H 'Content-Type: application/json' \
  -d '{"input":"Hello.","language":"en","stream":false,"response_format":"wav"}' \
  -o output/hello.wav
curl -fsS "$url/health"
```

原始流是 24 kHz 单声道有符号 16 位小端 PCM，无 WAV 文件头。在同一进程重复相同语言和文本，可观察 `cache.hits`。缓存会裁去部分起始安静段，回放时长可能略短。用 `--no-cache` 禁用整句缓存。Ctrl+C 停服务后可用 `./linux/run.sh --device "$device" --bench` 运行独立的本机 HTTP 基准，结果保存到 `output/`。

## 构建和校验

复用 [macOS 安装脚本](../macos/setup.py) 的三个固定提交、五份轻核 ABI 补丁和官方 ZIP 校验值。ZIP 的 SHA-256 为 `1fdc5b3d57c4ddf0cfffcd57b02baf4b54cbd9a02f525bf971758f23f40ce4d8`。以 `CMAKE_POSITION_INDEPENDENT_CODE=ON` 把静态 ggml 链入 `libqwen.so`。仅 Linux Vulkan 构建附加一份退出清理补丁，让工作线程停止后先释放设备，再卸载驱动。

运行前校验动态库、权重、参考音频和特征。构建使用 `GGML_NATIVE=ON`，建议在使用机器上编译。不要提交本地运行目录、权重、私有音色、生成音频或日志。[第三方许可](../THIRD_PARTY_NOTICES.md)
