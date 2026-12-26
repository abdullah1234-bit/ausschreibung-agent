"""Records every AI call in Langfuse, so you can see later why the agent said something.

It is off until you put the Langfuse keys into .env. Without them nothing is recorded or sent.

- A trace is one run from start to end. In Langfuse it is one page.
- A step is one part of it, such as "advise".
- Inside a step you find each AI call: what we asked, what came back, how long it took, how many tokens.

A run can wait for days and continue in a new process. All its parts carry the same trace id, so they
still end up on one page.
"""

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import wraps


def _client():
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return None
    from langfuse import get_client  # slow to load, so only when it is needed

    return get_client()


@contextmanager
def step(name: str, trace_id: str | None = None, title: str | None = None) -> Iterator[None]:
    """Everything the AI does inside belongs to this step. No trace_id = a trace of its own."""
    client = _client()
    if client is None:
        yield
        return
    from langfuse import propagate_attributes

    context = {"trace_id": trace_id} if trace_id else None
    try:
        with propagate_attributes(trace_name=(title or name)[:200]):
            with client.start_as_current_observation(name=name, as_type="span", trace_context=context):
                yield
    finally:
        client.flush()  # send it now: the program may be closed at the next question


def traced(node: Callable) -> Callable:
    """For the steps of the workflow that use the AI."""

    @wraps(node)
    def run(state: dict):
        with step(node.__name__, state.get("trace"), f"Run: {state['tender']['title']}"):
            return node(state)

    return run


@contextmanager
def call(name: str, model: str, rules: str, question: str, cached: bool) -> Iterator[Callable[..., None]]:
    """One question to the AI. Gives you a function to write down the answer."""
    client = _client()
    if client is None:
        yield lambda **what: None
        return
    asked = [{"role": "system", "content": rules}, {"role": "user", "content": question}]
    # An answer from our own cache cost nothing, so it must not look like a paid call.
    kind = {"as_type": "span", "metadata": {"from": "cache"}} if cached else {"as_type": "generation", "model": model}
    with client.start_as_current_observation(name=f"{name} (saved answer)" if cached else name, input=asked, **kind) as record:
        yield record.update
