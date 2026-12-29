"""Offline tests: no network, fake model / judge / search."""
import json
import types

from vnbench import cli
from vnbench.law import agent, judge
from vnbench.law import prompts as P
from vnbench.score import board_row, wilson
from vnbench.tools import Tools, same_page

ITEM = {'id': 'law-000000000001', 'topic': 'dat_dai', 'question': 'Câu hỏi thử?',
        'source': {'url': 'https://bocongan.gov.vn/hoi-dap/chi-tiet-cau-hoi/1801b1f5-d157-425e-9416-3df2fe83993b'},
        'answer': {'text': 'Đáp án.', 'decisive_facts': [{'id': 'f1', 'text': 'Ý 1'}], 'not_keyed': [], 'must_not_say': []},
        'legal_basis': [{'doc': '1/2026/NĐ-CP', 'article': 'Điều 1', 'quote': 'trích', 'supports': ['f1'],
                         'doc_type': 'Nghị định', 'doc_key': '1/2026/NĐ-CP|Nghị định|chính phủ|2026-01-01'}]}


def test_extract_json():
    assert judge.extract_json('```json\n{"verdict": "correct"}\n```') == {'verdict': 'correct'}
    assert judge.extract_json('note {bad} then {"verdict": "wrong"}')['verdict'] == 'wrong'


def test_basis_line_matches_official_format():
    assert judge.basis_text(ITEM) == '- Nghị định 1/2026/NĐ-CP|Nghị định|chính phủ|2026-01-01 Điều 1: «trích»'


def fake_judge(verdicts):
    it = iter(verdicts)
    return lambda system, user, seed=None: json.dumps(next(it))


def test_majority_and_must_not_say():
    v = lambda x, sw=(): {'verdict': x, 'missing': [], 'said_wrong': list(sw), 'contradicted': [], 'why': ''}
    assert judge.grade(fake_judge([v('correct'), v('correct'), v('partial')]), ITEM, 'a')['verdict'] == 'correct'
    assert judge.grade(fake_judge([v('correct'), v('partial'), v('wrong')]), ITEM, 'a')['verdict'] == 'partial'
    assert judge.grade(fake_judge([v('wrong'), v('wrong'), v('correct')]), ITEM, 'a')['verdict'] == 'wrong'
    r = judge.grade(fake_judge([v('correct', ['m1']), v('correct', ['m1']), v('correct')]), ITEM, 'a')
    assert r['verdict'] == 'wrong' and not r['correct']
    assert judge.grade(None, ITEM, '  ')['judged_by'] == 'rule_no_answer'


def test_unreadable_judge_reply_is_asked_again():
    replies = iter(['no json', '{"verdict": "maybe"}', json.dumps({'verdict': 'correct'})] * 3)
    assert judge.grade(lambda s, u, seed=None: next(replies), ITEM, 'a')['verdict'] == 'correct'


def test_source_block_same_page_and_guid():
    src = ['bocongan.gov.vn/hoi-dap/chi-tiet-cau-hoi/1801b1f5-d157-425e-9416-3df2fe83993b']
    assert same_page('https://www.bocongan.gov.vn/hoi-dap/chi-tiet-cau-hoi/1801b1f5-d157-425e-9416-3df2fe83993b?page=/x', src)
    assert same_page('https://mps.gov.vn/chinh-sach-phap-luat/chi-tiet-cau-hoi/1801b1f5-d157-425e-9416-3df2fe83993b', src)
    assert not same_page('https://bocongan.gov.vn/hoi-dap/chi-tiet-cau-hoi/2222b1f5-d157-425e-9416-3df2fe83993b', src)
    assert same_page('https://a.vn/detail.html?id=A&x=1', ['a.vn/detail.html?id=A'])
    assert not same_page('https://a.vn/detail.html?id=B', ['a.vn/detail.html?id=A'])


def test_tools_block_and_window():
    backend = lambda q: [{'title': 't', 'url': ITEM['source']['url'], 'snippet': ''}, {'title': 'u', 'url': 'https://x.vn/a', 'snippet': 's'}]
    t = Tools(backend, [ITEM['source']['url']], fetch=lambda url: 'x' * (P.PAGE_CHARS + 10))
    r = t.call('search', {'query': 'q'})
    assert [x['url'] for x in r['results']] == ['https://x.vn/a'] and t.blocked_hits == 1
    assert t.call('open_page', {'url': ITEM['source']['url']})['blocked']
    p = t.call('open_page', {'url': 'https://x.vn/a'})
    assert p['next_start'] == P.PAGE_CHARS and len(p['text']) == P.PAGE_CHARS


def _msg(content=None, calls=()):
    tc = [types.SimpleNamespace(id=f'c{k}', function=types.SimpleNamespace(name=n, arguments=json.dumps(a)))
          for k, (n, a) in enumerate(calls)]
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content, tool_calls=tc),
                                                                finish_reason='stop')])


def test_agent_stops_at_the_tool_limit():
    sent = []

    class FakeChat:
        def create(self, msgs, **kw):
            sent.append(kw)
            return _msg('Trả lời.') if kw.get('tool_choice') == 'none' else _msg(calls=[('search', {'query': 'q'})] * 5)
    t = Tools(lambda q: [], [])
    ans, fin, steps = agent.run(FakeChat(), 'Q?', t)
    assert ans == 'Trả lời.' and t.n == P.MAX_TOOL_CALLS and sent[-1]['tool_choice'] == 'none'


def test_score_row():
    assert wilson(0, 0) is None and wilson(50, 100) == [40.4, 59.6]
    row = board_row('m', 'closed_book', [{'id': ITEM['id'], 'verdict': 'partial'}], {ITEM['id']: ITEM})
    assert row['half_credit_pct'] == 50.0 and row['per_topic']['dat_dai']['n'] == 1 and row['complete']


def test_score_needs_every_question(tmp_path, capsys):
    import pytest
    other = dict(ITEM, id='law-eeeeeeeeeeee')
    items = tmp_path / 'i.jsonl'
    items.write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in (ITEM, other)), encoding='utf-8')
    graded = tmp_path / 'g.jsonl'
    graded.write_text(json.dumps({'id': ITEM['id'], 'verdict': 'correct', 'judge_fp': 'j'}) + '\n', encoding='utf-8')
    base = ['law', 'score', '--items', str(items), '--graded', str(graded), '--system-id', 'm']
    with pytest.raises(SystemExit, match='1 of 2 questions graded, 1 missing'):
        cli.main(base)                                             # part of the set: no leaderboard score
    capsys.readouterr()
    cli.main(base + ['--partial'])
    row = json.loads(capsys.readouterr().out)
    assert row['official'] is False and row['complete'] is False and row['set_size'] == 2 and row['n'] == 1
    with graded.open('a', encoding='utf-8') as f:
        f.write(json.dumps({'id': other['id'], 'verdict': 'wrong', 'judge_fp': 'j'}) + '\n')
    cli.main(base)
    row = json.loads(capsys.readouterr().out)
    assert row['official'] is True and row['complete'] is True and row['strict_pct'] == 50.0
    with graded.open('a', encoding='utf-8') as f:
        f.write(json.dumps({'id': 'law-dddddddddddd', 'verdict': 'correct', 'judge_fp': 'j'}) + '\n')
    with pytest.raises(SystemExit, match='not in'):
        cli.main(base)                                             # graded ids from another items file


def test_check_submission(tmp_path):
    items = tmp_path / 'i.jsonl'; items.write_text(json.dumps(ITEM, ensure_ascii=False) + '\n', encoding='utf-8')
    ans = tmp_path / 'a.jsonl'; ans.write_text(json.dumps({'id': ITEM['id'], 'answer': 'x'}) + '\n', encoding='utf-8')
    assert cli.main(['law', 'check', '--items', str(items), '--answers', str(ans)]) == 0
    ans.write_text(json.dumps({'id': 'law-ffffffffffff', 'answer': 1}) + '\n', encoding='utf-8')
    assert cli.main(['law', 'check', '--items', str(items), '--answers', str(ans)]) == 1


class _FakeChatFactory:
    """offline stand-in for vnbench.client.Chat: records every request; answers with the model name"""
    sent = []

    def __init__(self, model, base_url=None, api_key_env=None, max_tokens=None, extra=None, **kw):
        self.model, self.extra = model, dict(extra or {})

    def __call__(self, system, user, seed=None):
        _FakeChatFactory.sent.append({'model': self.model, 'user': user, **self.extra})
        if 'ĐÁP ÁN CHUẨN' in system or 'chấm' in system:
            return json.dumps({'verdict': 'correct', 'missing': [], 'said_wrong': [], 'contradicted': [], 'why': 'ok'}), 'stop'
        return f'answer by {self.model}', 'stop'


def _files(tmp_path, n=2):
    rows = []
    for k in range(n):
        r = dict(ITEM, id=f'law-00000000000{k}', question_with_date=f'Câu hỏi gửi ngày 01/02/2020.\n\n{ITEM["question"]}')
        rows.append(r)
    p = tmp_path / 'items.jsonl'
    p.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    return p


def test_resume_refuses_another_model_and_new_run_never_appends(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setattr(cli, 'Chat', _FakeChatFactory)
    items, out = _files(tmp_path), tmp_path / 'answers.jsonl'
    cli.main(['law', 'answer', '--items', str(items), '--model', 'A', '--out', str(out), '--workers', '1'])
    rows = [json.loads(l) for l in out.read_text(encoding='utf-8').splitlines()]
    assert len(rows) == 2 and len({r['run_fp'] for r in rows}) == 1 and (tmp_path / 'answers.jsonl.run.json').exists()
    with pytest.raises(SystemExit):                                   # same file, another model
        cli.main(['law', 'answer', '--items', str(items), '--model', 'B', '--out', str(out), '--resume'])
    with pytest.raises(SystemExit):                                   # no --resume: never appends
        cli.main(['law', 'answer', '--items', str(items), '--model', 'A', '--out', str(out)])
    with pytest.raises(SystemExit):                                   # same model, other generation settings
        cli.main(['law', 'answer', '--items', str(items), '--model', 'A', '--out', str(out), '--resume', '--reasoning-effort', 'high'])
    cli.main(['law', 'answer', '--items', str(items), '--model', 'A', '--out', str(out), '--resume'])   # same config: nothing to do
    assert len(out.read_text(encoding='utf-8').splitlines()) == 2


def test_dated_question_and_reasoning_effort_are_sent(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, 'Chat', _FakeChatFactory)
    _FakeChatFactory.sent = []
    items, out = _files(tmp_path, 1), tmp_path / 'a.jsonl'
    cli.main(['law', 'answer', '--items', str(items), '--model', 'A', '--out', str(out), '--reasoning-effort', 'high',
              '--extra-body', '{"top_k": 5}'])
    s = _FakeChatFactory.sent[0]
    assert s['user'].startswith('Câu hỏi gửi ngày 01/02/2020.') and s['reasoning_effort'] == 'high' and s['extra_body'] == {'top_k': 5}
    run = json.loads((tmp_path / 'a.jsonl.run.json').read_text(encoding='utf-8'))
    assert run['generation'] == {'reasoning_effort': 'high', 'extra_body': {'top_k': 5}} and run['input'] == 'question_with_date'


def test_judge_resume_regrades_a_changed_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, 'Chat', _FakeChatFactory)
    items, ans, out = _files(tmp_path, 2), tmp_path / 'a.jsonl', tmp_path / 'g.jsonl'
    ans.write_text(''.join(json.dumps({'id': f'law-00000000000{k}', 'answer': 'x'}) + '\n' for k in range(2)), encoding='utf-8')
    cli.main(['law', 'judge', '--items', str(items), '--answers', str(ans), '--out', str(out), '--workers', '1'])
    assert len(out.read_text(encoding='utf-8').splitlines()) == 2
    cli.main(['law', 'judge', '--items', str(items), '--answers', str(ans), '--out', str(out), '--resume', '--workers', '1'])
    assert len(out.read_text(encoding='utf-8').splitlines()) == 2                 # nothing changed: nothing graded again
    ans.write_text(json.dumps({'id': 'law-000000000000', 'answer': 'changed'}) + '\n'
                   + json.dumps({'id': 'law-000000000001', 'answer': 'x'}) + '\n', encoding='utf-8')
    cli.main(['law', 'judge', '--items', str(items), '--answers', str(ans), '--out', str(out), '--resume', '--workers', '1'])
    rows = [json.loads(l) for l in out.read_text(encoding='utf-8').splitlines()]
    assert len(rows) == 3 and rows[-1]['id'] == 'law-000000000000'               # only the changed answer was graded again
