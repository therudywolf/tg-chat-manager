# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Offline Windows release notices for a checked TG Chat Manager build.

Use the interpreter that built the executable. No application import or network access.
"""
import argparse
from base64 import urlsafe_b64encode
from hashlib import sha256
from importlib.metadata import distribution
from pathlib import Path, PureWindowsPath
import platform
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = {
    "Pyrogram": ("pyrogram", ("COPYING", "COPYING.lesser", "NOTICE")),
    "pystray": ("pystray", ("COPYING", "COPYING.LGPL")),
    "customtkinter": ("customtkinter", ("LICENSE",)),
    "Pillow": ("PIL", ("LICENSE",)),
    "python-dotenv": ("dotenv", ("LICENSE",)),
    "darkdetect": ("darkdetect", ("LICENSE",)),
    "pyaes": ("pyaes", ("LICENSE.txt",)),
    "PySocks": ("socks", ("LICENSE",)),
    "six": ("six", ("LICENSE",)),
    "packaging": ("packaging", ("LICENSE", "LICENSE.APACHE", "LICENSE.BSD")),
    "typing-extensions": ("typing_extensions", ("LICENSE",)),
    "PyInstaller": (None, ("COPYING.txt",)),
}
FONTS = (
    "customtkinter/assets/fonts/CustomTkinter_shapes_font.otf",
    "customtkinter/assets/fonts/Roboto/Roboto-Regular.ttf",
    "customtkinter/assets/fonts/Roboto/Roboto-Medium.ttf",
)
# These are the DLLs for which the CPython provenance matters. Python's own
# Windows distribution provides the corresponding terms in LICENSE.txt.
RUNTIME = (
    "python312.dll", "vcruntime140.dll", "vcruntime140_1.dll", "DLLs/sqlite3.dll",
    "DLLs/_sqlite3.pyd", "DLLs/_lzma.pyd", "DLLs/libcrypto-3.dll", "DLLs/libssl-3.dll",
    "DLLs/libffi-8.dll", "DLLs/tcl86t.dll", "DLLs/tk86t.dll", "DLLs/zlib1.dll",
)
EXES = ("TGChatManager.exe", "TGDeleter.exe")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checked_bytes(entry):
    """Match installed files to the package's RECORD before copying them."""
    data = entry.read_binary()
    digest = urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
    require(entry.hash and entry.hash.mode == "sha256" and entry.hash.value == digest, f"RECORD mismatch: {entry}")
    return data


def package_files(dist, required):
    files = [p for p in dist.files or [] if ".dist-info/" in str(p) and p.name in required]
    require(sorted(p.name for p in files) == sorted(required), f"Missing or duplicate notices for {dist.name}")
    return {p.name: checked_bytes(p) for p in files}


def inspect_bundle(path, runtime_dir):
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(path))
    modules = archive.open_embedded_archive("PYZ.pyz").toc
    require("tgcrypto" not in modules, "Optional TgCrypto present: review its separate notices")
    for mod, _ in PACKAGES.values():
        if mod:
            require(mod in modules, f"Unexpected dependency set: missing {mod}")
    names = {PureWindowsPath(n).as_posix().lower(): n for n in archive.toc}
    for path in names:
        filename = PureWindowsPath(path).name
        require(not (filename == "ucrtbase.dll" or filename.startswith("api-ms-win-")), f"System component: {path}")
    runtime = {Path(source).name.lower(): runtime_dir / source for source in RUNTIME}
    require(runtime.keys() <= names.keys(), f"Missing runtime: {sorted(runtime.keys() - names.keys())}")
    pillow = {str(f).lower(): f for f in distribution("Pillow").files or [] if f.suffix == ".pyd"}
    for name, key in names.items():
        if name in pillow:
            expected = checked_bytes(pillow[name])
        elif name in runtime:
            expected = runtime[name].read_bytes()
        elif name.endswith(".pyd") and "/" not in name and (runtime_dir / "DLLs" / name).is_file():
            expected = (runtime_dir / "DLLs" / name).read_bytes()
        elif name.endswith((".dll", ".pyd")):
            raise ValueError(f"Unreviewed native component: {name}")
        else:
            continue
        require(archive.extract(key) == expected, f"Native file differs from its distribution: {name}")
    ctk = distribution("customtkinter")
    for name in FONTS:
        entry = next(f for f in ctk.files if str(f) == name)
        require(archive.extract(names[name.lower()]) == checked_bytes(entry), f"Font mismatch: {name}")
    return modules


def add_source(sources, dist, package):
    """Only importable source files. Never copy a site-packages directory wholesale."""
    for entry in dist.files or []:
        if entry.parts[0] != package or (entry.suffix != ".py" and entry.name != "py.typed"):
            continue
        require(".." not in entry.parts and not entry.is_absolute(), f"Unexpected source path: {entry}")
        sources[f"app/{entry}"] = checked_bytes(entry)
    require(f"app/{package}/__init__.py" in sources, f"No source for {package}")


def release_materials(root, exe_dir):
    require(platform.python_version() == "3.12.10", "Review Windows runtime notices for this Python version")
    require(sys.platform == "win32", "Run on Windows with the build interpreter")
    primary, legacy = (exe_dir / name for name in EXES)
    require(primary.read_bytes() == legacy.read_bytes(), "The two executable names must match")
    base = Path(sys.base_prefix)
    modules = inspect_bundle(primary, base)
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    sources = {}
    sections = [f"TG Chat Manager {version}\nThird-party licences and notices for Windows x64",
                "Both executables use Pyrogram and pystray under LGPL-3.0-or-later.\n"
                "See REBUILD.zip for unmodified library sources, application code and rebuild instructions."]
    for name, (package, required) in PACKAGES.items():
        dist = distribution(name)
        notices = package_files(dist, required)
        title = f"{name} {dist.version}"
        sections.append(f"{title}\n{'=' * len(title)}")
        if name in ("Pyrogram", "pystray"):
            add_source(sources, dist, package)
            missing = []
            for mod in modules:
                if mod.startswith(package + "."):
                    stem = "app/" + mod.replace(".", "/")
                    if stem + ".py" not in sources and stem + "/__init__.py" not in sources:
                        missing.append(mod)
            require(not missing, f"No source for embedded modules: {missing[:3]}")
            for filename, data in notices.items():
                sources[f"notices/{package}/{filename}"] = data
            if name == "pystray":
                sections.append(sources["app/pystray/__init__.py"].decode("utf-8").split("import os", 1)[0].strip())
        if name == "customtkinter":
            note = (root / "docs/licenses/customtkinter.txt").read_text(encoding="utf-8")
            require(title.lower() in note.lower(), "Review CustomTkinter release provenance")
            require(notices["LICENSE"].decode().strip() in note, "CustomTkinter licence changed")
            sections.append(note)
            continue
        for filename in required:
            sections.append(f"--- {filename} ---\n\n" + notices[filename].decode("utf-8-sig"))
    py_license = (base / "LICENSE.txt").read_text(encoding="utf-8-sig")
    require("Additional Conditions for this Windows binary build" in py_license, "Missing Microsoft terms")
    sections += [
        (root / "docs/licenses/windows-runtime.txt").read_text(encoding="utf-8"),
        "CPython 3.12.10 for Windows - LICENSE.txt\n\n" + py_license,
        "Tk - license.terms\n\n" + (base / "tcl/tk8.6/license.terms").read_text(encoding="utf-8-sig"),
        (root / "docs/licenses/cpython-3.12.10.txt").read_text(encoding="utf-8"),
    ]
    text = "\n\n".join(s.rstrip() for s in sections) + "\n"
    require(not re.search(r"(?i)[a-z]:[\\/](users|projects)[\\/]", text), "Local path in notices")
    app_files = ["core.py", "script.py", "gui.py", "build_exe.py", "build.ps1", "pyproject.toml", "VERSION",
                 "requirements.txt", "requirements-build.txt", "LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md",
                 "tools/check_exe.py", "assets/icon.ico", "assets/icon.png", "assets/make_icon.py"]
    app_files += ["ui/" + name[3:] + ".py" for name in modules if name.startswith("ui.")]
    app_files.append("ui/__init__.py")
    for filename in app_files:
        sources["app/" + filename] = (root / filename).read_bytes()
    sources["REBUILD.md"] = (root / "docs/licenses/REBUILD.md").read_bytes()
    sources["app/THIRD_PARTY_LICENSES.txt"] = text.encode("utf-8")
    return text, sources


def write_kit(output, text, sources):
    output.mkdir(parents=True, exist_ok=True)
    (output / "THIRD_PARTY_LICENSES.txt").write_text(text, encoding="utf-8", newline="\n")
    with zipfile.ZipFile(output / "REBUILD.zip", "w", compression=zipfile.ZIP_DEFLATED) as kit:
        for name, data in sorted(sources.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 27, 0, 0, 0))
            kit.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(output / "REBUILD.zip") as kit:
        require(set(kit.namelist()) == set(sources) and kit.testzip() is None, "Damaged rebuild archive")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe-dir", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    text, sources = release_materials(ROOT, args.exe_dir)
    write_kit(args.output, text, sources)
    print(f"Verified {len(PACKAGES)} distributions and {len(sources)} rebuild entries.")


if __name__ == "__main__":
    main()
