import json
import re
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from mcp import Client, StdioServerParameters

from tender_agent import connect, profile, server, store
from tender_agent.config import DOCUMENTS_EVAL_DIR, PROFILE_PATH, ROOT
from tender_agent.model import ModelError
from tender_agent.models import Lot, Tender

SOON = (datetime.now(timezone.utc) + timedelta(days=40)).isoformat(timespec="seconds")
PORTAL = Tender(
    source="ted", notice_id="n1", version=1, procedure_id="p1", title="Neues Bürgerportal", published="2026-12-21",
    description="Portal mit API", buyer="Stadt Köln", cpv_main="72000000", regions=["DEA23"], first_deadline=SOON, last_deadline=SOON,
)
FAR = replace(PORTAL, notice_id="n2", procedure_id="p2", title="Portal in Bayern", regions=["DE212"])
CANCELLED = replace(PORTAL, notice_id="n3", procedure_id="p3", title="Altes Portal", cancelled=True)


class FakeModel:
    def __init__(self, error=None):
        self.error = error

    def ask(self, rules, question, shape, think=False):
        if self.error:
            raise self.error
        name, page, text = re.search(r"=== (.+) \| (\d+) ===\n(.+)", question).groups()
        return {"findings": [{"kind": "requirement", "topic": "other", "summary": "A demand", "file": name, "page": int(page),
                              "quote": text, "must": True, "date_text": None, "amount_text": None}]}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def ask(tmp_path):
    """Calls a tool like an AI app does. Returns the text and whether it is an error."""
    db_path = tmp_path / "tenders.db"
    db = store.connect(db_path)
    for tender in (PORTAL, FAR, CANCELLED):
        store.save(db, tender)
    db.close()
    own = tmp_path / "documents"
    own.mkdir()

    async def call(tool, model=None, db=db_path, **arguments):
        app = server.build(profile.load(PROFILE_PATH), model or FakeModel(), db, [own, DOCUMENTS_EVAL_DIR])
        async with Client(app) as client:
            result = await client.call_tool(tool, arguments)
        return result.content[0].text, result.is_error

    call.folder = own
    return call


@pytest.mark.anyio
async def test_search_puts_fitting_tenders_first_and_says_why_others_do_not_fit(ask):
    text, error = await ask("search_tenders")
    assert not error and "2 of 2 open tenders shown. 1 pass the filters" in text
    assert text.index("Neues Bürgerportal") < text.index("[does not fit: other region] Portal in Bayern")
    assert "Id:        p1" in text and "Altes Portal" not in text and "2026-12-21" in text


@pytest.mark.anyio
async def test_search_needs_all_words(ask):
    assert "0 of 0" in (await ask("search_tenders", words="portal kaffee"))[0]
    text, _ = await ask("search_tenders", words="PORTAL köln api", limit=1)
    assert "1 of 2" in text and "Bayern" not in text
    assert (await ask("search_tenders", limit=0))[1]


@pytest.mark.anyio
async def test_get_tender(ask):
    text, error = await ask("get_tender", tender_id="p1")
    assert not error and "Portal mit API" in text and "Passes the filters of Beispiel IT GmbH" in text and str(ask.folder) in text
    assert "cancelled" in (await ask("get_tender", tender_id="p3"))[0]
    text, error = await ask("get_tender", tender_id="nope")
    assert error and "search_tenders" in text


@pytest.mark.anyio
async def test_get_tender_cuts_long_texts(ask, tmp_path):
    lots = [Lot(f"L{n:02}", "Los", "x" * 3000, SOON) for n in range(30)]
    db = store.connect(tmp_path / "tenders.db")
    store.save(db, replace(PORTAL, version=2, description="y" * 20_000, lots=lots))
    db.close()
    text, _ = await ask("get_tender", tender_id="p1")
    assert len(text) < 20_000 and "10 more lots are not shown" in text


@pytest.mark.anyio
async def test_requirements_come_with_quote_and_page(ask):
    text, error = await ask("list_requirements", folder="stadtportal")
    assert not error and "REQUIREMENTS" in text and "CHECK BY HAND" not in text and ".pdf, page 1" in text


@pytest.mark.anyio
@pytest.mark.parametrize("name", ["", ".", "..", "../documents", "/etc", str(ROOT / "eval"), "stadtportal/..", "nope"])
async def test_only_folders_with_tender_documents_can_be_read(ask, name):
    text, error = await ask("list_requirements", folder=name)
    assert error and "There is no folder" in text and "stadtportal" in text


@pytest.mark.skipif(sys.platform == "win32", reason="Windows does not let everybody make links")
@pytest.mark.anyio
async def test_a_link_to_another_place_is_not_followed(ask, tmp_path):
    secret = tmp_path / "private"
    secret.mkdir()
    (ask.folder / "link").symlink_to(secret, target_is_directory=True)
    assert (await ask("list_requirements", folder="link"))[1]


@pytest.mark.anyio
async def test_problems_are_explained_to_the_app(ask, tmp_path):
    text, error = await ask("list_requirements", FakeModel(ModelError("Gemini said no")), folder="stadtportal")
    assert error and "Gemini said no" in text
    text, error = await ask("search_tenders", db=tmp_path / "missing.db")
    assert error and "tender_agent.load" in text
    (ask.folder / "empty").mkdir()
    assert "No readable PDF" in (await ask("list_requirements", folder="empty"))[0]


@pytest.mark.anyio
async def test_the_real_program_starts_from_any_folder(tmp_path):
    """The same command that connect.py writes down for Claude Desktop."""
    start = connect.entry()
    command = StdioServerParameters(command=start["command"], args=start["args"], env=start["env"], cwd=str(tmp_path))
    async with Client(command) as client:
        tools = (await client.list_tools()).tools
        assert [t.name for t in tools] == ["search_tenders", "get_tender", "list_requirements"]
        assert all(t.annotations.read_only_hint for t in tools)
        assert (await client.call_tool("list_requirements", {"folder": "nope"})).is_error


def test_connect_keeps_other_settings(tmp_path):
    path = tmp_path / "Claude" / connect.FILE
    assert connect.update(path)
    assert json.loads(path.read_text(encoding="utf-8"))["mcpServers"]["tender-agent"]["command"] == sys.executable
    assert not connect.update(path)

    before = {"preferences": {"name": "Köln"}, "mcpServers": {"other": {"command": "x"}}}
    path.write_text(json.dumps(before), encoding="utf-8-sig")  # Windows editors may add a BOM
    assert connect.update(path)
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["preferences"] == before["preferences"] and set(after["mcpServers"]) == {"other", "tender-agent"}
    assert json.loads(path.with_name(f"{connect.FILE}.backup").read_text(encoding="utf-8-sig")) == before
    assert connect.update(path, remove=True)
    assert json.loads(path.read_text(encoding="utf-8")) == before


@pytest.mark.parametrize("broken", ["{ not json", "[]", '{"mcpServers": []}'])
def test_connect_never_overwrites_a_file_it_does_not_understand(tmp_path, monkeypatch, broken):
    path = tmp_path / connect.FILE
    path.write_text(broken, encoding="utf-8")
    monkeypatch.setattr(connect, "config_files", lambda: [path])
    assert connect.main([]) == 1 and path.read_text(encoding="utf-8") == broken


def test_connect_finds_both_places_on_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    (tmp_path / "Local" / "Packages" / "Claude_abc").mkdir(parents=True)
    found = [p.relative_to(tmp_path).as_posix() for p in connect.config_files()]
    assert found == [f"Roaming/Claude/{connect.FILE}", f"Local/Packages/Claude_abc/LocalCache/Roaming/Claude/{connect.FILE}"]
