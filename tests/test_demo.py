import pytest
from streamlit.testing.v1 import AppTest

from synth import demo, record
from tender_agent.config import ROOT
from tender_agent.model import ModelError


@pytest.fixture(autouse=True)
def a_key_is_never_used(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "must-not-be-used")


@pytest.mark.parametrize("name", list(demo.NOTICES))
def test_the_saved_answers_still_fit(name, tmp_path):
    """Fails after a change to the instructions, the profile or the PDFs. Then run: python -m synth.record"""
    state = record.walk(demo.Replay(), name, tmp_path)
    assert state["findings"] and state["sentences"] and state["outcome"] == "go"


def test_the_demo_never_asks_gemini():
    with pytest.raises(ModelError, match="only saved answers"):
        demo.Replay().ask("rules", "a new question", {"properties": {"findings": {}}})


@pytest.fixture
def page():
    page = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not page.exception and page.info[0].value.startswith("**This is a replay.**")
    return page


def press(page, label):
    next(button for button in page.button if button.label == label or button.key == label).click()
    page.run()
    assert not page.exception and page.subheader[0].value
    assert not any("saved answers" in error.value for error in page.error)
    return page.subheader[0].value


@pytest.mark.parametrize("name", list(demo.NOTICES))
def test_the_page_from_start_to_end(page, name):
    assert "documents" in press(page, f"pick-{name}")
    assert press(page, "Read the documents") == "Do you want to bid?"
    assert press(page, "Go, write the bid") == "Is this bid draft good?"
    assert press(page, "Approve").startswith("Finished: the draft is ready")
    assert "Which tender" in press(page, "Start again with another tender")


def test_no_go_and_drop_end_the_run(page):
    press(page, "pick-stadtportal")
    press(page, "Read the documents")
    assert press(page, "No-go, stop here") == "Finished: no bid"
    press(page, "Start again with another tender")
    for label in ("pick-stadtportal", "Read the documents", "Go, write the bid"):
        press(page, label)
    assert press(page, "Drop it") == "Finished: draft dropped"
