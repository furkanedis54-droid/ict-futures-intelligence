"""Start the local FastAPI dashboard."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
_SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from adapters.web_api import create_app

app = create_app()

if __name__ == "__main__":
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit("Install fastapi and uvicorn to run the dashboard") from exc
    uvicorn.run(app, host="127.0.0.1", port=8000)
