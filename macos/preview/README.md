# Apple Silicon 离线试听包

这个目录供维护者构建和验收。应用获系统允许启动后，可在窗口中输入 1 到 60 个字符，选择自动识别或中、英、日文，再点「播放」。使用默认输出设备，「停止」结束当前子进程。每次播放都要加载模型。应用不提供音色导入、后台服务或 WAV 导出。

**当前生成的是临时签名的测试包。** 在[全新 macOS 虚拟机测试](../../results/macos-preview.md)中，两个测试包经 Safari 下载后均能离线解压，但首次双击均被系统阻止。请保留系统安全保护，记录实际提示。临时签名不能代替正式分发签名或 Apple 公证。

## 在构建机复现

以干净的 arm64 macOS 检出目录为起点。准备 Git、Command Line Tools 和独立的 [python-build-standalone CPython 3.12.13+20260602](https://github.com/astral-sh/python-build-standalone/releases/tag/20260602) 的 aarch64-apple-darwin install_only 发行版。所用 Python 前缀必须自带 BUILD 标记、标准库及许可证，不能使用系统框架的 Python。下文由 PY 指定该解释器的绝对路径。构建工具和 Git 拉取需要联网。普通用户不需要这些依赖。

在仓库根目录执行，先准备[轻核 0.5.8 原始 ZIP](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/download/v0.5.8/coopanion-local-voice-0.5.8-windows-x64.zip)，不要重压。源码提交、补丁、原包校验值由上一级 [setup.py](../setup.py) 固定。

```bash
archive="$HOME/Downloads/coopanion-local-voice-0.5.8-windows-x64.zip"
"$PY" -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: numpy==2.5.5 cmake==4.5.1 ninja==1.13.2
export MACOSX_DEPLOYMENT_TARGET=26.2
export CFLAGS="-ffile-prefix-map=$PWD=/src"
export CXXFLAGS="$CFLAGS"
python -B macos/setup.py "$archive" -j 3
PYTHONPATH=.macos python -B -m unittest discover -s tests
python -IB macos/preview/package.py "$archive"
(cd dist/preview && shasum -a 256 -c *.sha256)
python -B macos/preview/verify.py dist/preview/SoftVoice-Mac-arm64-preview.zip
```

构建目录中不要混入个人文件。脚本从本次构建的 .macos 中按文件列表收录推理组件，然后复制独立标准库、NumPy 和[来源声明](NOTICES.md)，检查本机路径、动态链接、权重、ABI 和签名。应用以隔离模式启动包内 Python，标准输入传递一句 JSON，禁用校验缓存和字节码写入。它不使用系统 Python，也不在启动时下载文件。重新打包时用 `--out` 指定新目录。构建可重复执行，不保证不同 SDK 生成完全相同的二进制。

## 两层验收

1. **开发机子进程隔离**。只对自行构建或核验过的可信 ZIP 运行 verify.py。测试需要可用的 Metal、默认音频设备、sandbox-exec，以及位于 /Users 下的开发目录。先解压到独立临时目录，用空 HOME 和不可用的 PATH，禁止测试进程联网、访问宿主用户目录、外接卷、应用和开发工具目录，禁止写入应用。先确认网络和文件访问确实被拒，再跑三语语音、模拟中断并重播，最后从副本中分别移走声码器和 NumPy，确认失败。该工具只供开发测试，不随应用分发。静音回调能验证送入和消费帧数以及欠载，不能验证发音、主观音质或图形界面操作。
2. **全新系统首次打开**。使用无开发工具、无模型缓存的新 macOS 或新虚拟机，记录系统版本、芯片、Metal 与音频设备。用浏览器下载目标 ZIP，核对 SHA-256，保留下载来源标记。首次解压和启动前断网。记录系统提示，若被拦截就将这一项记为失败。能进入应用时，测试中文、英文、日文、非预设句、播放中点停止、换句重播、退出再开。记录冷启动、内容完整性、异常静音和断音。虚拟机上的 GPU 和音频设备与宿主不同，不据此宣称物理机性能。实机数据见[测试记录](../../results/macos-preview.md)。

## 正式分发前

- 确认发布者、最低版本以及运行库的传递依赖声明。用 [Developer ID Application](https://developer.apple.com/help/account/certificates/create-developer-id-certificates/) 签名，先处理内层可执行文件、扩展模块和动态库，再签最外层应用。遵循 [Apple 公证要求](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution/)，为应用和辅助程序启用 Hardened Runtime 并使用可信时间戳。在实际签名环境复验 Python、ctypes 和 Metal 回调，避免预设宽泛权限。
- 动态库签名会改变字节。内层签名后、外层签名前重新计算 .macos/build.json 中的 sha256 和 audio，再验证加载。不得在最外层签名之后改写包内资源。
- 在获授权的构建机用钥匙串配置运行 notarytool，状态为 Accepted 后，将票据装订在应用上，再创建最终 ZIP。ZIP 本身不能装订。使用 stapler validate、codesign 验证及 syspolicy_check distribution，重算 ZIP 校验值，再执行第二层验收。详见 [Apple 公证流程](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow)。此 PR 不申请证书，不上传公证，不修改系统安全选项。
