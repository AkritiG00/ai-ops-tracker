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


def _repeats_table(at):
    for df in at.dataframe:
        if "times_typical" in df.value.columns:
            return df.value
    return None


def test_app_shows_harbour_hotspot():
    at = AppTest.from_file(APP, default_timeout=60).run()
    table = _repeats_table(at)
    assert table is not None
    assert (table.iloc[0]["category"], table.iloc[0]["location"]) == ("Delivery delay", "Harbour")


def test_app_without_closed_date_still_shows_repeats():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="map_closed_at").set_value("(none)").run()
    assert not at.exception, at.exception
    assert len(at.metric) == 0
    table = _repeats_table(at)
    assert table is not None and table.iloc[0]["location"] == "Harbour"
    assert len(at.get("download_button")) == 1
