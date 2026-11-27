# tests/test_rules.py
from rules.rules_engine import check_privacy, check_activity, check_registry


def test_privacy_violation():
    payload = {
        "webcam": [{"app": "evil.exe", "using": True, "last_start": 0}],
        "microphone": [],
    }
    alerts = check_privacy(payload)
    assert len(alerts) == 1
    assert alerts[0]["type"] == "privacy_violation"


def test_privacy_whitelist():
    payload = {
        "webcam": [{"app": "chrome.exe", "using": True, "last_start": 0}],
        "microphone": [],
    }
    assert check_privacy(payload) == []


def test_long_idle():
    assert len(check_activity(600)) == 1
    assert check_activity(10) == []


def test_registry_high_risk():
    evt = {
        "type": "registry_change",
        "path": r"...\Run",
        "added": [r"C:\Users\x\AppData\Local\Temp\evil.exe"],
        "removed": [],
        "changed": [],
    }
    assert len(check_registry(evt)) == 1