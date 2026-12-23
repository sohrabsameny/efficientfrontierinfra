"""Entry point for Streamlit Community Cloud (and ``streamlit run streamlit_app.py``).

Community Cloud runs this file from the repository root. It puts ``src`` on the import path, so the
package needs no installation step, and starts the app in public mode unless the
``EFRONTIER_APP_MODE`` environment variable says otherwise (see ``src/efrontier/webapp/state.py``).

Community Cloud also pulls new commits into the running server, and this file runs again on every
page view while modules imported before stay in memory. When the package's source files have
changed since they were imported, those modules are dropped here, so the new code is imported
whole instead of new pages meeting old modules.
"""

import hashlib
import os
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
os.environ.setdefault("EFRONTIER_APP_MODE", "public")


def _source_signature() -> str:
    digest = hashlib.sha1()
    for path in sorted((SRC / "efrontier").rglob("*")):
        if path.suffix not in (".py", ".js", ".css", ".md", ".json", ".woff2", ".ttf", ".otf"):  # texts and fonts are read once, like code
            continue
        stat = path.stat()
        digest.update(f"{path}:{stat.st_mtime_ns}:{stat.st_size}".encode())
    return digest.hexdigest()


_signature = _source_signature()
_loaded = sys.modules.get("efrontier")
if _loaded is not None and getattr(_loaded, "_source_signature", _signature) != _signature:
    for _name in [m for m in sys.modules if m == "efrontier" or m.startswith("efrontier.")]:
        del sys.modules[_name]

import efrontier  # noqa: E402

efrontier._source_signature = _signature

from efrontier.webapp.app import main  # noqa: E402

main()
