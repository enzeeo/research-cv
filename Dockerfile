FROM ghcr.io/astral-sh/uv:0.14.0@sha256:5e83ebcb04b0fe28e3107164df56ad3aac19530f4bc9cb95a60ab5ccf82a929e AS uv
FROM ubuntu:24.04@sha256:2cdbdced2e493da98397988c0b9d4da21e8d4e4294a9bda51ee17d2df95e246a

# The wheel set supplies CUDA math libraries and cuDNN. Install only the
# CUDA compiler and development files needed to build the gsplat extension.
RUN set -eux; \
    apt-get -o APT::Update::Error-Mode=any update; \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ca-certificates; \
    rm -rf /var/lib/apt/lists/*; \
    sed -i '/^Types:/a Snapshot: 20261218T000000Z' /etc/apt/sources.list.d/ubuntu.sources; \
    apt-get -o APT::Update::Error-Mode=any update; \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        colmap=3.9.1-2build2 curl ffmpeg g++ libegl1 libgl1 libgomp1 sqlite3; \
    curl -fsSL https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2404/x86_64/cuda-keyring_1.1-1_all.deb \
        -o /tmp/cuda-keyring.deb; \
    echo 'd2a6b11c096396d868758b86dab1823b25e14d70333f1dfa74da5ddaf6a06dba  /tmp/cuda-keyring.deb' | sha256sum -c -; \
    dpkg -i /tmp/cuda-keyring.deb; \
    apt-get -o APT::Update::Error-Mode=any update; \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        cuda-nvcc-12-8=12.8.93-1 cuda-cudart-dev-12-8=12.8.90-1; \
    rm -f /tmp/cuda-keyring.deb; \
    rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    UV_PROJECT_ENVIRONMENT=/opt/research-cv \
    UV_NO_CACHE=1 \
    CUDA_HOME=/usr/local/cuda-12.8 \
    PATH=/opt/research-cv/bin:/usr/local/cuda-12.8/bin:$PATH \
    NVIDIA_DRIVER_CAPABILITIES=compute,utility \
    MPLBACKEND=Agg \
    PYTHONDONTWRITEBYTECODE=1 \
    DO_NOT_TRACK=1

WORKDIR /workspace
COPY .python-version pyproject.toml uv.lock ./
RUN uv sync --locked --python "$(cat .python-version)"

ARG TORCH_CUDA_ARCH_LIST=7.5
ARG MAX_JOBS=2
COPY scripts/build_gsplat.py scripts/build_gsplat.py
RUN TORCH_CUDA_ARCH_LIST="$TORCH_CUDA_ARCH_LIST" MAX_JOBS="$MAX_JOBS" python scripts/build_gsplat.py

COPY scripts/verify_environment.py scripts/verify_environment.py
COPY tests/test_smoke.py tests/test_smoke.py
RUN useradd --uid 10001 --user-group --create-home research
CMD ["python", "scripts/verify_environment.py"]
