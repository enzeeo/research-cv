"""Image and future verification function for the initial Modal L4 experiments."""

import subprocess
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parent
app = modal.App("research-cv")
image = modal.Image.from_dockerfile(
    ROOT / "Dockerfile",
    context_dir=ROOT,
    ignore=modal.FilePatternMatcher.from_file(ROOT / ".dockerignore"),
    build_args={"TORCH_CUDA_ARCH_LIST": "8.9"},
    platform="linux/amd64",
)


@app.function(image=image, gpu="L4", timeout=300)
def verify_environment() -> str:
    result = subprocess.run(
        ["/opt/research-cv/bin/python", "/workspace/scripts/verify_environment.py"],
        cwd="/workspace",
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(f"{result.stdout}\n{result.stderr}")
    return result.stdout
