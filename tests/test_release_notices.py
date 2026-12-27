# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# TG Chat Manager - Telegram messages, members and exports
# Required Notice: Copyright (c) 2026 Rudy Wolf (https://github.com/therudywolf)
# Required Notice: Original project: https://github.com/therudywolf/tg-chat-manager
# Licensed under the PolyForm Noncommercial License 1.0.0; see the LICENSE file.

"""Offline checks for third-party files and the rebuild archive."""
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
import zipfile

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

from tools import release_notices as rn


def test_windows_notice_packages_are_pinned_without_test_dependencies():
    root = Path(__file__).resolve().parents[1]
    environment = {"sys_platform": "win32", "python_version": "3.12"}
    pins = set()
    for filename in ("requirements.txt", "requirements-build.txt"):
        for line in (root / filename).read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith(("#", "-r ")):
                continue
            req = Requirement(line)
            if not req.marker or req.marker.evaluate(environment):
                spec, = req.specifier
                assert spec.operator == "==" and "*" not in spec.version
                pins.add(canonicalize_name(req.name))
    assert {canonicalize_name(name) for name in rn.PACKAGES} <= pins


def package_file(path, data):
    class Entry(PurePosixPath):
        def read_binary(self):
            return data

    entry = Entry(path)
    entry.hash = SimpleNamespace(mode="sha256", value=urlsafe_b64encode(sha256(data).digest()).decode().rstrip("="))
    return entry


def test_rebuild_ignores_machine_and_session_files(tmp_path):
    sources = {}
    dist = SimpleNamespace(files=[package_file("pyrogram/" + n, b"demo") for n in (
        "__init__.py", "api/functions.py", "py.typed", "secret.session", "config.json",
        "__pycache__/api.pyc", "example.log",
    )])
    rn.add_source(sources, dist, "pyrogram")
    assert set(sources) == {"app/pyrogram/__init__.py", "app/pyrogram/api/functions.py", "app/pyrogram/py.typed"}
    rn.write_kit(tmp_path, "Notices", sources)
    with zipfile.ZipFile(tmp_path / "REBUILD.zip") as kit:
        assert all(kit.read(name) == data for name, data in sources.items())
    assert (tmp_path / "THIRD_PARTY_LICENSES.txt").read_text() == "Notices"


def test_notice_integrity_and_missing_file():
    entry = package_file("sample.dist-info/LICENSE", b"sample licence")
    dist = SimpleNamespace(name="sample", files=[entry])
    assert rn.package_files(dist, ["LICENSE"])["LICENSE"] == b"sample licence"
    with pytest.raises(ValueError, match="Missing"):
        rn.package_files(dist, ["LICENSE", "NOTICE"])
    entry.hash.value = "changed"
    with pytest.raises(ValueError, match="RECORD mismatch"):
        rn.package_files(dist, ["LICENSE"])


def test_only_safe_paths_may_be_packaged():
    dist = SimpleNamespace(files=[package_file("pystray/../../other.py", b"demo")])
    with pytest.raises(ValueError, match="Unexpected source path"):
        rn.add_source({}, dist, "pystray")
