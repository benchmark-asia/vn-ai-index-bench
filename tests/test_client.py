"""A host that refuses tool_choice none (seen on 29/12/2026) must not cost the answer."""
import types

import pytest

from vnbench.client import Chat


def chat(refuse, sent):
    def create(**kw):
        sent.append(dict(kw))
        if refuse in kw:
            raise RuntimeError(f"404: No endpoints found that support the provided '{refuse}' value")
        return 'ok'
    c = Chat.__new__(Chat)
    c.model, c.max_tokens, c.extra, c.retries = 'm', None, {}, 6
    c.client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    return c


def test_refused_tool_choice_is_left_out():
    sent = []
    assert chat('tool_choice', sent).create([], tools=[1], tool_choice='none') == 'ok'
    assert len(sent) == 2 and 'tool_choice' not in sent[1] and sent[1]['tools'] == [1]


def test_other_errors_still_stop():
    with pytest.raises(RuntimeError):
        chat('tools', []).create([], tools=[1], tool_choice='none')
