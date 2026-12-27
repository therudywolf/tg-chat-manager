
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""
Build TG Chat Manager into a single windowed .exe.

Run: python build_exe.py (or add --preview to keep the current release intact)

Produces TGChatManager.exe and a TGDeleter.exe copy for existing shortcuts.
Regenerates the icon if missing and bundles the two icon files.
Only verified files leave the temporary build directory.

After the build tools/check_exe.py unpacks the exe and looks for paths of this
machine inside; the build fails if it finds any.
"""
import argparse
import ast
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

from packaging.version import Version

APP_NAME = "TGChatManager"
LEGACY_EXE = "TGDeleter.exe"


def _release_version(root):
    """Check release inputs without importing the application or reading its settings."""
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if project["version"] != str(Version(version)):
        sys.exit(f"Version mismatch: pyproject.toml {project['version']} vs VERSION {version}")
    for path in (root / "core.py", root / "ui" / "__init__.py"):
        module = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        values = [
            ast.literal_eval(node.value) for node in module.body if isinstance(node, ast.Assign)
            if any(isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets)
        ]
        if values != [version]:
            sys.exit(f"Version mismatch: {path.name} {values} vs VERSION {version}")
    return version


def _numeric_version(version):
    parsed = Version(version)
    return parsed.major, parsed.minor, parsed.micro, parsed.pre[1] if parsed.pre else 0


def _windows_version_file(work, version):
    """Derive Explorer's product name, display version and numeric fields from VERSION."""
    from PyInstaller.utils.win32 import versioninfo as vi

    numeric = _numeric_version(version)
    fields = {
        "ProductName": "TG Chat Manager",
        "FileDescription": "TG Chat Manager",
        "FileVersion": version,
        "ProductVersion": version,
        "InternalName": APP_NAME,
        "OriginalFilename": f"{APP_NAME}.exe",
        "CompanyName": "Rudy Wolf",
    }
    info = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numeric, prodvers=numeric, flags=0x2 if Version(version).is_prerelease else 0),
        kids=[
            vi.StringFileInfo([vi.StringTable("040904B0", [vi.StringStruct(k, v) for k, v in fields.items()])]),
            vi.VarFileInfo([vi.VarStruct("Translation", [0x0409, 1200])]),
        ],
    )
    path = work / "version-info.txt"
    path.write_text(str(info), encoding="utf-8")
    return str(path)


def _ensure_icon(root):
    """Generate assets/icon.ico if it is not already present."""
    ico = os.path.join(root, "assets", "icon.ico")
    if os.path.isfile(ico):
        return ico
    gen = os.path.join(root, "assets", "make_icon.py")
    if os.path.isfile(gen):
        print("Icon missing — generating...", flush=True)
        subprocess.run([sys.executable, gen], check=True)
    if not os.path.isfile(ico):
        sys.exit("Build failed: missing assets/icon.ico")
    return ico


def _check_exe(root, exe):
    """Both a positive finding and an incomplete inspection block delivery."""
    checker = Path(root) / "tools" / "check_exe.py"
    if not checker.is_file():
        sys.exit("Build failed: missing tools/check_exe.py")
    code = subprocess.run([sys.executable, str(checker), str(exe)]).returncode
    if code:
        print(f"Build failed: check_exe.py returned {code}", file=sys.stderr)
        sys.exit(code)


def _check_version_info(info, version):
    if info is None:
        sys.exit("Build failed: missing Windows version resource")
    major, minor, micro, revision = _numeric_version(version)
    expected = (major << 16 | minor, micro << 16 | revision)
    fixed = info.ffi
    if (fixed.fileVersionMS, fixed.fileVersionLS) != expected or (
        fixed.productVersionMS, fixed.productVersionLS
    ) != expected:
        sys.exit(f"Windows numeric version mismatch: expected {expected}")
    tables = [table for group in info.kids if group.name == "StringFileInfo" for table in group.kids]
    for key in ("FileVersion", "ProductVersion"):
        values = [field.val for table in tables for field in table.kids if field.name == key]
        if values != [version]:
            sys.exit(f"Windows {key} mismatch: {values} vs VERSION {version}")


def _read_version_info(exe):
    from PyInstaller.utils.win32.versioninfo import read_version_info_from_executable

    return read_version_info_from_executable(str(exe))


def _windowed_hook(work):
    # A --windowed process has no stderr. CustomTkinter writes to it before
    # falling back to circle_shapes if Windows cannot load its shapes font.
    path = work / "windowed_stderr.py"
    path.write_text(
        "import os, sys\n"
        "if sys.stderr is None:\n"
        "    sys.stderr = open(os.devnull, 'w', encoding='utf-8')\n",
        encoding="utf-8",
    )
    return str(path)


def _deliver_pair(src, legacy, output):
    """Restore the first file if Windows refuses to replace a running legacy EXE."""
    output.mkdir(parents=True, exist_ok=True)
    primary = output / src.name
    backup = src.with_suffix(".previous")
    if primary.exists():
        shutil.copy2(primary, backup)
    src.replace(primary)
    try:
        legacy.replace(output / legacy.name)
    except OSError:
        if backup.exists():
            backup.replace(primary)
        else:
            primary.unlink()
        raise


def _windows_spec(root, work, version):
    """Package application files and the Python runtime, leaving OS components to Windows."""
    icon = str(_ensure_icon(root))
    data = [(str(root / "assets" / name), "assets") for name in ("icon.ico", "icon.png")]
    spec = work / f"{APP_NAME}.spec"
    spec.write_text(f"""# -*- coding: utf-8 -*-
from pathlib import PureWindowsPath
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

a = Analysis(
    [{str(root / 'script.py')!r}],
    pathex=[{str(root)!r}],
    datas={data!r} + collect_data_files('customtkinter'),
    hiddenimports=['pyrogram', 'pyrogram.errors', 'pyrogram.enums', 'customtkinter',
                   'PIL', 'PIL.Image', 'PIL._tkinter_finder', 'pystray', 'pystray._win32']
                   + collect_submodules('pystray'),
    runtime_hooks=[{_windowed_hook(work)!r}],
)
# Windows 10 and 11 supply the UCRT and API-set forwarders.
def system_dll(entry):
    name = PureWindowsPath(entry[0]).name.lower()
    return name == 'ucrtbase.dll' or (name.startswith('api-ms-win-') and name.endswith('.dll'))

a.binaries = [entry for entry in a.binaries if not system_dll(entry)]
a.datas = [entry for entry in a.datas if not system_dll(entry)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name={APP_NAME!r},
          console=False, upx=False, version={_windows_version_file(work, version)!r}, icon={icon!r})
""", encoding="utf-8")
    return spec


def _build(root, work, output, version):
    staging = work / "dist"
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm",
        "--distpath", str(staging), "--workpath", str(work),
        str(_windows_spec(root, work, version)),
    ]

    print("Running PyInstaller...", flush=True)
    r = subprocess.run(cmd, cwd=root)
    if r.returncode != 0:
        sys.exit(r.returncode)

    filename = f"{APP_NAME}.exe"
    src = staging / filename
    if not src.is_file() or not src.stat().st_size:
        sys.exit(f"Build failed: missing {src}")
    legacy = staging / LEGACY_EXE
    shutil.copy2(src, legacy)
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    for exe in (src, legacy):
        _check_version_info(_read_version_info(exe), version)
        _check_exe(root, exe)
        if hashlib.sha256(exe.read_bytes()).hexdigest() != digest:
            sys.exit(f"Build failed: SHA256 mismatch for {exe.name}")
    if _release_version(root) != version:
        sys.exit("Build failed: VERSION changed during the build")

    size_mb = src.stat().st_size / (1024 * 1024)
    _deliver_pair(src, legacy, output)
    print(f"Version {version}, SHA256 {digest}")
    print(f"Done: {filename} and {LEGACY_EXE} in {output} ({size_mb:.1f} MB each)", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build TG Chat Manager for Windows.")
    parser.add_argument("--preview", action="store_true", help="Write both executables only to dist/ui-preview")
    preview = parser.parse_args(argv).preview
    root = Path(__file__).resolve().parent
    if not (root / "tools" / "check_exe.py").is_file():
        sys.exit("Build failed: missing tools/check_exe.py")
    version = _release_version(root)
    try:
        import customtkinter  # noqa: F401
    except ImportError as exc:
        sys.exit(f"Cannot import customtkinter ({exc}). Install requirements-build.txt.")
    output = root / "dist" / "ui-preview" if preview else root
    build = root / "build"
    build.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=build) as work:
        _build(root, Path(work), output, version)


if __name__ == "__main__":
    main()
