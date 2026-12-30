"""The official law marker, the same steps and the same words as on the leaderboard.
1. sheet: what the question asks and the right result of each part, written once per question from question and key, before any answer is seen.
2. votes: the answer is compared with the sheet twice, a third time when the two differ. Right = every part has the same result and nothing false harms the asker.
3. every answer is read blind, up to three times, by a judge of another maker. When it agrees with the votes, the grade stands.
4. when it does not, a stronger model of a third maker reads the answer with the same instruction, without seeing what the first two said, and decides alone. One exception: an answer the
   votes refused because of the document the person asked for stays refused.
5. an answer that is right so far, but on which a reader noted a possible false statement, is opened once more by the third maker's model. A real legal mistake (a false rule, amount or
   deadline, a wrong office, a replaced law used as the one in force, a wrong legal ground) makes it "partial". This step can only lower a grade.
An empty answer is wrong by rule, with no judge call. Last, the foreign-script rule (vnbench/script_rule.py): foreign script in place of Vietnamese = wrong."""
import json
import re

from . import prompts as P
from .. import script_rule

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


def ask(chat, system, user, seed, good):
    """chat(system, user, seed) -> reply text; the parsed JSON once `good` accepts it"""
    last = None
    for t in range(TRIES):
        reply = chat(system, user, seed=seed * 10 + t)
        try:
            js = extract_json(reply)
            if good(js):
                return js
            last = ValueError(f'unreadable: {reply[:200]}')
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            last = e
    raise RuntimeError(f'judge: no valid reply after {TRIES} tries: {last}')


def question_of(item):
    return item.get('question_with_date') or item['question']


def make_sheet(chat, item):
    """[{id, asked, answer, enough, flip, wrong_if}]: one line for each thing the person asks"""
    a = item['answer']
    user = P.SHEET_USER.format(question=question_of(item), answer=a['text'], facts='\n'.join(f'- {f["id"]}: {f["text"]}' for f in a['decisive_facts']))
    js = ask(chat, P.SHEET_SYSTEM, user, 0, lambda js: js['parts'] and all(p['id'] and p['asked'] and p['answer'] for p in js['parts']))
    return [{k: str(p.get(k) or '') for k in ('id', 'asked', 'answer', 'enough', 'flip', 'wrong_if')} for p in js['parts']]


def one_vote(chat, item, sheet, answer, vote):
    def line(p):
        return f'- {p["id"]}. Hỏi: {p["asked"]}\n  answer: {p["answer"]}' + ''.join(f'\n  {k}: {p[k]}' for k in ('enough', 'flip', 'wrong_if') if p[k])
    user = P.PARTS_USER.format(question=question_of(item), sheet='\n'.join(map(line, sheet)), answer=item['answer']['text'], response=answer)
    asked = {p['id']: p for p in sheet}
    js = ask(chat, P.PARTS_SYSTEM, user, vote, lambda js: {str(p['id']) for p in js['parts'] if p['result'] in ('same', 'opposite', 'absent')} == set(asked))
    got = {str(p['id']): p for p in js['parts']}
    harm = [h for h in js.get('harm') or [] if isinstance(h, dict) and h.get('reply') and h.get('key')]
    same = [i for i in asked if got[i]['result'] == 'same']
    return {'failed': [i for i in asked if i not in same], 'harm': bool(harm), 'verdict': 'correct' if len(same) == len(asked) and not harm else 'partial' if same else 'wrong',
            'missing': [f'{asked[i]["asked"]} → {asked[i]["answer"]}' for i in asked if got[i]['result'] == 'absent'],
            'contradicted': [f'{got[i].get("reply")} ≠ {asked[i]["answer"]}' for i in asked if got[i]['result'] == 'opposite'] + [f'{h["reply"]} ≠ {h["key"]}' for h in harm],
            'side': [str(s) for s in js.get('side') or []], 'why': str(js.get('why') or '')}


def blind_read(chat, item, answer, seed):
    """{main, false, why}: question, key and whole answer, without the sheet and without what others said"""
    js = ask(chat, P.SECOND_SYSTEM, P.SECOND_USER.format(question=question_of(item), answer=item['answer']['text'], response=answer), seed,
             lambda js: js['main'] in ('same', 'different') and js['false'] in ('yes', 'no'))
    return {k: js.get(k) for k in ('main', 'false', 'why')}


def objections(chat, item, answer):
    """the blind votes of the second maker's judge, up to and including the first that objects; that one is the last"""
    votes = []
    for v in range(P.SECOND_VOTES):
        votes.append(blind_read(chat, item, answer, v))
        if objects(votes[-1]):
            break
    return votes


def objects(vote):
    return vote['main'] == 'different' or vote['false'] == 'yes'


DOCUMENT = re.compile(r'\d+/\d{4}|Điều \d+|khoản \d+|Nghị định|Thông tư|Nghị quyết|Quyết định số|(?:Bộ )?[Ll]uật [A-ZĐ]')


def names_document(vote, sheet):
    """the votes refused a part whose right result is a document or an article: the person asked for it, and the other judges are told to overlook law numbers"""
    return any(DOCUMENT.search(p['answer']) for p in sheet if p['id'] in vote['failed'])


def undecided(votes, sheet):
    """the refusing votes each failed something else, no part (nor harm) twice: the third judge decides"""
    kinds = [set(v['failed']) | ({'harm'} if v['harm'] else set()) for v in votes if v['verdict'] != 'correct']
    return len(sheet) > 1 and len(kinds) > 1 and all(sum(k in x for x in kinds) < 2 for k in set().union(*kinds))


NOTED = re.compile(r'trong khi|theo đáp án chuẩn|trái (?:với|đáp)|thay vì|khác (?:với )?đáp án|mâu thuẫn|không phù hợp với đáp án|đáp án chuẩn (?:nêu|ghi|xác định|quy định|là|áp dụng)|sai', re.I)


def notes_of(lead, second):
    """the possible false statements the earlier readers noted"""
    return [x for x in lead['side'] if NOTED.search(x)] + [str(v['why']) for v in second if v['false'] == 'yes' and v.get('why')]


def last_look(chat, item, answer, notes):
    """{mistake, kind, reply_says, reference_says}: does an answer that is right on what was asked also contain a real legal mistake"""
    user = P.LAST_USER.format(q=question_of(item), a=item['answer']['text'], r=answer, n='\n'.join('- ' + x for x in notes))
    js = ask(chat, P.LAST_SYSTEM, user, 0, lambda js: js['mistake'] in ('yes', 'no'))
    return {k: js.get(k) for k in ('mistake', 'kind', 'reply_says', 'reference_says')}


def grade(vote_chat, second_chat, third_chat, last_chat, item, sheet, answer):
    if not (answer or '').strip():
        return {'id': item['id'], 'verdict': 'wrong', 'correct': False, 'votes': [], 'judged_by': 'rule_no_answer'}
    votes = []
    for v in range(P.JUDGE_VOTES + 1):
        if v == P.JUDGE_VOTES and len({x['verdict'] == 'correct' for x in votes}) == 1:
            break
        votes.append(one_vote(vote_chat, item, sheet, answer, v))
    correct = sum(v['verdict'] == 'correct' for v in votes) * 2 > len(votes)
    lead = next(v for v in votes if (v['verdict'] == 'correct') == correct)
    row = {'id': item['id'], 'verdict': lead['verdict'], 'correct': correct, 'votes': votes, 'missing': lead['missing'], 'contradicted': lead['contradicted'],
           'why': lead['why'], 'judge': P.JUDGE_VERSION, 'judged_by': 'judge_model'}
    row = script_rule.apply(row, answer, item['id'])
    if not row.get('script_penalty'):
        row['second'] = objections(second_chat, item, answer)
        disagree = (objects(row['second'][-1]) == row['correct'] or not row['correct'] and undecided(votes, sheet)) and (row['correct'] or not names_document(lead, sheet))
        row['third'] = blind_read(third_chat, item, answer, 0) if disagree else None
        if disagree and objects(row['third']) == row['correct']:             # the third judge turns the grade
            if row['correct']:
                row.update(verdict='partial', correct=False, contradicted=[str(row['third']['why'] or '')])
            else:
                row.update(verdict='correct', correct=True, missing=[], contradicted=[], restored=True)
        notes = notes_of(lead, row['second']) if row['correct'] else []
        row['last'] = last_look(last_chat, item, answer, notes) if notes else None
        if notes and row['last']['mistake'] == 'yes':                         # the only change this step can make
            row.update(verdict='partial', correct=False, contradicted=[f'{row["last"]["reply_says"]} ≠ {row["last"]["reference_says"]}'])
    return row
