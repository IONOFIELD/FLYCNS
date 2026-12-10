"""
Windows platform layer. flycns runs on Windows; this module is the one place that knows it.

  console()            UTF-8 output and colour in the Windows console, also when output is piped
  codegen_target()     the simulation engine: compiled ("cython", needs the free Microsoft C++
                       Build Tools) when a compiler works, else pure-Python ("numpy", slower,
                       same equations). FLYCNS_CODEGEN=cython|numpy forces one.
  neuprint_token()     the neuPrint token: NEUPRINT_TOKEN, else the operating system's credential store
                       (Windows Credential Manager) through the optional `keyring` package, else the
                       legacy plain-text file %USERPROFILE%\\.neuprint_token, with a warning
  save_token()         stores the token in the credential store. The legacy file is only ever read
                       (robustly: a file written by PowerShell's `echo > file` is UTF-16), never written
  token_setup()        setup's token step: find, ask for, store, or move the token
  keep_awake()         stop Windows sleeping during a long run (released when the process exits)
  open_path(p)         open a file or URL with its default Windows app
  unencoded_text_io()  finds text file I/O without an explicit encoding (used by the tests: on
                       Windows such I/O defaults to cp1252 and breaks on characters like é or —)
"""
import ast
import os
import sys
from pathlib import Path

try:                        # optional (requirements-optional.txt): the operating system's credential store.
    import keyring          # Not in requirements.lock: the reference environment does not need it
except ImportError:
    keyring = None

TOKEN_FILE = Path.home() / ".neuprint_token"        # legacy plain-text location: read, never written
KEYRING_SERVICE, KEYRING_USER = "flycns", "neuprint_token"
OPTIONAL_REQUIREMENTS = Path(__file__).resolve().parents[1] / "requirements-optional.txt"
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


def store_name():
    return "Windows Credential Manager" if os.name == "nt" else "the system keyring"


def _store_get():
    """The token from the credential store, or '' if keyring is not installed, has no usable backend
    (for example a server without a desktop session), or holds no token. Never raises."""
    if keyring is None:
        return ""
    try:
        return "".join((keyring.get_password(KEYRING_SERVICE, KEYRING_USER) or "").split())
    except Exception:
        return ""


def _file_get():
    """The token from the legacy plain-text file, or ''. Handles UTF-8, UTF-8 with BOM and the UTF-16 that
    PowerShell 5's `echo x > file` writes."""
    if not TOKEN_FILE.exists():
        return ""
    raw = TOKEN_FILE.read_bytes()
    for enc in ("utf-16", "utf-8-sig") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "utf-16"):
        try:
            return "".join(raw.decode(enc).split())
        except UnicodeDecodeError:
            continue
    return ""


def legacy_warning():
    """What is said when the token comes from the plain-text file. Never contains the token."""
    why = ("the optional `keyring` package is not installed" if keyring is None else
           f"{store_name()} holds no token (or cannot be reached)")
    setup = "setup.cmd" if os.name == "nt" else "python3 scripts/setup.py"
    return (f"[token] WARNING: the neuPrint token was read from the plain-text file {TOKEN_FILE}\n"
            f"        ({why}). That file is a legacy location: it is still read, never written.\n"
            f"        Run {setup} to move the token into {store_name()}.")


def token_source(warn=True):
    """(source, token): source is 'env' (NEUPRINT_TOKEN), 'keyring' (the credential store), 'file' (the legacy
    plain-text file; the warning is printed once per process unless warn=False) or '' when there is none."""
    tok = os.environ.get("NEUPRINT_TOKEN", "").strip()
    if tok:
        return "env", tok
    tok = _store_get()
    if tok:
        return "keyring", tok
    tok = _file_get()
    if tok:
        if warn and not _DONE.get("legacy_warning"):
            _DONE["legacy_warning"] = True
            print(legacy_warning(), file=sys.stderr, flush=True)
        return "file", tok
    return "", ""


def neuprint_token():
    """The neuPrint token, or '' if none: NEUPRINT_TOKEN, else the credential store (if `keyring` is installed),
    else the legacy plain-text file, with a warning."""
    return token_source()[1]


def save_token(token):
    """Store the token in the operating system's credential store and read it back. Returns True if it is
    there afterwards; False if keyring is not installed or the store cannot be used. Never writes a file."""
    data = "".join(token.split())
    if keyring is None or not data:
        return False
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, data)
    except Exception:
        return False
    return _store_get() == data


def forget_token():
    """Remove the token from the credential store (the legacy file is left alone). True if none is left."""
    if keyring is None:
        return True
    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)
    except Exception:
        pass
    return not _store_get()


def restrict_token_file(path=None):
    """Make the legacy token file readable by the current user only (its content is not touched).
    Returns (ok, why). Safe to repeat."""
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


def _ask_yes(question, default=True):
    ans = input(f"{question} {'[Y/n]' if default else '[y/N]'} ").strip().lower()
    return default if not ans else ans.startswith("y")


def install_keyring():
    """pip-install the optional `keyring` package into this environment, without moving any pinned package
    (the lock is passed as a constraint where the environment is the pinned one). True if it then imports."""
    global keyring
    import importlib
    import subprocess
    cmd = [sys.executable, "-m", "pip", "install", "-q", "-r", str(OPTIONAL_REQUIREMENTS)]
    lock = OPTIONAL_REQUIREMENTS.with_name("requirements.lock")
    if sys.version_info >= (3, 12) and lock.exists():        # scripts/setup.py pins from Python 3.12
        cmd += ["-c", str(lock)]
    if subprocess.run(cmd).returncode != 0:
        return False
    try:
        importlib.invalidate_caches()
        keyring = importlib.import_module("keyring")
    except ImportError:
        keyring = None
    return keyring is not None


def token_setup(quiet=False):
    """Setup's token step. Finds the token; if there is none, asks for it once and stores it in the credential
    store; if it is only in the legacy plain-text file, offers to move it. Offers to install `keyring` when it
    is missing. quiet: never prompt (CI, unattended runs). Returns a process exit code."""
    setup = ".\\setup.cmd" if os.name == "nt" else "python3 scripts/setup.py"
    say = lambda m="": print(m, flush=True)                                # noqa: E731
    src, tok = token_source(warn=False)

    def have_store():
        if keyring is not None:
            return True
        if quiet:
            return False
        say(f"  The token is kept in {store_name()}, which needs the small optional package `keyring`.")
        if not _ask_yes("  Install keyring now? (it is not part of the pinned reference environment)"):
            return False
        ok = install_keyring()
        say("  installed" if ok else "  keyring could not be installed; see the messages above")
        return ok

    if src == "env":
        say("  found (the NEUPRINT_TOKEN environment variable)")
        return 0
    if src == "keyring":
        say(f"  found ({store_name()})")
        if TOKEN_FILE.exists() and not quiet and _ask_yes(
                f"  A legacy plain-text copy still exists at {TOKEN_FILE}. Delete it?", default=False):
            TOKEN_FILE.unlink()
            say("  deleted")
        return 0
    if src == "file":
        say(f"  found (legacy plain-text file {TOKEN_FILE})")
        ok, why = restrict_token_file()       # a file saved before this check existed may be readable by others
        if not ok:
            say(f"  WARNING: could not restrict {TOKEN_FILE} to your user only: {why}")
        if quiet or not have_store():
            print(legacy_warning(), file=sys.stderr, flush=True)
            return 0
        if _ask_yes(f"  Move the token into {store_name()} and delete the plain-text file?"):
            if save_token(tok):
                TOKEN_FILE.unlink()
                say(f"  moved to {store_name()}; the file is deleted")
            else:
                say(f"  WARNING: {store_name()} did not accept the token; the file is kept and still used")
        return 0
    if quiet:
        say(f"  no token found; run {setup} once by hand to store it, or set NEUPRINT_TOKEN")
        return 1
    say("  The connectome is downloaded from neuPrint, which needs a free personal token:")
    say("    1. open https://neuprint.janelia.org and log in with Google")
    say("    2. click your account (top right), then Account, and copy the token")
    if not have_store():
        say("  Without keyring the token cannot be stored (flycns no longer writes it to a plain-text file).")
        say(f"  Either run {setup} again and accept, or set the NEUPRINT_TOKEN environment variable before")
        say(f"  running {setup}.")
        return 1
    import getpass
    tok = getpass.getpass("  paste the token here (it will not be shown) and press Enter: ")
    if len("".join(tok.split())) < 40:
        say(f"  that does not look like a token; run {setup} again")
        return 1
    if not save_token(tok):
        say(f"  {store_name()} did not accept the token. Set the NEUPRINT_TOKEN environment variable instead,")
        say(f"  then run {setup} again.")
        return 1
    say(f"  stored in {store_name()}")
    return 0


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
