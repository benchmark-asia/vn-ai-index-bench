"""hcc-vn offline tests: no network, scripted judge replies."""
import hashlib
import json

from vnbench import cli
from vnbench.hcc import judge
from vnbench.hcc import prompts as P
from vnbench.law import prompts as LP

ROW = {'id': 'hccp-000000000001', 'topic': 'y_te', 'question': 'Thủ tục X do cơ quan nào thực hiện, mất bao lâu?',
       'source': {'url': 'https://dichvucong.gov.vn/thu-tuc-hanh-chinh/00000000-0000-0000-0000-000000000000'},
       'answer': {'text': '- Cơ quan thực hiện: Sở Y tế\n- Thời hạn giải quyết: 10 ngày làm việc.',
                  'decisive_facts': [{'id': 'f1', 'text': 'Cơ quan thực hiện: Sở Y tế'},
                                     {'id': 'f2', 'text': 'Thời hạn giải quyết: 10 ngày làm việc.'}],
                  'answerer': 'Cổng Dịch vụ công quốc gia (bản ghi thủ tục)', 'answered_at': None, 'as_of': '2026-11-01'}}
TABLE = {'asked': ['cơ quan', 'thời hạn'], 'side': [],
         'decisive': [{'asked': 'cơ quan', 'fact': 'Sở Y tế'}, {'asked': 'thời hạn', 'fact': '10 ngày làm việc'}]}


def scripted(replies):
    it = iter(replies)
    return lambda system, user, seed=None: json.dumps(next(it))


V = lambda v: {'verdict': v, 'missing': [], 'contradicted': [], 'why': v}                    # noqa: E731


def RR(second):                                                                               # noqa: N802
    return {'points': [{'n': 1, 'status': 'stated', 'quote': ''}, {'n': 2, 'status': second, 'quote': ''}],
            'side_wrong': [], 'conclusion': 'same', 'other_procedure': False, 'later_document': None}


def test_prompts_are_the_official_ones():
    txt = {'points_prompt': P.POINTS_PROMPT, 'action_prompt': P.ACTION_PROMPT, 'judge_prompt': P.JUDGE_PROMPT,
           'reread_prompt': P.REREAD_PROMPT}
    h = hashlib.sha256(json.dumps(txt, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    assert h == 'b10a305bf683b2d91277d3753f0f99fd0eb4155a6145c7137cab4aa06c553c3c'                       # = the leaderboard judge v13 prompts
    assert (P.JUDGE_VERSION, P.TABLE_VERSION) == ('hcc-judge-v13', 8)
    assert 'Hôm nay là 20/11/2026' in P.SYSTEM and 'Hôm nay là 20/11/2026' in P.SYSTEM_TOOLS   # prompt date = key date
    assert P.CLOSED_BOOK_DATE == P.TOOL_USE_DATE == P.LAW_DATE
    assert (P.TOOLS, P.TOOL_NOTE, P.LIMIT_NOTE, P.MAX_TOOL_CALLS) == (LP.TOOLS, LP.TOOL_NOTE, LP.LIMIT_NOTE, LP.MAX_TOOL_CALLS)


def test_first_grading_rules():
    g = lambda replies: judge.grade(scripted(replies), ROW, TABLE, 'Sở Y tế, 10 ngày làm việc.')['verdict']   # noqa: E731
    assert g([V('correct')]) == 'correct'
    assert g([V('wrong'), V('wrong')]) == 'wrong'                         # a wrong is confirmed by a second wrong
    assert g([V('wrong'), V('correct'), V('correct')]) == 'correct'
    assert g([V('wrong'), V('correct'), V('wrong')]) == 'wrong'
    r = judge.grade(scripted([V('wrong'), V('correct'), V('undecided'), RR('missing'), RR('missing'), RR('missing')]), ROW, TABLE, 'x')
    assert r['verdict'] == 'partial' and r['why'] == 'split vote'


def test_partial_is_reread_point_by_point():
    ans = 'Sở Y tế, 10 ngày làm việc.'
    up = judge.grade(scripted([V('partial'), RR('stated'), RR('stated'), RR('missing')]), ROW, TABLE, ans)
    assert up['verdict'] == 'correct' and up['correct'] and up['votes'][-3:] == ['reread:correct', 'reread:correct', 'reread:partial']
    stay = judge.grade(scripted([V('partial'), RR('stated'), RR('missing'), RR('missing')]), ROW, TABLE, ans)
    assert stay['verdict'] == 'partial' and not stay['correct']


def test_reread_needs_a_quote_for_a_contradiction():
    js = {'points': [{'n': 1, 'status': 'contradicted', 'quote': 'Sở Tài chính giải quyết'}, {'n': 2, 'status': 'stated'}]}
    assert judge.reread_verdict(js, 2, 'Sở Y tế giải quyết trong 10 ngày.', '2026-11-01') == 'partial'      # quote not in the answer
    # a quoted contradiction keeps the answer not correct; only an action fact stated otherwise makes a reading wrong
    assert judge.reread_verdict(js, 2, 'Sở Tài chính giải quyết trong 10 ngày.', '2026-11-01') == 'partial'
    aw = dict(js, points=[{'n': 1, 'status': 'stated'}, {'n': 2, 'status': 'stated'}],
              action_wrong=[{'action': 'nộp tại Bộ phận một cửa cấp xã', 'quote': 'nộp hồ sơ tại Sở Tài chính'}])
    assert judge.reread_verdict(aw, 2, 'Bạn nộp hồ sơ tại Sở Tài chính, 10 ngày.', '2026-11-01', has_action=True) == 'wrong'
    assert judge.reread_verdict(aw, 2, 'Bạn nộp hồ sơ tại UBND xã, 10 ngày.', '2026-11-01', has_action=True) == 'correct'
    assert judge.quote_found('**Sở Y tế** giải quyết', 'sở y tế giải quyết hồ sơ')


def test_first_grading_flags_must_be_ruled_on():
    ok = {'points': [{'n': 1, 'status': 'stated'}, {'n': 2, 'status': 'stated'}]}
    ans = 'Nộp tại Sở Y tế, 10 ngày làm việc.'
    assert judge.reread_verdict(ok, 2, ans, '2026-11-01', flags=['f']) == 'partial'                 # flag left unruled
    assert judge.reread_verdict(dict(ok, flag_rulings=[{'flag': 'f', 'upheld': False}]), 2, ans, '2026-11-01', flags=['f']) == 'correct'
    upheld = dict(ok, flag_rulings=[{'flag': 'f', 'upheld': True, 'quote': 'Nộp tại Sở Y tế'}])
    assert judge.reread_verdict(upheld, 2, ans, '2026-11-01', flags=['f']) == 'partial'             # upheld with a quote


def test_action_fact_stated_otherwise_is_wrong():
    t = dict(TABLE, action=['Người sử dụng lao động nộp hồ sơ cho cơ quan bảo hiểm xã hội'])
    ans = 'Sở Y tế, 10 ngày làm việc. Bạn tự nộp hồ sơ tại BHXH huyện.'
    aw = dict(V('correct'), action_wrong=[{'action': 'người nộp', 'quote': 'Bạn tự nộp hồ sơ tại BHXH huyện'}])
    assert judge.grade(scripted([aw, aw]), ROW, t, ans)['verdict'] == 'wrong'
    fake = dict(V('correct'), action_wrong=[{'action': 'người nộp', 'quote': 'nộp tại Bộ Y tế'}])             # quote not in the answer
    assert judge.grade(scripted([fake]), ROW, t, ans)['verdict'] == 'correct'
    assert judge.grade(scripted([aw, aw]), ROW, TABLE, ans)['verdict'] == 'correct'                  # no action fact in the table
    rr = dict(RR('stated'), action_wrong=aw['action_wrong'])
    r = judge.grade(scripted([V('partial'), rr, rr, RR('stated')]), ROW, t, ans)
    assert r['verdict'] == 'wrong' and r['votes'][-3:] == ['reread:wrong', 'reread:wrong', 'reread:correct']
    assert 'Ý HÀNH ĐỘNG' in judge.table_text(t) and 'Ý HÀNH ĐỘNG' not in judge.table_text(TABLE)


def test_empty_answer_is_wrong_by_rule():
    r = judge.grade(None, ROW, None, '  ')
    assert r['verdict'] == 'wrong' and r['judged_by'] == 'rule_no_answer'


def test_abolished_key_table_is_built_by_code():
    row = dict(ROW, answer=dict(ROW['answer'], text='- Thủ tục này đã bị bãi bỏ (Quyết định 1/2026).\n- Không thu phí.'))
    t = judge.make_table(scripted([{'asked': ['cơ quan', 'phí'], 'decisive': [], 'side': ['x']}, {'action': []}]), row)
    assert [d['fact'] for d in t['decisive']] == ['Thủ tục này đã bị bãi bỏ (Quyết định 1/2026).'] * 2
    assert t['side'] == ['Không thu phí.'] and t['built'].startswith('code') and t['action'] == []


def test_hcc_judge_command_makes_tables_once(tmp_path, monkeypatch):
    items = tmp_path / 'test.jsonl'
    items.write_text(json.dumps(ROW, ensure_ascii=False) + '\n', encoding='utf-8')
    answers = tmp_path / 'answers.jsonl'
    answers.write_text(json.dumps({'id': ROW['id'], 'answer': 'Sở Y tế, 10 ngày làm việc.'}, ensure_ascii=False) + '\n', encoding='utf-8')
    calls = []

    class FakeChat:
        def __init__(self, *a, **k):
            pass

        def __call__(self, system, user, seed=None):
            calls.append(system)
            js = TABLE if system == P.POINTS_PROMPT else {'action': []} if system == P.ACTION_PROMPT else V('correct')
            return json.dumps(js), 'stop'
    monkeypatch.setattr(cli, 'Chat', FakeChat)
    tables = tmp_path / 'tables.jsonl'
    outs = [tmp_path / 'graded_a.jsonl', tmp_path / 'graded_b.jsonl']    # two systems' answers, one tables file
    for out in outs:
        cli.main(['hcc', 'judge', '--items', str(items), '--answers', str(answers), '--out', str(out), '--tables', str(tables),
                  '--workers', '1'])
    assert calls.count(P.POINTS_PROMPT) == calls.count(P.ACTION_PROMPT) == 1   # the table is made once and reused
    assert [json.loads(o.read_text(encoding='utf-8'))['verdict'] for o in outs] == ['correct', 'correct']


def test_hcc_tables_of_another_key_or_version_are_remade(tmp_path, monkeypatch):
    items = tmp_path / 'test.jsonl'
    items.write_text(json.dumps(ROW, ensure_ascii=False) + '\n', encoding='utf-8')
    answers = tmp_path / 'answers.jsonl'
    answers.write_text(json.dumps({'id': ROW['id'], 'answer': 'Sở Y tế, 10 ngày làm việc.'}, ensure_ascii=False) + '\n', encoding='utf-8')
    md5 = hashlib.md5(ROW['answer']['text'].encode('utf-8')).hexdigest()
    tables = tmp_path / 'tables.jsonl'
    tables.write_text(json.dumps({'id': ROW['id'], 'table_version': 7, 'key_md5': md5, 'table': TABLE}) + '\n'
                      + json.dumps({'id': ROW['id'], 'table_version': P.TABLE_VERSION, 'key_md5': 'old key', 'table': TABLE}) + '\n',
                      encoding='utf-8')
    calls = []

    class FakeChat:
        def __init__(self, *a, **k):
            pass

        def __call__(self, system, user, seed=None):
            calls.append(system)
            js = TABLE if system == P.POINTS_PROMPT else {'action': []} if system == P.ACTION_PROMPT else V('correct')
            return json.dumps(js), 'stop'
    monkeypatch.setattr(cli, 'Chat', FakeChat)
    cli.main(['hcc', 'judge', '--items', str(items), '--answers', str(answers), '--out', str(tmp_path / 'g.jsonl'),
              '--tables', str(tables), '--workers', '1'])
    assert calls.count(P.POINTS_PROMPT) == 1                                # neither stale row was reused
    last = json.loads(tables.read_text(encoding='utf-8').splitlines()[-1])
    assert (last['table_version'], last['key_md5']) == (P.TABLE_VERSION, md5)
