"""Nothing is sent to Langfuse here: the records go into a list instead."""

import json
from types import SimpleNamespace

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from tender_agent import tracing
from tender_agent.model import Gemini, ModelError
from tests.test_workflow import FOLDER, app  # noqa: F401

SHAPE = {"properties": {"findings": {}}}


@pytest.fixture(scope="module")
def client():
    exporter = InMemorySpanExporter()
    client = Langfuse(public_key="pk-test", secret_key="sk-test", base_url="http://127.0.0.1:9", span_exporter=exporter)
    yield client, exporter
    client.shutdown()


@pytest.fixture
def records(client, monkeypatch):
    langfuse, exporter = client
    langfuse.flush()
    exporter.clear()
    monkeypatch.setattr(tracing, "_client", lambda: langfuse)
    return exporter.get_finished_spans


def answering(text, finish="STOP"):
    """A Gemini client that answers without the internet."""
    from google.genai import types

    reply = types.GenerateContentResponse(
        candidates=[types.Candidate(finish_reason=finish, content=types.Content(parts=[types.Part(text=text)]))],
        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=100, candidates_token_count=20, thoughts_token_count=5),
    )
    return SimpleNamespace(models=SimpleNamespace(generate_content=lambda **question: reply))


def test_off_without_keys():
    assert tracing._client() is None
    with tracing.step("read"), tracing.call("findings", "m", "", "", cached=False) as record:
        record(output="x")


def test_a_call_is_recorded_with_question_answer_and_tokens(records, tmp_path):
    model = Gemini("some-model", cache=tmp_path)
    model._client = answering('{"findings": ["ä"]}')
    with tracing.step("read", "a" * 32, "Run: Bürgerportal"):
        model.ask("the rules", "the question", SHAPE)
        model.ask("the rules", "the question", SHAPE)  # from the cache
    call, saved, step = records()
    assert (call.name, saved.name, step.name) == ("findings", "findings (saved answer)", "read")
    assert {format(s.context.trace_id, "032x") for s in records()} == {"a" * 32}
    assert call.attributes["langfuse.observation.type"] == "generation"
    assert "the rules" in call.attributes["langfuse.observation.input"] and "the question" in call.attributes["langfuse.observation.input"]
    assert json.loads(call.attributes["langfuse.observation.output"]) == {"findings": ["ä"]}
    assert json.loads(call.attributes["langfuse.observation.usage_details"]) == {"input": 100, "output": 25}
    assert saved.attributes["langfuse.observation.type"] == "span"
    assert call.attributes["langfuse.trace.name"] == "Run: Bürgerportal"


def test_a_failed_call_is_recorded_too(records):
    model = Gemini(cache=None)
    model._client = answering('{"findings": [', finish="MAX_TOKENS")
    with pytest.raises(ModelError), tracing.step("read"):
        model.ask("", "", SHAPE)
    call, _ = records()
    assert call.status.status_code.name == "ERROR" and "did not finish" in call.status.description
    assert '{\\"findings\\": [' in json.dumps(call.attributes["langfuse.observation.output"])


def test_a_run_with_pauses_is_one_trace(records, app):  # noqa: F811
    app("1")
    app(FOLDER)
    app("go")
    first = {s.context.trace_id for s in records()}
    assert len(first) == 1
    assert {"read", "advise", "write", "check"} <= {s.name for s in records()}
    app("1", FOLDER, args=["--new"])
    assert len({s.context.trace_id for s in records()}) == 2


def test_runs_from_before_tracing_still_work(records):
    assert tracing.traced(lambda state: state["tender"]["title"])({"tender": {"title": "x"}}) == "x"
