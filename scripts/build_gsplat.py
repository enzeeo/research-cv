"""Compile the extension from the source shipped in the locked gsplat wheel."""

import os
import shutil
import subprocess
import sysconfig
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

from setuptools import setup
from torch.utils.cpp_extension import BuildExtension, CUDAExtension


def main():
    package = Path(find_spec("gsplat").origin).parent
    cuda = package / "cuda"
    sources = cuda / "csrc"
    # Reuse the CUDA library headers shipped in PyTorch's NVIDIA wheels.
    nvidia = package.parent / "nvidia"
    includes = sorted(str(path) for path in nvidia.glob("*/include"))
    if os.environ.get("CPATH"):
        includes.append(os.environ["CPATH"])
    os.environ["CPATH"] = os.pathsep.join(includes)

    with TemporaryDirectory(prefix="gsplat-build-") as directory:
        setup(
            name="gsplat-cuda-build",
            packages=[],
            ext_modules=[
                CUDAExtension(
                    name="gsplat.csrc",
                    sources=[
                        str(path)
                        for path in sorted(sources.glob("*.cu")) + sorted(sources.glob("*.cpp"))
                    ] + [str(cuda / "ext.cpp")],
                    include_dirs=[str(cuda / "include"), str(sources / "third_party/glm")],
                    extra_compile_args={
                        "cxx": ["-O2", "-Wno-attributes"],
                        "nvcc": ["-O2", "--use_fast_math"],
                    },
                )
            ],
            cmdclass={"build_ext": BuildExtension},
            script_args=[
                "build_ext",
                "--build-lib", directory,
                "--build-temp", str(Path(directory, "objects")),
            ],
        )
        library = Path(directory, "gsplat", "csrc" + sysconfig.get_config_var("EXT_SUFFIX"))
        subprocess.run(["strip", "--strip-debug", str(library)], check=True)
        shutil.copy2(library, package / library.name)


if __name__ == "__main__":
    main()
