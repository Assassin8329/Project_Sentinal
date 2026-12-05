"""Publish this repo to a Hugging Face Space (Docker SDK). Run it yourself: it uses YOUR token.

    set HF_TOKEN=hf_...            (PowerShell: $env:HF_TOKEN = "hf_...")
    python scripts/deploy_huggingface.py <your-hf-username>/<space-name>

Create the Space first (huggingface.co/new-space, SDK = Docker, visibility = Public).
Then add secrets in Space Settings: OPENROUTER_API_KEY, SENTORA_API_TOKEN.
The token is only read from the environment and never written to disk or printed.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTMATTER = "---\ntitle: SENTORA\nemoji: 🛡️\ncolorFrom: blue\ncolorTo: gray\nsdk: docker\napp_port: 8000\npinned: false\n---\n\n"


def run(*cmd, cwd=None):
    subprocess.run(cmd, cwd=cwd, check=True)


def main() -> int:
    if len(sys.argv) != 2 or "/" not in sys.argv[1]:
        print(__doc__)
        return 2
    space, token = sys.argv[1], os.environ.get("HF_TOKEN")
    if not token:
        print("Set HF_TOKEN first (see the usage above).")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        tar = Path(tmp) / "src.tar"
        work = Path(tmp) / "space"
        work.mkdir()
        run("git", "archive", "--format=tar", "-o", str(tar), "HEAD", cwd=ROOT)  # tracked files only: no .env, no .runtime
        run("tar", "-xf", str(tar), "-C", str(work))
        readme = work / "README.md"
        readme.write_text(FRONTMATTER + readme.read_text(encoding="utf-8"), encoding="utf-8")
        run("git", "init", "-q", "-b", "main", cwd=work)
        run("git", "add", "-A", cwd=work)
        run("git", "-c", "user.name=deploy", "-c", "user.email=deploy@localhost", "commit", "-q", "-m", "Deploy SENTORA", cwd=work)
        url = f"https://user:{token}@huggingface.co/spaces/{space}"
        run("git", "push", "-q", "--force", url, "main", cwd=work)
    print(f"Pushed. Build logs and the app: https://huggingface.co/spaces/{space}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
