"""Run the SENTORA backend: python -m sentora"""

import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("sentora.api:app", host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8000")), log_level="warning")
