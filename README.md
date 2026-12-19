# research-cv

Reproducible Linux environment for video-to-3D research with Gaussian splatting.

## Local setup

Start Docker Desktop with the WSL 2 backend and use a Windows NVIDIA driver
that exposes the GPU to WSL. Build and verify from PowerShell in the
repository root.

```powershell
docker compose --progress plain build research
docker compose run --rm research
```

The second command reports installed versions and runs the GPU and CPU smoke
tests. The tests use synthetic video, a single 32×32 Gaussian rasterization,
and temporary SQLite databases. LPIPS imports exercise the package API
without fetching model weights. The service runs as a named non-root user
with access to the local GPU. It has no network access or host mounts.
The build fetches packages from public repositories.

Enable Ubuntu under **Docker Desktop → Settings → Resources → WSL
Integration** if you want to run the same Compose commands directly from
Ubuntu. The PowerShell commands also work with that per-distribution
integration disabled.

These commands check passthrough, run the tests directly or open a shell.

```powershell
wsl -d Ubuntu -- /usr/lib/wsl/lib/nvidia-smi
docker compose run --rm research nvidia-smi
docker compose run --rm research python -m pytest -p no:cacheprovider -v
docker compose run --rm research /bin/bash
```

## Local sandbox smoke test

With Docker Desktop running and the research image already cached, run these from the project directory.

```powershell
./scripts/test_local_sandbox.ps1 -Mode isolated
./scripts/test_local_sandbox.ps1 -Mode pressure
./scripts/test_local_sandbox.ps1 -Mode gpu
```

Each mode launches a short-lived offline container with synthetic read-only input and a fresh writable output directory under `../experiments/`. The isolation probe checks path access, privilege settings, outbound routing and the effective CPU, RAM and swap limits. The pressure probe verifies that a one-CPU quota throttles two CPU-bound processes and that a 128 MiB container cap stops a synthetic allocation that exceeds it. The GPU probe exposes one device and exercises one small gsplat forward and backward pass. Short GPU measurements verify passthrough and provide a sample of usage. Checking the sustained 80% target requires profiling the actual reconstruction stages.

The probe uses the smaller of the host policy and 80% of the Docker engine's available resources. It uses the cached image without building or pulling. Ordinary Compose commands continue to use the original environment verification service. The synthetic probe validates the launch profile used by the smoke script, while integration into the experiment dispatcher is still pending.

## How the references feed implementation

|Build step|Reference to use|Implementation decision|
|---|---|---|
|COLMAP camera and mesh baseline|Original Gaussian Splatting conversion script and the local COLMAP survey|Use the conversion script as a sequencing reference and write a fresh walkaround driver. Split footage before fitting, verify a CUDA-enabled dense COLMAP build on a fixture, and fuse supported geometry into an Open3D mesh.|
|Appearance baseline|gsplat|Use the pinned native rasterizer. Build the local camera adapter and training loop around metric poses and held-out frame IDs.|
|Visual evaluation|NerfBaselines|Adapt explicit split lists and per-view reports. Use fixed car crops and separate damage checks.|
|Research orchestration|AutoResearchClaw, autoresearch and agent-orchestrator|Use reviewed stage handoffs, fixed comparison budgets, and scoped worker diffs. Keep the sandbox in the launcher and the scoring in the benchmark.|
|Later cloud dispatch|Paperclip and Modal examples|Use the transaction pattern for spend checks and the run-scoped checkpoint and timeout patterns. Cloud work stays outside the local test.|

The [pinned reference review](../memory/sources/20261219T100435Z-codex-phase1-references.md) records the exact source files, revisions and license findings. Link the relevant finding from each engineering assignment. Treat the original Gaussian Splatting implementation as a study reference and keep its code outside our candidate.

## Versions and image design

- Ubuntu 24.04 amd64, uv 0.14.0, Python 3.12.12, PyTorch
  2.10.0+cu128 and torchvision 0.25.0+cu128. The base and uv images are
  pinned by digest. `uv.lock` records transitive Python pins and hashes.
- The CUDA 12.8.1 compiler builds gsplat 1.5.3 for the RTX 2070's
  compute capability 7.5 during the image build. The build uses two compiler
  workers by default. PyTorch wheels supply cuDNN and CUDA math libraries.
- The Ubuntu package snapshot pins the system package set, including the
  COLMAP 3.9.1 CLI, FFmpeg 6.1 and SQLite. COLMAP and the pycolmap 3.13.0
  wheel are independent CPU builds and may use different database schemas.
- The remaining direct pins are in `pyproject.toml`. Update them and run
  `uv lock` from a machine with uv and access to the public Python indexes
  before rebuilding. The lock targets Linux amd64 on CPython 3.12.

The selected versions follow the upstream
[PyTorch CUDA install matrix](https://pytorch.org/get-started/previous-versions/),
[NVIDIA GPU compute capabilities](https://developer.nvidia.com/cuda/gpus),
[gsplat v1.5.3 release](https://github.com/nerfstudio-project/gsplat/releases/tag/v1.5.3),
[COLMAP installation guide](https://colmap.github.io/install.html),
[Open3D Python support](https://www.open3d.org/docs/0.19.0/getting_started.html),
and [uv PyTorch guidance](https://docs.astral.sh/uv/guides/integration/pytorch/).

## Modal

`modal_app.py` builds from the same Dockerfile and lock and compiles gsplat
for compute capability 8.9. The verification function is configured for an
NVIDIA L4. The Docker build context uses an allowlist, and the app declares
no secret or data mounts. Local setup requires no Modal commands. A future
remote run can incur charges. [Modal GPU configuration](https://modal.com/docs/guide/gpu).

## Disk usage

Allow about 45 GB of free Windows storage for a cold build on this
configuration. On the first setup, C: had 279.9 GB free before installation
and 236.7 GB after cleanup. Its largest observed free-space drop was
43.2 GB, including Docker's image unpacking. Docker Desktop's data VHDX
grew by 37.2 GB. Docker reported 16.3 GB for the final image, including
5.42 GB of image content, and 16.23 GB of build-cache records that largely
reference shared layers.

Inside the image, the uv environment occupies 9.40 GB, the managed Python
installation 106 MB, and the CUDA toolkit files 346 MB. These are parts of
the image. The build discards apt lists, uv download caches and temporary
gsplat object files. These commands show Docker storage and Windows free
space.

```powershell
docker system df -v
Get-PSDrive C
```

## Verification on the RTX 2070

All nine smoke tests passed with Windows NVIDIA driver 621.47. They verify
CUDA and cuDNN availability, a GPU matrix multiply, gsplat forward and
backward rasterization, the COLMAP CLI, pycolmap, OpenCV video, FFmpeg
frame extraction, SQLite-backed MLflow logging and the research Python
imports. MLflow logged and read back the experiment successfully while
emitting a SQLAlchemy deprecation warning. The offline lock check and Ruff
also passed.
