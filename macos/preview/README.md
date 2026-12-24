# Apple Silicon Mac 离线试听

## 只想听声音

选择 **SoftVoice-0.3-arm64.zip**，约 1.13 GB。这个文件包含应用、模型、公开合成音色和运行环境。首次使用也不需要另装 Python、Xcode 或编译器。目标系统为苹果芯片 Mac，构建下限为 macOS 26.2，实际测试范围见[验收记录](../../results/macos-preview.md)。当前是预览版，正式下载地址以[上游 Releases](https://github.com/Kpect10086/softvoice-stream/releases)实际列出的文件为准。没有对应附件时，请勿把 GitHub 的 Source code 当成应用。

1. 先确认下载来源和对应版本的 SHA-256。用访达双击 ZIP，打开解压出的 **SoftVoice.app**。
2. 输入一句中文、英文或日文，最长 60 个字符，点「播放」。可以使用自动识别或手动指定语言。声音从系统默认扬声器或耳机输出。
3. 要换句，点「停止」，改文字再点「播放」。每次都要加载模型，请等窗口提示完成。关闭窗口即可退出。

这个版本提供单句试听，使用公开参考音色。需要 WAV 文件、命令行或本机 HTTP 服务时，请看[源码版指南](../README.md)。

### 系统提示无法验证开发者

当前测试包使用本机临时签名（ad hoc），没有 Developer ID 或 Apple 公证。下载后首次打开可能被系统阻止。请先确认文件来源、版本和摘要。摘要一致只能确认内容相同，不能证明发布者身份。来源不明、提示损坏或检测到恶意软件时请停止。

若你清楚风险并确认信任此版本，可按 [Apple 官方说明](https://support.apple.com/zh-cn/guide/mac-help/mh40616/mac)，在尝试打开后，进入「系统设置 → 隐私与安全性」，核对被阻止的名称，仅为这一项选择「仍要打开」，按系统提示验证。受管理设备可能不能添加例外。请保留系统安全保护。

### 能打开但没有声音

先检查默认输出设备和窗口里的状态。虚拟机的 Metal 设备可能缺少解码所需的运算。如果窗口显示「已选择 CPU」，再点一次播放即可。也可以手动勾选「CPU 兼容模式」再点播放，程序会先生成整句，等待时间较长。此模式仍使用同一份权重和参考音色，不承诺两种设备输出逐样本相同。若仍失败，请附上窗口显示的阶段、错误码、芯片和系统版本，无需发原文或私人录音。

## 可选的本机编译

如果希望自己编译，请单独下载 **SoftVoice-Build-0.3.1-arm64.zip**，约 1.14 GB。解压后阅读「先读我.txt」。建议把整个 SoftVoice Build 文件夹移到访达「前往 → 个人」打开的目录，再双击里面的「一键编译.command」。首次安装 Apple [命令行工具](https://developer.apple.com/documentation/xcode/installing-the-command-line-tools)需要联网，安装好再双击一次。测试时脚本本身也触发了系统拦截。请按上文方法核对「一键编译.command」，它需要单独确认。若遇到旧包反复拦截 cmake，请换用 0.3.1 编译包。不要输入开发者账号，也不要向脚本提供管理员密码。

工具会校验原料，从源码构建推理库、音频库和界面，随后生成本机签名并验签。模型、Python 和 NumPy 随包提供。编译阶段使用 Apple 命令行工具，不执行随包的 Python。完成后访达选中新的 SoftVoice.app。每次制作单独保存，不覆盖旧版。可只保留应用，连同模型一起删除时移除应用和下载的套件。若编译失败，请查看同目录的「制作记录.txt」，分享前删去本地路径。这条路径没有使用 Personal Team 的描述文件，不需要每七天重签，仍不具备公开发行身份。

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
(cd dist/preview && shasum -a 256 -c SHA256SUMS)
python -B macos/preview/verify.py dist/preview/SoftVoice-0.3-arm64.zip
python -B macos/preview/verify.py dist/preview/SoftVoice-0.3-arm64.zip --cpu
```

生成两个独立 ZIP 和 SHA256SUMS。准备 .macos 后，打包器再次提取固定版本的原生源码，应用兼容性补丁，在制包机上用 CMake 生成编译参数、用 Ninja 展开 Metal 内核引用，导出可移动的 Makefile、版本头文件和内核文本。目标库和链接规则对应本次固定的上游版本。升级原生依赖时需核对源文件、编译选项及链接库。制包机调用与用户相同的脚本，通过 make 和 clang 编译，再对成品检查动态库接口。内置版本信息的 adapter 指向 0.2 源码基线，0.3 的变化由源码、补丁和套件清单共同记录。构建目录中不要混入个人文件。脚本从本次构建的 .macos 中按文件列表收录推理组件，然后复制独立标准库、NumPy 和[来源声明](NOTICES.md)，检查本机路径、动态链接、权重、ABI 和签名。应用以隔离模式启动包内 Python，标准输入传递一句 JSON，禁用校验缓存和字节码写入。它不使用系统 Python，也不在启动时下载文件。重新打包时用 `--out` 指定新目录。构建可重复执行，不保证不同 SDK 生成完全相同的二进制。

## 两层验收

1. **开发机子进程隔离**。只对自行构建或核验过的可信 0.3 ZIP 运行 verify.py。默认验证 Metal 流式输出，加 --cpu 则验证 CPU 整句播放。脚本检查两种模式中合成和打开设备的先后顺序。两项都需要默认音频设备、sandbox-exec，以及位于 /Users 下的开发目录。先解压到独立临时目录，用空 HOME 和不可用的 PATH，禁止测试进程联网、访问宿主用户目录、外接卷、应用和开发工具目录，禁止写入应用。先确认网络和文件访问确实被拒，再跑三语语音、模拟中断并重播，最后从副本中分别移走声码器和 NumPy，确认失败。该工具只供开发测试，不随应用分发。静音回调能验证送入和消费帧数以及欠载，不能验证发音、主观音质或图形界面操作。
2. **全新系统首次打开**。使用无开发工具、无模型缓存的新 macOS 或新虚拟机，记录系统版本、芯片、Metal 与音频设备。用浏览器下载目标 ZIP，核对 SHA-256，保留下载来源标记。首次解压和启动前断网。记录系统提示，若被拦截就将这一项记为失败。能进入应用时，测试中文、英文、日文、非预设句、播放中点停止、换句重播、退出再开。记录冷启动、内容完整性、异常静音和断音。虚拟机上的 GPU 和音频设备与宿主不同，不据此宣称物理机性能。实机数据见[测试记录](../../results/macos-preview.md)。

## 正式分发前

- 确认发布者、最低版本以及运行库的传递依赖声明。用 [Developer ID Application](https://developer.apple.com/help/account/certificates/create-developer-id-certificates/) 签名，先处理内层可执行文件、扩展模块和动态库，再签最外层应用。遵循 [Apple 公证要求](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution/)，为应用和辅助程序启用 Hardened Runtime 并使用可信时间戳。在实际签名环境复验 Python、ctypes 和 Metal 回调，避免预设宽泛权限。
- 动态库签名会改变字节。内层签名后、外层签名前重新计算 .macos/build.json 中的 sha256 和 audio，再验证加载。不得在最外层签名之后改写包内资源。
- 在获授权的构建机用钥匙串配置运行 notarytool，状态为 Accepted 后，将票据装订在应用上，再创建最终 ZIP。ZIP 本身不能装订。使用 stapler validate、codesign 验证及 syspolicy_check distribution，重算 ZIP 校验值，再执行第二层验收。详见 [Apple 公证流程](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow)。此 PR 不申请证书，不上传公证，不修改系统安全选项。
