# TG Chat Manager · Rebuilding with modified libraries

The `app/` folder contains the application files used to build the Windows executables. It also contains
the Python source of Pyrogram and pystray copied from the installed packages without editing. See
`notices/` for the upstream licence files and `app/THIRD_PARTY_LICENSES.txt` for component notices.
The application's own terms are in `app/LICENSE` and `app/NOTICE`. The library sources retain their
own LGPL terms. Keep these files together.

## Run or rebuild on Windows x64

1. Unpack this archive to a new, writable directory. Use CPython 3.12.10 for Windows x64 with Tk.
2. Open PowerShell in `app` and run the following commands. The first dependency install requires
   access to the pinned packages or a separate local wheel directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe script.py --version
```

3. Edit or replace `app/pyrogram/` or `app/pystray/` with an interface-compatible version. Both
   packages are pure Python. The folders next to `script.py` take precedence over the installed copies.
   Check the actual paths from the `app` directory before rebuilding.

```powershell
.\.venv\Scripts\python.exe -c "import core, pyrogram, pystray; print(pyrogram.__file__, pystray.__file__)"
.\.venv\Scripts\python.exe build_exe.py
```

4. The build checks both names and writes `TGChatManager.exe` and `TGDeleter.exe` in `app/`.
   To run from source, use `.\.venv\Scripts\python.exe script.py`. Use a separate test folder
   and test data for any modified build. It has its own checksum and does not inherit a signature.

The generated executables are not expected to be byte-for-byte identical between builds.
Review notices again if you change the bundled versions.
