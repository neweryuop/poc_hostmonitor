# tests/test_camera_mic.py
from collectors.camera_mic import _filetime_to_unix


def test_filetime_zero():
    assert _filetime_to_unix(0) == 0.0


def test_filetime_nonzero():
    # 2024-01-01 大约 133,000,000 秒 unix
    v = _filetime_to_unix(133485408000000000)
    assert 1334800000 < v < 1334900000