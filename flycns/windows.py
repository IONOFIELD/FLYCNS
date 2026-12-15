"""
Windows platform layer. flycns runs on Windows; this module is the one place that knows it.

  console()            UTF-8 output and colour in the Windows console, also when output is piped
  codegen_target()     the simulation engine: compiled ("cython", needs the free Microsoft C++
                       Build Tools) when a compiler works, else pure-Python ("numpy", slower,
                       same equations). FLYCNS_CODEGEN=cython|numpy forces one.
  neuprint_token()     the neuPrint token from NEUPRINT_TOKEN, else NEUPRINT_APPLICATION_CREDENTIALS,
                       else the OS keychain (service neuprint.janelia.org, username token), else the
                       legacy %USERPROFILE%\\.neuprint_token file (read only, with a deprecation warning).
                       A missing keyring package or keychain backend is skipped. The legacy file is
                       still read in UTF-8, UTF-8 with BOM, or the UTF-16 PowerShell's `echo > file` writes.
  save_token()         stores the token in that OS keychain. It never writes the token to disk.
  restrict_token_file()  if a legacy token file is still present, makes it readable by the current user only
  keep_awake()         stop Windows sleeping during a long run (released when the process exits)
  open_path(p)         open a file or URL with its default Windows app
  unencoded_text_io()  finds text file I/O without an explicit encoding (used by the tests: on
                       Windows such I/O defaults to cp1252 and breaks on characters like é or —)
"""
import ast
import os
import sys
from pathlib import Path

TOKEN_FILE = Path.home() / ".neuprint_token"
# Same order as REACT-EEG fly-assets: FLYCNS's variable, then the one neuprint-python reads.
TOKEN_ENV_VARS = ("NEUPRINT_TOKEN", "NEUPRINT_APPLICATION_CREDENTIALS")
KEYCHAIN_SERVICE = "neuprint.janelia.org"
KEYCHAIN_USERNAME = "token"
_DONE = {}


def console():
    """Make stdout/stderr UTF-8 (with replacement, never crashing on a glyph) and enable ANSI
    colour in the Windows console. Child processes inherit UTF-8 mode. Idempotent."""
    if _DONE.get("console"):
        return
    _DONE["console"] = True
    os.environ.setdefault("PYTHONUTF8", "1")        # children start in UTF-8 mode
    for stream in (sys.stdout, sys.stderr):
        try:
            if (stream.encoding or "").lower().replace("-", "") != "utf8":
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if os.name == "nt":
        try:   # ENABLE_VIRTUAL_TERMINAL_PROCESSING so \033[...m colour codes render
            import ctypes
            k32 = ctypes.windll.kernel32
            for handle_id in (-11, -12):            # stdout, stderr
                h = k32.GetStdHandle(handle_id)
                mode = ctypes.c_uint32()
                if k32.GetConsoleMode(h, ctypes.byref(mode)):
                    k32.SetConsoleMode(h, mode.value | 0x0004)
        except Exception:
            pass


def codegen_target():
    """'cython' (compiled, fast) if a C++ compiler works, else 'numpy' (pure Python, slower).
    Both run the same equations; tests/unit.py checks they give identical spikes."""
    if "codegen" in _DONE:
        return _DONE["codegen"]
    forced = os.environ.get("FLYCNS_CODEGEN", "").strip().lower()
    if forced in ("cython", "numpy"):
        target = forced
    else:
        try:
            from brian2.codegen.runtime.cython_rt import CythonCodeObject
            target = "cython" if CythonCodeObject.is_available() else "numpy"
        except Exception:
            target = "numpy"
        if target == "numpy":
            print("[engine] no working C++ compiler found: using the pure-Python engine (same results, slower).\n"
                  "         For full speed install the free Microsoft C++ Build Tools: run setup.cmd again.",
                  file=sys.stderr, flush=True)
    _DONE["codegen"] = target
    return target


def _keychain_token():
    """Token from the OS keychain, or None when keyring is missing, has no backend, or holds nothing.
    Any failure here is skipped so lookup can continue; the token is never written."""
    try:
        import keyring
    except ImportError:
        return None
    try:
        value = keyring.get_password(KEYCHAIN_SERVICE, KEYCHAIN_USERNAME)
    except Exception:
        return None
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _read_token_file(path):
    """Decode a legacy token file. UTF-8, UTF-8 with BOM, and the UTF-16 PowerShell 5 writes for
    `echo token > file`. Returns '' if the file is missing or unreadable. Does not create or modify it."""
    path = Path(path)
    if not path.exists():
        return ""
    raw = path.read_bytes()
    for enc in ("utf-16", "utf-8-sig") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "utf-16"):
        try:
            return "".join(raw.decode(enc).split())
        except UnicodeDecodeError:
            continue
    return ""


def lookup_token():
    """(token, source). source is an environment-variable name, 'keyring', 'file', or ''.

    Order: NEUPRINT_TOKEN, NEUPRINT_APPLICATION_CREDENTIALS, the OS keychain, then the legacy file.
    The file is read only, and reading it prints a deprecation warning. A missing keyring package or
    keychain backend is not an error."""
    for name in TOKEN_ENV_VARS:
        tok = os.environ.get(name, "").strip()
        if tok:
            return tok, name
    cached = _keychain_token()
    if cached:
        return cached, "keyring"
    tok = _read_token_file(TOKEN_FILE)
    if not tok:
        return "", ""
    print("[token] WARNING: reading the neuPrint token from "
          f"{TOKEN_FILE} is deprecated. It is read only and is no longer written. "
          "Set NEUPRINT_TOKEN or NEUPRINT_APPLICATION_CREDENTIALS, or store it in the OS keychain "
          f"(service {KEYCHAIN_SERVICE}, username {KEYCHAIN_USERNAME}).",
          file=sys.stderr, flush=True)
    return tok, "file"


def neuprint_token():
    """Token from NEUPRINT_TOKEN, else NEUPRINT_APPLICATION_CREDENTIALS, else the OS keychain
    (service neuprint.janelia.org, username token), else the legacy token file. The file is read
    only and prints a deprecation warning. A missing keyring package or keychain backend is skipped.
    Returns '' if none."""
    return lookup_token()[0]


def _scrub(message, secret):
    """Drop the token if a keychain backend echoed it into an error string."""
    if secret and message and secret in message:
        return message.replace(secret, "[redacted]")
    return message


def save_token(token, path=None):
    """Store the token in the OS keychain (service neuprint.janelia.org, username token).

    Never writes the token to disk. `path` is the old token-file argument and is ignored, so a caller
    cannot create that file by passing one. Raises RuntimeError when keyring is not installed or the
    keychain backend refuses the write; the message does not contain the token. Returns the keychain
    service name."""
    del path
    data = "".join(str(token).split())
    if not data:
        raise RuntimeError("refusing to store an empty neuPrint token; nothing was written to disk")
    try:
        import keyring
    except ImportError:
        raise RuntimeError("keyring is not installed, so the neuPrint token was not saved and was not "
                           "written to disk. Set NEUPRINT_TOKEN, or install keyring.") from None
    try:
        keyring.set_password(KEYCHAIN_SERVICE, KEYCHAIN_USERNAME, data)
    except Exception as e:
        detail = _scrub(str(e), data)[:200]
        raise RuntimeError("the OS keychain refused the neuPrint token "
                           f"({type(e).__name__}: {detail}); it was not written to disk") from None
    return KEYCHAIN_SERVICE


def restrict_token_file(path=None):
    """Make the token file readable by the current user only. Returns (ok, why). Safe to repeat."""
    path = Path(path or TOKEN_FILE)
    if not path.exists():
        return True, "no token file"
    if os.name != "nt":
        try:
            os.chmod(path, 0o600)
            return (path.stat().st_mode & 0o077) == 0, "mode is not 0600"
        except OSError as e:
            return False, str(e)
    import subprocess
    user = os.environ.get("USERNAME", "")
    if not user:
        return False, "USERNAME is not set"
    who = f"{os.environ['USERDOMAIN']}\\{user}" if os.environ.get("USERDOMAIN") else user
    r = subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", f"{who}:F"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode == 0, (r.stdout + r.stderr).strip()[:200]


def load_token_into_env():
    """So every child process (the fetch scripts) sees the token without the user exporting it."""
    tok = neuprint_token()
    if tok:
        os.environ["NEUPRINT_TOKEN"] = tok
    return bool(tok)


def keep_awake():
    """Ask Windows not to sleep while this process runs (ES_CONTINUOUS | ES_SYSTEM_REQUIRED).
    Released automatically when the process exits. No-op elsewhere."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001))
    except Exception:
        return False


def open_path(target):
    """Open a file with its default Windows app, or a URL in the default browser."""
    target = str(target)
    if target.startswith(("http://", "https://")):
        import webbrowser
        webbrowser.open(target)
    elif os.name == "nt":
        os.startfile(target)                        # noqa: S606  (Windows only)
    else:
        import webbrowser
        webbrowser.open(Path(target).resolve().as_uri())


def open_text(path):
    """Open a text or Markdown file for reading: Notepad on Windows, which always exists."""
    if os.name == "nt":
        import subprocess
        subprocess.Popen(["notepad.exe", str(path)])
    else:
        open_path(path)


def _binary_mode(node):
    """True if an open() mode is certainly binary: a constant with 'b', or a conditional whose
    branches are both binary ("ab" if resume else "wb")."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str) and "b" in node.value
    if isinstance(node, ast.IfExp):
        return _binary_mode(node.body) and _binary_mode(node.orelse)
    return False


def unencoded_text_io(source):
    """(end_line, end_col_byte, has_args) for every text-mode read_text/write_text/open call
    in `source` with no encoding= argument."""
    hits = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or any(k.arg == "encoding" for k in node.keywords):
            continue
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in ("read_text", "write_text"):
            pass                                                    # always text mode
        elif isinstance(f, ast.Name) and f.id == "open":            # builtin open(path, mode)
            mode = node.args[1] if len(node.args) >= 2 else next(
                (k.value for k in node.keywords if k.arg == "mode"), None)
            if _binary_mode(mode):
                continue                                            # binary: no encoding
        else:
            continue
        hits.append((node.end_lineno, node.end_col_offset, bool(node.args or node.keywords)))
    return hits
