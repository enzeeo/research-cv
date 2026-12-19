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

## Herdr synthetic handoff

Run the launcher from the coordinator's native Windows Herdr space with Docker
Desktop running and the prior smoke-test image cached. The Herdr App executable
lists spaces and tabs. Use the ID of the coordinator's local Windows space.

```powershell
$winps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
& $winps -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\scripts\herdr_handoff.ps1 -Action Probe
& "$env:LOCALAPPDATA\Programs\herdr-app\herdr-app.exe" ls
& $winps -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\scripts\herdr_handoff.ps1 -Action Launch -Space '<space ID>'
& $winps -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\scripts\herdr_handoff.ps1 -Action Collect -Assignment '<printed assignment ID>'
```

Run `Collect` after the worker tab finishes. The launcher starts a named tab
with one fixed command and gives the container a read-only synthetic input
directory and a fresh output directory. The container uses the pinned smoke-test
image and offline CPU-only profile. `Collect` checks the staged file hashes,
container exit, deadline, record identity, receipt, links and named tab. It
writes one acceptance receipt under `../experiments/<assignment ID>/`. The
coordinator publishes the validated handoff to shared memory before routing.

The process-scoped policy applies to the launcher and its tab child. It leaves
the saved execution policy unchanged. The [native retest](../memory/decisions/20261219T112109Z-codex-herdr-policy-retest.md)
verified this deterministic route. Real worker and scout routes have separate
permission and transport checks.

### Claude Code synthetic handoff

With an existing signed-in Claude Code installation and the Herdr window open,
the coordinator can run the fixed synthetic verifier demonstration from this
directory. Use `LaunchInteractive` to open the native Claude Code interface.
Once Claude's prompt is ready, send the staged task to the returned terminal ID.

```powershell
& $winps -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\scripts\herdr_claude_demo.ps1 -Action LaunchInteractive -Space '<space ID>'
$hc = "$env:LOCALAPPDATA\Programs\herdr-core\hc.exe"
$task = Get-Content -Raw -Encoding UTF8 -LiteralPath '../experiments/<assignment ID>/interactive-task.txt'
& $hc send --if idle '<terminal ID>' $task
& $hc wait '<terminal ID>'
& $winps -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\scripts\herdr_claude_demo.ps1 -Action Collect -Assignment '<assignment ID>'
```

Collection leaves the interactive CLI open. The tab shows the prompt, tool
activity and reply. Use the scripted stream below when the coordinator needs
the tool inventory and result as structured events.

```powershell
& $winps -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\scripts\herdr_claude_demo.ps1 -Action Launch -Space '<space ID>'
& $winps -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\scripts\herdr_claude_demo.ps1 -Action Collect -Assignment '<printed assignment ID>'
```

Run collection after the tab prints that Claude Code finished the assignment.
The launcher displays Claude's responses and leaves the process idle in its
original tab with the session open for review. It sends one assignment only.
Use Ctrl+C in that tab when you want to release the process. The demo checks
the two model-facing tools for fixed fixture read and Markdown submission.
The [accepted real handoff](../memory/decisions/20261219T112542Z-codex-claude-herdr-demo-result.md)
records the checks and the outstanding OS-level and scout isolation work.

### Native Windows worker isolation probe

Run this synthetic diagnostic from `research-cv` in a trusted Windows desktop
session. It uses installed executables and opens two local TCP listeners when
the host has a usable non-loopback IPv4 address. It copies the Node, Claude and
Codex binaries for the test, then removes the copies. It removes its temporary
AppContainer profile and the synthetic file it creates in the host profile.
It changes ACLs on fresh test data under `experiments`. Provide `-NodeExe` if
Node is unavailable on PATH or in a running Codex desktop runtime.

```powershell
$winps = Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe'
& $winps -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\scripts\test_windows_worker.ps1
& $winps -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File .\scripts\test_windows_worker.ps1 -OptOutAllApplicationPackages
```

The coordinator checks each process token before execution and restricts inherited
handles to closed input and an assigned diagnostic log. Agent invocations use
`--version` with a synthetic profile and an explicit environment. Listener
controls and probe logs are under `experiments/<run>/host`. An elapsed connect
deadline describes the bounded observation for that endpoint.

The standard profile can read data granted to Windows' All Application
Packages group. Keep the probe out of the live Herdr dispatch path. Before
admitting a research assignment, verify the strict filesystem boundary and
tool-child behavior with a brokered provider turn. The public scout requires
its own fresh context and an independently verified public-tool-only boundary.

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
