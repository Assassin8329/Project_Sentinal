"""Run the SENTORA backend: python -m sentora"""

import os
import sys

from sentora.config import load_env

import uvicorn

if __name__ == "__main__":
    load_env()
    if "--fresh" in sys.argv:  # start with a clean incident history
        from sentora.runtime.backend import ROOT
        for name in ("sentora.db", "sentora.db-journal"):
            (ROOT / ".runtime" / name).unlink(missing_ok=True)
    uvicorn.run("sentora.api:app", host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8000")), log_level="warning")
