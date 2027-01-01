from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def test_app_loads_sample_and_shows_delay_view():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    assert [m.label for m in at.metric] == ["On track", "At risk", "Breached", "Met", "Missed"]
    total = sum(int(m.value.replace(",", "")) for m in at.metric)
    assert total == 2040


def test_app_upload_mode_waits_for_file():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.radio[0].set_value("Upload a CSV").run()
    assert not at.exception
    assert len(at.metric) == 0
