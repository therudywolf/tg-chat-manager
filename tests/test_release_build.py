# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Release checks with a synthetic checkout, fake builder and fake EXE bytes."""
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

import build_exe as builder

VERSION = "0.9.0-beta.4"
NAMES = ("TGChatManager.exe", "TGDeleter.exe")


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    root = tmp_path / "fake checkout"
    for folder in ("tools", "assets", "ui"):
        (root / folder).mkdir(parents=True)
    for name in NAMES:
        (root / name).write_bytes(b"old")
    (root / "VERSION").write_text(VERSION, encoding="utf-8")
    (root / "pyproject.toml").write_text('[project]\nversion = "0.9.0b4"', encoding="utf-8")
    for path in ("core.py", "ui/__init__.py"):
        (root / path).write_text(f'__version__ = "{VERSION}"', encoding="utf-8")
    (root / "tools/check_exe.py").touch()
    (root / "assets/icon.ico").touch()
    (root / "assets/icon.png").touch()
    fixed = SimpleNamespace(fileVersionMS=9, fileVersionLS=4, productVersionMS=9, productVersionLS=4)
    fields = [SimpleNamespace(name=name, val=VERSION) for name in ("FileVersion", "ProductVersion")]
    group = SimpleNamespace(name="StringFileInfo", kids=[SimpleNamespace(kids=fields)])
    data = SimpleNamespace(root=root, scans=[], status=0, builds=0, fixed=fixed, fields=fields)

    def fake_run(cmd, *, cwd=None):
        assert cmd[0] == sys.executable
        if cmd[1:3] == ["-m", "PyInstaller"]:
            assert cwd == root
            spec = Path(cmd[-1])
            assert spec.suffix == ".spec" and (spec.parent / "windowed_stderr.py").is_file()
            script = spec.read_text(encoding="utf-8")
            compile(script, "<spec>", "exec")
            assert "runtime_hooks=" in script and "windowed_stderr.py" in script
            data.builds += 1
            stage = Path(cmd[cmd.index("--distpath") + 1])
            stage.mkdir()
            (stage / NAMES[0]).write_bytes(b"new")
            return SimpleNamespace(returncode=0)
        assert Path(cmd[1]) == root / "tools/check_exe.py"
        exe = Path(cmd[2])
        assert exe.is_relative_to(root / "build")
        data.scans.append(exe.name)
        return SimpleNamespace(returncode=data.status if exe.name == NAMES[1] else 0)

    monkeypatch.setattr(builder, "__file__", str(root / "build_exe.py"))
    monkeypatch.setattr(builder, "subprocess", SimpleNamespace(run=fake_run))
    monkeypatch.setattr(builder, "_windows_version_file", lambda work, version: "fake-resource")
    monkeypatch.setattr(builder, "_read_version_info", lambda exe: SimpleNamespace(ffi=fixed, kids=[group]))
    return data


def assert_originals(root):
    assert [(root / name).read_bytes() for name in NAMES] == [b"old", b"old"]


@pytest.mark.parametrize("preview", [False, True])
def test_build_delivers_matching_inspected_pair(checkout, preview):
    builder.main(["--preview"] if preview else [])
    assert checkout.scans == list(NAMES)
    dest = checkout.root
    if preview:
        assert_originals(dest)
        dest = dest / "dist/ui-preview"
    assert [(dest / name).read_bytes() for name in NAMES] == [b"new", b"new"]


@pytest.mark.parametrize("status", [1, 2, 17])
def test_failed_second_inspection_keeps_both_old_files(checkout, status):
    checkout.status = status
    with pytest.raises(SystemExit) as exc:
        builder.main([])
    assert exc.value.code == status
    assert checkout.scans == list(NAMES)
    assert_originals(checkout.root)


@pytest.mark.parametrize("path", ["tools/check_exe.py", "pyproject.toml", "VERSION", "core.py", "ui/__init__.py"])
def test_bad_inputs_stop_before_pyinstaller(checkout, path):
    file = checkout.root / path
    if path == "tools/check_exe.py":
        file.unlink()
    else:
        file.write_text(file.read_text(encoding="utf-8").replace("4", "3"), encoding="utf-8")
    with pytest.raises(SystemExit, match="missing tools/check_exe.py|Version mismatch"):
        builder.main([])
    assert checkout.builds == 0
    assert_originals(checkout.root)


@pytest.mark.parametrize("field", ["fileVersionLS", "productVersionMS", "FileVersion", "ProductVersion"])
def test_bad_pe_metadata_keeps_old_files(checkout, field):
    if field[0].islower():
        setattr(checkout.fixed, field, 123)
    else:
        next(f for f in checkout.fields if f.name == field).val = "0.9.0-beta.3"
    with pytest.raises(SystemExit, match="mismatch"):
        builder.main([])
    assert_originals(checkout.root)


def test_corrupt_compatibility_copy_is_not_delivered(checkout, monkeypatch):
    monkeypatch.setattr(builder, "shutil", SimpleNamespace(copy2=lambda src, dest: dest.write_bytes(b"corrupt")))
    with pytest.raises(SystemExit, match="SHA256 mismatch"):
        builder.main([])
    assert_originals(checkout.root)


def test_locked_legacy_exe_restores_primary(checkout, monkeypatch):
    replace = Path.replace

    def replace_unless_locked(source, destination):
        if destination == checkout.root / NAMES[1]:
            raise PermissionError("locked")
        return replace(source, destination)

    monkeypatch.setattr(Path, "replace", replace_unless_locked)
    with pytest.raises(PermissionError, match="locked"):
        builder.main([])
    assert_originals(checkout.root)


def test_windowed_font_warning_keeps_existing_stderr(tmp_path, monkeypatch):
    hook = builder._windowed_hook(tmp_path)
    original = sys.stderr
    runpy.run_path(hook)
    assert sys.stderr is original
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stderr", None)
        runpy.run_path(hook)
        with sys.stderr as stream:
            stream.write("synthetic font warning")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PE resource")
def test_windows_version_resource_round_trip(tmp_path):
    vi = pytest.importorskip("PyInstaller.utils.win32.versioninfo")
    path = builder._windows_version_file(tmp_path, VERSION)
    raw = vi.load_version_info_from_text_file(path).toRaw()
    info = vi.VSVersionInfo()
    info.fromRaw(raw)
    builder._check_version_info(info, VERSION)


@pytest.mark.parametrize("python,pillow", [("3.10", "12.3.0"), ("3.12", "13.0.0"), ("3.13", "13.0.0")])
def test_pins_match_project(python, pillow):
    root = Path(__file__).resolve().parents[1]
    config = builder.tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    project = config["project"]
    pins = {}
    for filename in ("requirements.txt", "requirements-test.txt", "requirements-build.txt"):
        for line in (root / filename).read_text(encoding="utf-8").splitlines():
            if not line or line.startswith(("#", "-r ")):
                continue
            req = Requirement(line)
            if req.marker and not req.marker.evaluate({"python_version": python}):
                continue
            name = canonicalize_name(req.name)
            spec, = req.specifier
            assert spec.operator == "==" and "*" not in spec.version
            assert pins.setdefault(name, spec.version) == spec.version
    assert pins["pillow"] == pillow
    extras = project["optional-dependencies"]
    for text in project["dependencies"] + extras["dev"] + extras["build"] + config["build-system"]["requires"]:
        req = Requirement(text)
        if not req.marker or req.marker.evaluate({"python_version": python}):
            assert str(req.specifier) == "==" + pins[canonicalize_name(req.name)]
