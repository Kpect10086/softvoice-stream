"""Portable Windows setup, preview and Cortico installation assistant."""
import functools
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HOME = Path(__file__).resolve().parent
EXT = HOME / "extension"
RUNTIME = Path(sys.executable).resolve().parents[1]
STATE = HOME / "selected-voice.txt"
sys.path.insert(0, str(EXT / "src"))
from softvoice_stream.profiles import prepare, read_profile
from softvoice_stream import profiles, import_weights
from softvoice_stream.runtime import NativeVoice, SYNTHESIS_SEED, checked_files, devices, select_device
from softvoice_stream.buffer import pcm
from softvoice_stream.http_api import choose, validate, wav
from softvoice_stream.worker import Worker


def shell(command, data=None):
    res = subprocess.run(["powershell.exe", "-NoProfile", "-STA", "-Command",
                          "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);" + command],
                         input=data, stdout=subprocess.PIPE, check=True)
    return res.stdout.decode("utf-8-sig").strip()


def copy_path(path):
    shell("Add-Type -AssemblyName System.Windows.Forms;"
          "$b=New-Object IO.MemoryStream;[Console]::OpenStandardInput().CopyTo($b);"
          "[Windows.Forms.Clipboard]::SetText([Text.Encoding]::UTF8.GetString($b.ToArray()))", str(path).encode())
    print("已复制", path)


def selected():
    if not STATE.exists():
        return None
    name = STATE.read_text(encoding="ascii").strip()
    if len(name) != 64 or any(c not in "0123456789abcdef" for c in name):
        raise ValueError("选择记录损坏，请重新导入或恢复内置音色。")
    return read_profile(HOME / "voices" / (name + ".svvoice"), name)


def offline_transfer(url, start, stop, total, dst):
    slots = {0: 0 if total == 992615488 else 2, 5954368: 1,
             167746080: 3, 257596192: 4}
    file = HOME / "encoders" / f"part{slots[start]}.bin"
    if file.stat().st_size != stop - start:
        raise ValueError("本机编码器片段不完整，请重新解压完整包。")
    with file.open("rb") as src:
        import_weights.copy_exact(src, dst, stop - start)


def prepare_voice(name, text, gpu, allow=False):
    # Only this single-threaded setup process uses the bundled source.
    # The stock importer verifies both reconstructed models before loading.
    original = profiles.extract
    try:
        if (HOME / "encoders").is_dir():
            profiles.extract = functools.partial(original, transfer=offline_transfer)
            allow = True
        profile = prepare(name, text, gpu, HOME / "voices", allow)
    finally:
        profiles.extract = original
    target = HOME / "voices" / (profile["key"] + ".svvoice")
    target.parent.mkdir(exist_ok=True)
    if not target.exists():
        with target.open("xb") as out:
            out.write(profile["path"].read_bytes())
    read_profile(target, profile["key"])
    STATE.write_text(profile["key"], encoding="ascii")
    return target


def import_voice(gpu):
    name = shell("Add-Type -AssemblyName System.Windows.Forms;$f=New-Object System.Windows.Forms.OpenFileDialog;"
                 "$f.Filter='WAV / ZIP / SVVOICE|*.wav;*.zip;*.svvoice';"
                 "if($f.ShowDialog() -eq 'OK'){[Console]::Write($f.FileName)}")
    if not name:
        return
    path = Path(name)
    text = ""
    if path.suffix.lower() == ".wav":
        text = input("请输入参考录音的完整原话，保留语气词 > ").strip()
    allow = False
    if path.suffix.lower() != ".svvoice" and not (HOME / "encoders").is_dir():
        allow = input("若没有缓存，允许下载约 114 MiB 编码器片段吗？录音只在本机处理。[y/N] ").strip().lower() == "y"
    print("正在准备音色，首次处理可能需要几分钟。")
    prepare_voice(name, text, gpu, allow)
    print("已选用自定义音色。桌宠用户请用菜单 5 复制路径，粘贴到扩展设置。")


def preview(gpu, text):
    from softvoice_stream.profiles import apply_profile
    text = validate(text)
    profile = selected()
    chunks = []
    print("正在合成，请稍候。")
    with Worker(NativeVoice(gpu)) as worker:
        apply_profile(worker.voice, profile)
        worker.voice.warm()
        worker.synth(text, choose(text, "auto"), lambda b: chunks.append(pcm(b).tobytes()))
    output = HOME / "output"
    output.mkdir(exist_ok=True)
    path = output / ("preview-" + str(time.time_ns()) + ".wav")
    with path.open("xb") as f:
        f.write(wav(b"".join(chunks)))
    print("已保存", path)
    return path


def main():
    meta = json.loads((EXT / "package.json").read_text(encoding="utf8"))
    print("轻语流", meta["version"], "· Windows x64 · Vulkan · 种子", SYNTHESIS_SEED)
    print("扩展目录", EXT)
    print("运行目录", RUNTIME)
    print("完整包 · 可离线导入" if (HOME / "encoders").is_dir() else "轻量包 · 新音色首次提取需要联网")
    options = devices()
    for d in options:
        print(f'显卡 {d["index"]} · {d["name"]}')
    if sys.argv[1:] == ["--check"]:
        checked_files()
        if not options:
            raise RuntimeError("没有找到 Vulkan 设备。")
        print("运行包校验成功。")
        return
    index = 0 if len(options) <= 1 or sys.argv[1:] else int(input("请输入显卡编号 > "))
    gpu = select_device(options, index)
    sample = "你好呀，今天想听我说点什么呢？"
    if sys.argv[1:] == ["--preview"]:
        preview(gpu, sample)
        return
    print("\n桌宠安装：扩展市场 → 手动安装 → 从本机目录安装，选择 extension 文件夹。")
    print("重启宿主，在轻语流设置中填写运行目录和可选的音色文件。请保留此文件夹。")
    while True:
        print("\n当前试听音色 ·", "自定义" if STATE.exists() else "内置")
        print("  1  试听并保存 WAV       2  导入音色       3  恢复内置试听")
        print("  4  复制运行目录         5  复制音色路径   6  复制扩展目录")
        print("  7  打开试听文件夹       0  退出")
        cmd = input("请选择 > ").strip()
        try:
            if cmd == "0":
                break
            if cmd == "1":
                line = input("输入中、英或日文，最多 60 字符。直接回车使用示例 > ").strip()
                out = preview(gpu, line or sample)
                if input("现在播放吗？[y/N] ").strip().lower() == "y":
                    import winsound
                    winsound.PlaySound(str(out), winsound.SND_FILENAME)
            elif cmd == "2":
                import_voice(gpu)
            elif cmd == "3":
                STATE.unlink(missing_ok=True)
                print("已恢复内置试听。桌宠需要清空扩展的自定义音色文件并重新挂载。")
            elif cmd == "4":
                copy_path(RUNTIME)
            elif cmd == "5":
                p = selected()
                if p:
                    copy_path(p["path"])
                else:
                    print("使用内置音色时请留空。")
            elif cmd == "6":
                copy_path(EXT)
            elif cmd == "7":
                (HOME / "output").mkdir(exist_ok=True)
                os.startfile(str(HOME / "output"))
        except Exception as exc:
            print("操作未完成", type(exc).__name__, str(exc)[:250])


if __name__ == "__main__":
    if sys.stderr and sys.stderr.isatty():
        # Keep verbose native codec logs out of the interactive menu.
        with open(os.devnull, "w") as quiet:
            os.dup2(quiet.fileno(), 2)
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        pass
    except Exception as exc:
        print("启动未完成", type(exc).__name__, str(exc)[:250])
        sys.exit(1)

