"""Entry point for Streamlit Community Cloud (and ``streamlit run streamlit_app.py``).

Community Cloud runs this file from the repository root. It puts ``src`` on the import path, so the
package needs no installation step, and starts the app in public mode unless the
``EFRONTIER_APP_MODE`` environment variable says otherwise (see ``src/efrontier/webapp/state.py``).
"""

import os
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
os.environ.setdefault("EFRONTIER_APP_MODE", "public")

from efrontier.webapp.app import main  # noqa: E402

main()
