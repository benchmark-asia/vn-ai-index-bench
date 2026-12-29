"""law-judge-v2.1: 3 independent votes per answer, majority decides; the same rule as the official leaderboard.
correct = a majority of votes pass; a vote fails when its verdict is not 'correct' OR it names a must-not-say item the answer
stated. verdict = 'correct' if correct, else 'wrong' if a majority of (effective) votes say wrong, else 'partial'.
An empty answer is wrong by rule, with no judge call. After the votes, the foreign-script rule (vnbench/script_rule.py):
foreign script in place of Vietnamese = wrong."""
import collections
import json
import re

from . import prompts as P
from .. import script_rule

FAIL_VERDICTS = ('wrong', 'partial')
TRIES = 3                                   # an unreadable judge reply is asked again, never filed as a verdict


def extract_json(text):
    """the first JSON object in a reply (code fences allowed)"""
    t = re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$', '', text or '', flags=re.S)
    dec = json.JSONDecoder()
    for m in re.finditer(r'\{', t):
        try:
            obj, _ = dec.raw_decode(t, m.start())
            if isinstance(obj, dict):
                return obj
        except ValueError:
            continue
    raise ValueError('no JSON object')


def basis_text(item):
    out = []
    for b in item['legal_basis']:
        where = f'{b.get("doc_type") or ""} {b.get("doc_key") or b.get("doc") or ""} {b.get("article") or ""}'.strip()
        out.append(f'- {where}: «{b["quote"]}»')
    return '\n'.join(out)


def _mns_lines(mns):
    rows = []
    for k, m in enumerate(mns or [], 1):
        rows.append(f'- {m["id"]}: {m["text"]}' if isinstance(m, dict) else f'- m{k}: {m}')
    return '\n'.join(rows) or '(không có)'


def judge_messages(item, answer):
    a = item['answer']
    user = P.JUDGE_USER.format(question=item.get('question_with_date') or item['question'], answer=a['text'],
                               facts='\n'.join(f'- {f["id"]}: {f["text"]}' for f in a['decisive_facts']),
                               mns=_mns_lines(a.get('must_not_say')), basis=basis_text(item), response=answer)
    return P.JUDGE_SYSTEM, user


def one_vote(chat, item, answer, vote):
    """chat(system, user, seed) -> reply text. Returns the parsed vote."""
    system, user = judge_messages(item, answer)
    last = None
    for t in range(TRIES):
        reply = chat(system, user, seed=vote * 10 + t)
        try:
            js = extract_json(reply)
        except ValueError as e:
            last = e
            continue
        if js.get('verdict') in ('correct', 'partial', 'wrong'):
            return {'verdict': js['verdict'], 'missing': [str(x) for x in js.get('missing') or []],
                    'said_wrong': [str(x) for x in js.get('said_wrong') or []],
                    'contradicted': [str(x) for x in js.get('contradicted') or []], 'why': js.get('why', '')}
        last = ValueError(f'unreadable: {reply[:200]}')
    raise RuntimeError(f'judge: no valid reply after {TRIES} tries: {last}')


def vote_fails(v):
    return v['verdict'] in FAIL_VERDICTS or bool(v.get('said_wrong'))


def grade(chat, item, answer):
    if not (answer or '').strip():
        return {'id': item['id'], 'verdict': 'wrong', 'correct': False, 'votes': [], 'judged_by': 'rule_no_answer'}
    votes = [one_vote(chat, item, answer, v) for v in range(P.JUDGE_VOTES)]
    fails = [vote_fails(v) for v in votes]
    correct = sum(fails) * 2 < len(votes)
    eff = ['wrong' if v['said_wrong'] else v['verdict'] for v in votes]
    cnt = collections.Counter(eff)
    verdict = 'correct' if correct else ('wrong' if cnt['wrong'] * 2 > len(votes) else 'partial')
    lead = next((v for v, e in zip(votes, eff) if e == verdict), votes[0])
    return script_rule.apply({'id': item['id'], 'verdict': verdict, 'correct': correct, 'votes': votes, 'missing': lead['missing'],
                              'contradicted': lead['contradicted'], 'why': lead['why'], 'judge': P.JUDGE_VERSION,
                              'judged_by': 'judge_model'}, answer, item['id'])
