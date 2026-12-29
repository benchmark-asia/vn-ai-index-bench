"""Foreign-script rule (foreign-script-1), the same on both benchmarks and on the official leaderboard since 03/12/2026: an
answer that writes words in another script (Han, kana, hangul, Cyrillic, Thai, Arabic, Devanagari) in place of Vietnamese is
wrong, whatever the judge said. It runs after the judge: no extra judge call; the judge's verdict is kept in verdict_before.
CJK punctuation is not counted. A foreign term that a question itself needs (for example the name of a foreign document the
asker must obtain) is allowed on that question only; ALLOWED lists such terms per public question id (none so far: the
leaderboard's exceptions are all on private ranking questions)."""
import re

RULE_V = 'foreign-script-1'
SCRIPTS = {'han': '㐀-䶿一-鿿豈-﫿\U00020000-\U0002ebef', 'kana': '぀-ヿ',
           'hangul': 'ᄀ-ᇿ가-힯', 'cyrillic': 'Ѐ-ӿ', 'thai': '฀-๿',
           'arabic': '؀-ۿ', 'devanagari': 'ऀ-ॿ'}
RX = {k: re.compile('[' + v + ']+') for k, v in SCRIPTS.items()}
ALLOWED = {}                                # question id -> foreign terms the question itself needs


def found(answer, item_id=''):
    """{script: sorted distinct runs} of foreign script in the answer, this question's allowed terms left out"""
    a = answer or ''
    for term in ALLOWED.get(item_id, ()):
        a = a.replace(term, ' ')
    return {k: sorted(set(r.findall(a))) for k, r in RX.items() if r.search(a)}


def apply(row, answer, item_id):
    """the graded row with the rule applied: verdict 'wrong' when the answer has foreign script, with verdict_before /
    correct_before (the judge's) and script_penalty {scripts, chars}"""
    row = dict(row, script_rule=RULE_V)
    hits = found(answer, item_id)
    if not hits:
        return row
    return dict(row, verdict_before=row.get('verdict'), correct_before=row.get('correct'),
                script_penalty={'scripts': sorted(hits), 'chars': sorted({c for v in hits.values() for c in v})},
                verdict='wrong', correct=False)
