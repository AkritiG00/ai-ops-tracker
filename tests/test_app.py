from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture(autouse=True)
def no_gemini_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)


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
    labels = [b.proto.label for b in at.get("download_button")]
    assert "Download results (CSV)" in labels


def _cause_table(at):
    for df in at.dataframe:
        if "root_cause" in df.value.columns:
            return df.value
    return None


def _captions(at):
    return " ".join(c.value for c in at.caption)


def test_app_sample_shows_keyword_causes_without_key(tmp_path, monkeypatch):
    monkeypatch.setenv("OPS_TRACKER_SAMPLE_AI_TAGS", str(tmp_path / "missing.csv"))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    table = _cause_table(at)
    assert table is not None and table["items"].sum() > 0
    caps = _captions(at)
    assert "keyword tags are shown" in caps
    assert "Sanity check on synthetic data" in caps and "keyword rules match the intended cause" in caps
    assert len(at.button) == 0  # no live AI button for the sample, even though the key is unset


def test_app_sample_uses_saved_ai_tags(tmp_path, monkeypatch):
    truth = pd.read_csv(Path(APP).parent / "data" / "sample_true_causes.csv", dtype=str)
    saved = pd.DataFrame({"ticket_id": truth["ticket_id"], "root_cause_label": truth["true_cause"],
                          "model": "test-model", "tagged_on": "2027-01-01"})
    path = tmp_path / "tags.csv"
    saved.to_csv(path, index=False)
    monkeypatch.setenv("OPS_TRACKER_SAMPLE_AI_TAGS", str(path))
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-never-used")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    caps = _captions(at)
    assert "AI tags made with test-model on 2027-01-01" in caps
    assert "AI tags match on 100%" in caps
    assert len(at.button) == 0  # a key is set, but the sample never calls the AI live


def test_app_upload_without_key_offers_no_ai(tmp_path):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.radio[0].set_value("Upload a CSV").run()
    assert not at.exception
    assert len(at.button) == 0


def test_app_weekly_summary_matches_views(tmp_path, monkeypatch):
    monkeypatch.setenv("OPS_TRACKER_SAMPLE_AI_TAGS", str(tmp_path / "missing.csv"))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Week ending 31 Dec 2026." in text
    breached = next(m.value for m in at.metric if m.label == "Breached")
    assert f"{breached} open items are past SLA." in text
    assert "Delivery delay at Harbour" in text  # the flagged hotspot
    causes_table = _cause_table(at)
    top = text.split("Top causes this week: ")[1].split(".")[0].split("; ")
    for item in top:
        assert item.rsplit(" (", 1)[0] in set(causes_table["root_cause"])
    labels = [b.proto.label for b in at.get("download_button")]
    assert "Download summary (text)" in labels
