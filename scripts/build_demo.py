"""Puts the web page together in _site: the page, the real rules and Python for the browser.

python scripts/build_demo.py          build
python scripts/build_demo.py --serve  build, and open it on http://localhost:8124
"""

import base64
import functools
import hashlib
import http.server
import io
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
OUT = ROOT / "_site"
PYODIDE = "https://registry.npmjs.org/pyodide/-/pyodide-314.0.8.tgz"
# The same checksum that npm uses. Another file than the one I tested stops the build.
SHA512 = "74Wq1kXOC+CCEzAfxuRAO701nAcCMLjf8NrwvWpu8S41dVMXwXmLQ05dYB+F4e46AdnGo0oq7YHSVUpHsoarLQ=="
NEEDED = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip")
NEEDED += ("pyodide-lock.json",)
# Only what the web page uses
PROGRAM = ("leavers/__init__.py", "leavers/errors.py", "leavers/process.py", "leavers/validate.py")
PROGRAM += ("demo_site/__init__.py", "demo_site/playground.py", "demo_site/server.py")
PROGRAM += ("data/employees.csv", "data/leavers.csv")


def get_python() -> None:
    folder = OUT / "pyodide"
    checksum = folder / "checksum.txt"
    if checksum.exists() and checksum.read_text() == SHA512:
        return
    with urllib.request.urlopen(PYODIDE, timeout=60) as answer:
        data = answer.read()
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != SHA512:
        raise SystemExit("Pyodide does not have the expected checksum")
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as package:
        for name in NEEDED:
            (folder / name).write_bytes(package.extractfile(f"package/{name}").read())
    checksum.write_text(SHA512)  # last, so a download that was cut off is never used


def build() -> None:
    get_python()
    for old in OUT.iterdir():  # files that have been removed from site/ must also go away here
        if old.name != "pyodide":
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    shutil.copytree(ROOT / "site", OUT, dirs_exist_ok=True)
    with zipfile.ZipFile(OUT / "program.zip", "w", zipfile.ZIP_DEFLATED) as package:
        for name in PROGRAM:
            package.write(ROOT / name, name)


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = http.server.SimpleHTTPRequestHandler.extensions_map | {
        ".mjs": "text/javascript",
        ".js": "text/javascript",
        ".wasm": "application/wasm",
    }

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    build()
    print("Built _site")
    if "--serve" in sys.argv:
        print("http://localhost:8124")
        address = ("127.0.0.1", 8124)
        handler = functools.partial(Handler, directory=OUT)
        http.server.ThreadingHTTPServer(address, handler).serve_forever()
