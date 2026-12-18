"""Create (or update) the hosting-test Space on ZeroGPU and upload the app.

Needs a Hugging Face login first:  hf auth login   (token with write access)
Usage:
  python deploy.py            # private Space (default)
  python deploy.py --public   # public Space
  python deploy.py --delete   # remove the test Space when finished
"""

import sys
from pathlib import Path

from huggingface_hub import HfApi

HERE = Path(__file__).parent
NAME = "trialcite-hosting-test"
FILES = ["app.py", "requirements.txt", "README.md"]

api = HfApi()
user = api.whoami()["name"]
repo_id = f"{user}/{NAME}"
url = f"https://{user.lower().replace('_', '-')}-{NAME}.hf.space"

if "--delete" in sys.argv:
    api.delete_repo(repo_id, repo_type="space")
    print(f"Deleted Space {repo_id}")
    sys.exit(0)

private = "--public" not in sys.argv
print(f"Account: {user}\nSpace:   {repo_id} (private={private})")

try:
    api.create_repo(
        repo_id,
        repo_type="space",
        space_sdk="gradio",
        space_hardware="zero-a10g",
        private=private,
        exist_ok=True,
    )
    print("Created with ZeroGPU hardware.")
except Exception as e:  # noqa: BLE001 - we want the exact refusal text
    print(f"\nCreating on ZeroGPU was refused:\n  {type(e).__name__}: {e}\n")
    print("This refusal is itself a test result: record it in RESULTS.md.")
    sys.exit(1)

api.upload_folder(
    folder_path=str(HERE),
    repo_id=repo_id,
    repo_type="space",
    allow_patterns=FILES,
    commit_message="Hosting test: upload app",
)
runtime = api.get_space_runtime(repo_id)
print(f"Uploaded. Hardware: {runtime.hardware} (requested {runtime.requested_hardware}); stage: {runtime.stage}")
print(f"\nPage: https://huggingface.co/spaces/{repo_id}")
print(f"App:  {url}")
print("\nWhen the build finishes (watch the Logs tab), run:")
print(f"  python check.py {url}")
if private:
    print("  (private Space: set HF_TOKEN first so check.py can authenticate)")
