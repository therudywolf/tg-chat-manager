# Third-party components

TG Chat Manager itself is under the PolyForm Noncommercial License 1.0.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)). The Windows executables include the components below under their own terms. They both use the same code. Keep the following files with either executable when redistributing it.

- `THIRD_PARTY_LICENSES.txt` contains the bundled notices and licence texts, including the Microsoft conditions from CPython's Windows distribution.
- `REBUILD.zip` contains the application source needed for rebuilding, unmodified Python sources for Pyrogram and pystray, their notices, and instructions. The archive excludes settings, login sessions, chat data and developer files.
- `WINDOWS.txt` contains the Windows build terms and update instructions.
- `LICENSE` and `NOTICE` apply to TG Chat Manager itself. The project licence does not replace third-party licences.

| Component | Used for | Licence |
|---|---|---|
| [Pyrogram](https://github.com/pyrogram/pyrogram) | Telegram (MTProto) client | LGPL-3.0-or-later |
| [pystray](https://github.com/moses-palmer/pystray) | system-tray icon | LGPL-3.0-or-later |
| [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) | interface widgets | MIT, including the project notice for its shapes font. See the metadata explanation below. |
| Roboto Regular and Medium | fonts bundled with CustomTkinter | Apache-2.0 |
| [Pillow](https://github.com/python-pillow/Pillow) | images, icon | MIT-CMU |
| [python-dotenv](https://github.com/theskumar/python-dotenv) | reads an old `.env` once, on migration | BSD-3-Clause |
| darkdetect (CustomTkinter) | system light/dark theme | BSD-3-Clause |
| pyaes (Pyrogram) | AES fallback without TgCrypto | MIT |
| PySocks (Pyrogram) | proxy support | BSD |
| six (pystray) | Python 2/3 helpers | MIT |
| packaging (CustomTkinter) | version parsing | Apache-2.0 OR BSD-2-Clause |
| typing_extensions | typing compatibility | PSF-2.0 |
| CPython 3.12.10, Tcl/Tk, OpenSSL, libffi | runtime inside the `.exe` | PSF-2.0, Tcl/Tk (BSD-style), Apache-2.0, MIT and incorporated notices |
| SQLite 3.49.1 and liblzma (XZ 5.2.5) | CPython database and compression support | Public domain, see upstream notices in the licence bundle |
| Microsoft VC runtime 14.42.34438.0 | CPython for Windows | Microsoft distribution conditions in the Windows Python licence |
| PyInstaller bootloader | starts the `.exe` | GPL-2.0-or-later with the Bootloader exception, which allows any licence for the program it packs |
| [TgCrypto](https://github.com/pyrogram/tgcrypto) (optional, not in `requirements.txt`) | faster Telegram crypto | LGPL-3.0-or-later |

## Package and runtime provenance

CustomTkinter 6.0.0 has a stale CC0 field in [setup.cfg](https://github.com/TomSchimansky/CustomTkinter/blob/v6.0.0/setup.cfg). We retain the full [MIT notice](https://github.com/TomSchimansky/CustomTkinter/blob/v6.0.0/LICENSE) from the distribution. The shapes font is a [CustomTkinter drawing asset](https://github.com/TomSchimansky/CustomTkinter/blob/v6.0.0/customtkinter/windows/widgets/core_rendering/ctk_canvas.py). The two Roboto font files have separate Apache 2.0 notices.

The Windows build uses the runtime DLLs from the matching CPython distribution. [Windows 10 and 11 provide the UCRT](https://learn.microsoft.com/en-us/cpp/windows/universal-crt-deployment), so the application does not redistribute UCRT or API-set forwarders. The [CPython Windows terms](https://github.com/python/cpython/blob/v3.12.10/PC/crtlicense.txt) apply to Microsoft's distributable code. The [CPython build inputs](https://github.com/python/cpython/blob/v3.12.10/PCbuild/get_externals.bat) identify the versions of [SQLite](https://www.sqlite.org/copyright.html) and [XZ](https://github.com/python/cpython-source-deps/blob/xz-5.2.5/COPYING). Pillow carries its own component notices.

## The LGPL libraries

Pyrogram and pystray are used under LGPL-3.0-or-later. Their full notices and the GNU GPL and LGPL texts are in `THIRD_PARTY_LICENSES.txt`. To replace a library or debug a modified copy, follow `REBUILD.md` in `REBUILD.zip`. You can run the Python source directly or rebuild the Windows program from the supplied source and your modified library.
