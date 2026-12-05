"""Run the SENTORA backend: python -m sentora"""

import os

from sentora.config import load_env

import uvicorn

if __name__ == "__main__":
    load_env()
    uvicorn.run("sentora.api:app", host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8000")), log_level="warning")
