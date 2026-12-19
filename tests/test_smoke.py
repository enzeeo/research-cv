"""Small, offline checks of the Linux research environment."""

import sqlite3
import subprocess


def test_python_research_imports():
    import lpips
    import matplotlib
    import open3d
    import pandas
    import scipy
    from PIL import Image
    from torchmetrics.image.lpip import LearnedPerceptualImagePatchSimilarity

    # LPIPS imports exercise the API without fetching model weights.
    assert callable(lpips.LPIPS)
    assert callable(LearnedPerceptualImagePatchSimilarity)
    assert matplotlib.get_backend().lower() == "agg"
    assert open3d.geometry.PointCloud().is_empty()
    assert pandas.Series([1, 2]).sum() == 3
    assert scipy.linalg.det([[1, 0], [0, 1]]) == 1
    assert Image.new("RGB", (2, 2)).size == (2, 2)


def test_torch_cuda_available():
    import torch

    assert torch.version.cuda == "12.8"
    assert torch.cuda.is_available(), "PyTorch cannot see an NVIDIA GPU"
    assert torch.backends.cudnn.is_available()
    assert torch.backends.cudnn.version() > 0


def test_torch_gpu_tensor():
    import torch

    tensor = torch.arange(4, dtype=torch.float32, device="cuda").reshape(2, 2)
    result = tensor @ tensor
    assert result.is_cuda
    torch.testing.assert_close(result.cpu(), torch.tensor([[2.0, 3.0], [6.0, 11.0]]))


def test_gsplat_rasterization():
    import torch
    from gsplat import csrc, rasterization

    assert csrc.__file__.endswith(".so")

    means = torch.tensor([[0.0, 0.0, 3.0]], device="cuda", requires_grad=True)
    quaternions = torch.tensor([[1.0, 0.0, 0.0, 0.0]], device="cuda")
    scales = torch.full((1, 3), 0.2, device="cuda")
    opacities = torch.tensor([0.9], device="cuda")
    colors = torch.tensor([[1.0, 0.0, 0.0]], device="cuda")
    view = torch.eye(4, device="cuda").unsqueeze(0)
    intrinsics = torch.tensor(
        [[[32.0, 0.0, 16.0], [0.0, 32.0, 16.0], [0.0, 0.0, 1.0]]], device="cuda"
    )
    rgb, alpha, _ = rasterization(
        means, quaternions, scales, opacities, colors, view, intrinsics, 32, 32, packed=True
    )
    assert rgb.is_cuda and rgb.shape == (1, 32, 32, 3)
    assert alpha.is_cuda and alpha.shape == (1, 32, 32, 1)
    assert torch.isfinite(rgb).all() and torch.isfinite(alpha).all()
    assert rgb[0, 16, 16, 0] > 0.1 and alpha.max() > 0.1
    rgb.sum().backward()
    assert means.grad is not None and torch.isfinite(means.grad).all()


def test_colmap_cli(tmp_path):
    database = tmp_path / "colmap.db"
    subprocess.run(
        ["colmap", "database_creator", "--database_path", str(database)],
        check=True,
        capture_output=True,
        timeout=30,
    )
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM cameras").fetchone() == (0,)


def test_pycolmap():
    import pycolmap

    assert pycolmap.Reconstruction().num_reg_images() == 0


def test_opencv_video(tmp_path):
    import cv2
    import numpy as np

    video = tmp_path / "opencv.avi"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 5, (32, 24))
    try:
        assert writer.isOpened()
        for value in (32, 96, 160):
            writer.write(np.full((24, 32, 3), value, dtype=np.uint8))
    finally:
        writer.release()

    capture = cv2.VideoCapture(str(video))
    try:
        assert capture.isOpened()
        for value in (32, 96, 160):
            success, frame = capture.read()
            assert success and frame.shape == (24, 32, 3)
            assert abs(frame.mean() - value) < 5
        assert not capture.read()[0]
    finally:
        capture.release()


def test_ffmpeg_frame_extraction(tmp_path):
    from PIL import Image

    video = tmp_path / "ffmpeg.mkv"
    ffmpeg = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    subprocess.run(
        ffmpeg + [
            "-f", "lavfi", "-i", "testsrc2=size=32x24:rate=3:duration=1",
            "-c:v", "ffv1", str(video),
        ],
        check=True,
        timeout=30,
    )
    subprocess.run(
        ffmpeg + ["-i", str(video), "-threads", "1", str(tmp_path / "frame-%02d.png")],
        check=True,
        timeout=30,
    )
    frames = sorted(tmp_path.glob("frame-*.png"))
    assert len(frames) == 3
    with Image.open(frames[0]) as frame:
        assert frame.size == (32, 24)


def test_mlflow_sqlite(tmp_path):
    from mlflow import MlflowClient

    client = MlflowClient(tracking_uri=f"sqlite:///{tmp_path / 'tracking.db'}")
    experiment = client.create_experiment("smoke", artifact_location=(tmp_path / "runs").as_uri())
    run_id = client.create_run(experiment).info.run_id
    client.log_param(run_id, "scene", "synthetic")
    client.log_metric(run_id, "score", 0.5)
    client.set_terminated(run_id)
    run = client.get_run(run_id)
    assert run.info.status == "FINISHED"
    assert run.data.params == {"scene": "synthetic"}
    assert run.data.metrics == {"score": 0.5}
