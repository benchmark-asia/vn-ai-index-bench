"""foreign-script-1: offline tests (no network, scripted judge replies)."""
import json

from vnbench import script_rule as SR
from vnbench.hcc import judge as hj
from vnbench.law import judge as lj
from vnbench.law import prompts as LP


def test_found_scripts():
    assert SR.found('Nộp tại Công安 tỉnh') == {'han': ['安']}
    assert set(SR.found('bị 퇴 về, исчерпывающая, เล็กน้อย, طبيعة, प्रत्येक, ひらがな')) == {
        'hangul', 'cyrillic', 'thai', 'arabic', 'devanagari', 'kana'}
    assert SR.found('Thủ tục “A”、«B» – bình thường。') == {}            # punctuation only


def test_apply_keeps_judge_verdict():
    r = SR.apply({'id': 'x', 'verdict': 'correct', 'correct': True}, 'lý理由 cho người nộp', 'x')
    assert (r['verdict'], r['correct'], r['verdict_before'], r['correct_before']) == ('wrong', False, 'correct', True)
    assert r['script_penalty'] == {'scripts': ['han'], 'chars': ['理由']} and r['script_rule'] == SR.RULE_V
    clean = SR.apply({'id': 'x', 'verdict': 'partial', 'correct': False}, 'Sở Y tế, 10 ngày', 'x')
    assert clean['verdict'] == 'partial' and 'verdict_before' not in clean and clean['script_rule'] == SR.RULE_V


def test_allowed_term_only_on_its_question(monkeypatch):
    monkeypatch.setattr(SR, 'ALLOWED', {'q1': ('가족관계증명서',)})
    assert SR.found('dùng 가족관계증명서', 'q1') == {}
    assert SR.found('dùng 가족관계증명서', 'q2') == {'hangul': ['가족관계증명서']}


def test_law_judge_applies_rule():
    item = {'id': 'law-x', 'question': 'q', 'legal_basis': [], 'answer': {'text': 'k', 'decisive_facts': [], 'must_not_say': []}}
    sheet = [{'id': 'p1', 'asked': 'q', 'answer': 'k', 'enough': '', 'flip': '', 'wrong_if': ''}]
    reply = json.dumps({'parts': [{'id': 'p1', 'reply': 'k', 'result': 'same'}], 'side': [], 'harm': [], 'why': 'ok'})
    g = lj.grade(lambda system, user, seed=None: reply, None, None, None, item, sheet, 'Câu trả lời đúng nhưng có 登记.')
    assert g['verdict'] == 'wrong' and g['verdict_before'] == 'correct' and g['judge'] == LP.JUDGE_VERSION


def test_hcc_judge_applies_rule():
    item = {'id': 'hccp-x', 'question': 'q', 'answer': {'text': 'Sở Y tế', 'decisive_facts': [{'id': 'f1', 'text': 'Sở Y tế'}],
                                                        'answerer': 'a', 'answered_at': None, 'as_of': '2026-11-01'}}
    table = {'asked': ['cơ quan'], 'side': [], 'decisive': [{'asked': 'cơ quan', 'fact': 'Sở Y tế'}]}
    reply = json.dumps({'verdict': 'correct', 'missing': [], 'contradicted': [], 'why': 'ok', 'side_wrong': [], 'action_wrong': []})
    g = hj.grade(lambda system, user, seed=None: reply, item, table, 'Nộp tại Sở Y tế (衛生局).')
    assert g['verdict'] == 'wrong' and g['verdict_before'] == 'correct'
    g = hj.grade(lambda system, user, seed=None: reply, item, table, 'Nộp tại Sở Y tế.')
    assert g['verdict'] == 'correct' and 'script_penalty' not in g
