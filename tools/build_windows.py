"""Build the Windows distribution from pinned, unmodified installation inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TREE = "dc8ae0e3619cddefa1ce834e09ce5b672e8649d4f7a5caaabfe378caecdc6c22"
PARTS = [
    "fc8b6f7c3cb6efef058dd59ce0a2be16bcda8dafaaf006f73816663eeb2a8e34",
    "d58c94579cc532d0b23551fbd76b906c618de7c45af2850985dbcb3ce3db26f6",
    "d20fd5382cdabe0767aee0a2d440d49fbb278b4825d024da60508c3247439997",
    "a542adaea47bd4cd2fc1519ea00ab6279b9fee71744f3593ceecc2240a72db60",
    "e7a8c1d953e3529ddd1004628e3d1bd791f44802f99c0251f9850cf2802714bb",
]


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def add(z, name, path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(path)
    if name.endswith(".cmd"):
        z.writestr(name, path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    else:
        z.write(path, name)


def write_assets(out, runtime, encoders):
    version = json.loads((ROOT / "extension/package.json").read_text(encoding="utf8"))["version"]
    prefix = f"SoftVoice-Stream-{version}/"
    dest = out / ("SoftVoice-Stream-Windows-x64-" + ("Full" if runtime else "Lite") + ".zip")
    temp = dest.with_suffix(".partial")
    if dest.exists():
        raise FileExistsError(dest)
    with zipfile.ZipFile(temp, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for rel in ("Start.cmd", "Setup.cmd", "windows_assistant.py", "LICENSE", "INSTALL.md",
                    "DISTRIBUTION.md", "LICENSES/coopanion-soft-voice-MIT.txt"):
            add(z, prefix + rel, ROOT / rel)
        ext = ROOT / "extension"
        names = ["package.json", "describe.json", "README.md", "LICENSE", "CHANGELOG.md",
                 "THIRD_PARTY_NOTICES.md", "LICENSES/coopanion-soft-voice-MIT.txt"]
        for pattern in ("src/*.js", "src/*.py", "src/softvoice_stream/*.py"):
            names.extend(sorted(p.relative_to(ext).as_posix() for p in ext.glob(pattern)))
        if len(names) != 21:
            raise ValueError("Unexpected extension file count")
        for name in names:
            add(z, prefix + "extension/" + name, ext / name)
        if runtime:
            for idx, sha in enumerate(PARTS):
                name = f"part{idx}.bin"
                p = encoders / name
                if digest(p).hex() != sha:
                    raise ValueError(name)
                add(z, prefix + "encoders/" + name, p)
            h = hashlib.sha256()
            content = {p.relative_to(runtime).as_posix(): p for p in runtime.rglob("*") if p.is_file()}
            for name, path in sorted(content.items()):
                h.update(name.encode() + b"\0" + digest(path))
                add(z, prefix + "runtime/" + name, path)
            if h.hexdigest() != TREE:
                raise ValueError("Use a pristine 0.5.8 Windows runtime")
    temp.rename(dest)
    result = digest(dest).hex()
    print(dest.name, dest.stat().st_size, result, flush=True)
    return result + "  " + dest.name + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--runtime", type=Path)
    ap.add_argument("--encoders", type=Path)
    args = ap.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    sums = write_assets(args.output, None, None)
    if args.runtime and args.encoders:
        sums += write_assets(args.output, args.runtime, args.encoders)
    (args.output / "SHA256SUMS.txt").write_text(sums, encoding="ascii")

