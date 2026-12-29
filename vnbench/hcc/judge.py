"""The hcc-vn judge (hcc-judge-v13), the same procedure as the official leaderboard:
1. a grading table per question, made once from the question, the official answer and its decisive facts (no answer seen)
   and shared by every answer to that question; a key that says the procedure is abolished / no longer performed gets its
   table from code (each asked point = that statement), as on the leaderboard; then the ACTION facts the official answer
   states outside the decisive points (who files, where / to whom, deciding authority, fee, the asker's own deadline);
2. each answer is graded against the table; a "wrong" is graded again, a split is settled by a third grading, majority
   wins; an answer that states another filer / place / authority / fee / deadline INSTEAD OF an action fact, with a
   sentence quoted from the answer, is wrong; leaving an action fact out costs nothing;
3. a "partial" is read again point by point REREADS times, each reading given the first gradings' contradictions to rule
   on one by one; when most readings find an action fact stated otherwise (quoted) it becomes "wrong"; when most readings
   find every decisive point stated it becomes "correct", but a reading that leaves a flag unruled or upholds one with a
   quote does not count as correct.
Only "correct" counts (strict accuracy). An empty answer is wrong by rule, with no judge call. After the judge, the
foreign-script rule (vnbench/script_rule.py): foreign script in place of Vietnamese = wrong."""
import re
import unicodedata

from . import prompts as P
from .. import script_rule
from ..law.judge import extract_json

TRIES = 3                                   # an unreadable judge reply is asked again, never filed as a verdict
VERDICTS = ('correct', 'partial', 'wrong', 'undecided')
STATUSES = ('stated', 'detail_wrong', 'vague', 'missing', 'contradicted')
ABOLISHED = re.compile(r'^Thủ tục này (đã bị bãi bỏ|không (còn )?thực hiện)')


def official(item):
    a = item['answer']
    return f'CÂU TRẢ LỜI CHÍNH THỨC ({a.get("answerer") or "cơ quan"}, ngày {a.get("answered_at") or a.get("as_of")}):\n{a["text"]}'


def _ask(chat, system, user, ok):
    last = None
    for _ in range(TRIES):
        try:
            js = extract_json(chat(system, user))
        except ValueError as e:
            last = e
            continue
        if ok(js):
            return js
        last = ValueError(f'reply without the expected fields: {str(js)[:200]}')
    raise RuntimeError(f'judge: no valid reply after {TRIES} tries: {last}')


def make_table(chat, item):
    """the grading table of one question: {'asked', 'decisive': [{'asked', 'fact'}], 'side'}"""
    facts = '\n'.join(f'- {f["text"]}' for f in item['answer']['decisive_facts'])
    js = _ask(chat, P.POINTS_PROMPT, f'CÂU HỎI:\n{item["question"]}\n\n{official(item)}\n\nÝ BẮT BUỘC:\n{facts}',
              lambda j: isinstance(j.get('decisive'), list) and isinstance(j.get('asked'), list))
    t = {k: js.get(k) or [] for k in ('asked', 'decisive', 'side')}
    lines = [x[2:].strip() for x in item['answer']['text'].split('\n') if x.startswith('- ')]
    if lines and ABOLISHED.match(lines[0]) and t['asked']:
        t = {'asked': t['asked'], 'decisive': [{'asked': a, 'fact': lines[0]} for a in t['asked']], 'side': lines[1:],
             'built': 'code: abolished / suspended procedure'}
    if not t['decisive']:
        raise RuntimeError(f'{item["id"]}: grading table without a decisive point')
    js = _ask(chat, P.ACTION_PROMPT, f'CÂU HỎI:\n{item["question"]}\n\n{official(item)}\n\nBẢNG CHẤM:\n{table_text(t)}',
              lambda j: isinstance(j.get('action'), list))
    t['action'] = [str(x) for x in js['action'] if str(x).strip()]
    return t


def table_text(t, numbered=False):
    dec = '\n'.join((f'{i}. ' if numbered else '- ') + (f'[{d.get("asked", "")}] {d.get("fact", "")}' if isinstance(d, dict) else str(d))
                    for i, d in enumerate(t['decisive'], 1))
    side = '\n'.join(f'- {s}' for s in t['side'])
    act = '\n'.join(f'- {a}' for a in t.get('action') or [])
    return (f'ĐIỂM ĐƯỢC HỎI:\n' + '\n'.join(f'- {a}' for a in t['asked'])
            + f'\n\nÝ QUYẾT ĐỊNH:\n{dec or ("(không có)" if numbered else "- (không có)")}\n\nÝ PHỤ:\n{side or "- (không có)"}'
            + (f'\n\nÝ HÀNH ĐỘNG (không bắt buộc nêu; nêu khác thay cho ý này là sai):\n{act}' if act else ''))


def _norm(s):
    s = unicodedata.normalize('NFC', str(s or '')).lower()
    s = re.sub(r'\[citation:\d+\]', ' ', s)                   # citation markers some answer services add
    return ' '.join(re.findall(r'[^\W_]+', s))                 # words and numbers only: markdown, punctuation, dashes ignored


def quote_found(quote, answer):
    """every piece of the quote (split at "..." / "…") of 8+ chars is in the answer, up to case / markdown / spaces"""
    a = _norm(answer)
    parts = [p for p in (_norm(x) for x in re.split(r'\.\.\.|…', str(quote or ''))) if len(p) >= 8]
    return bool(parts) and all(p in a for p in parts)


def _quoted(items, answer):
    return [x for x in items or [] if isinstance(x, dict) and quote_found(x.get('quote'), answer)]


def reread_verdict(js, n_points, answer, official_date, has_action=False, flags=()):
    """the verdict of one point-by-point reading: "wrong" only for an action fact stated otherwise (quoted); any other
    contradiction found keeps the answer not correct ("partial"); an unruled or upheld (quoted) first-grading flag blocks
    "correct" """
    v = _reading(js, n_points, answer, official_date)
    if has_action and _quoted(js.get('action_wrong'), answer) and v != 'undecided':
        v = 'wrong'
    elif v == 'wrong':
        v = 'partial'
    rulings = [x for x in js.get('flag_rulings') or [] if isinstance(x, dict)]
    upheld = [x for x in rulings if x.get('upheld') is True and quote_found(x.get('quote'), answer)]
    if v == 'correct' and ((flags and len(rulings) < len(flags)) or upheld):
        v = 'partial'
    return v


def _reading(js, n_points, answer, official_date):
    """the point-by-point verdict as in v12; a "contradicted" point or a wrong side point must quote the answer"""
    pts = {int(p.get('n', 0)): p for p in js.get('points') or [] if isinstance(p, dict) and str(p.get('n', '')).isdigit()}
    st = []
    for i in range(1, n_points + 1):
        p = pts.get(i)
        s = (p or {}).get('status')
        if s not in STATUSES:
            s = 'missing'
        if s == 'contradicted' and not quote_found((p or {}).get('quote'), answer):
            s = 'vague'
        st.append(s)
    side_ok = [x for x in js.get('side_wrong') or [] if isinstance(x, dict) and quote_found(x.get('quote'), answer)]
    concl = js.get('conclusion') if js.get('conclusion') in ('same', 'opposite', 'none') else 'same'
    later = js.get('later_document') if isinstance(js.get('later_document'), dict) else None
    contra = 'contradicted' in st or concl == 'opposite'
    if later and contra and str(later.get('issued') or '') > str(official_date or '9999') and quote_found(later.get('quote'), answer):
        return 'undecided'
    if js.get('other_procedure') is True or concl in ('opposite', 'none') or 'contradicted' in st:
        return 'wrong'
    if n_points and st.count('missing') * 2 > n_points:
        return 'wrong'
    if any(s != 'stated' for s in st) or side_ok:
        return 'partial'
    return 'correct'


def _once(chat, item, table, answer):
    js = _ask(chat, P.JUDGE_PROMPT, f'CÂU HỎI:\n{item["question"]}\n\n{official(item)}\n\nBẢNG CHẤM:\n{table_text(table)}'
                                    f'\n\nCÂU TRẢ LỜI CẦN CHẤM:\n{answer}', lambda j: j.get('verdict') in VERDICTS)
    v, contra = js['verdict'], [str(x) for x in js.get('contradicted') or []]
    aw = _quoted(js.get('action_wrong'), answer) if table.get('action') else []
    if aw and v != 'undecided':
        v = 'wrong'
        contra += [f'Ý hành động bị nêu khác: {x.get("action", "")} -- "{x.get("quote", "")}"' for x in aw]
    return {'verdict': v, 'missing': [str(x) for x in js.get('missing') or []], 'contradicted': contra, 'why': js.get('why', '')}


def _reread(chat, item, table, answer, flags=()):
    fl = '\n'.join(f'- {f}' for f in flags) or '- (không có)'
    js = _ask(chat, P.REREAD_PROMPT, f'CÂU HỎI:\n{item["question"]}\n\n{official(item)}\n\nBẢNG CHẤM:\n'
                                     f'{table_text(table, numbered=True)}\n\nCÁC ĐIỂM LƯỢT CHẤM TRƯỚC CHO LÀ SAI:\n{fl}'
                                     f'\n\nCÂU TRẢ LỜI CẦN CHẤM:\n{answer}',
              lambda j: isinstance(j.get('points'), list))
    a = item['answer']
    return {'verdict': reread_verdict(js, len(table['decisive']), answer, a.get('answered_at') or a.get('as_of'),
                                      bool(table.get('action')), flags), 'stage': 'reread'}


def combine(runs):
    """the verdict picked from the first gradings (a wrong confirmed by a majority)"""
    votes = [r['verdict'] for r in runs]
    if votes.count('wrong') >= 2:
        return next(r for r in runs if r['verdict'] == 'wrong')
    rest = [v for v in votes if v != 'wrong']
    top = 'partial' if len(rest) == 2 and rest[0] != rest[1] else rest[0]
    if top in rest:
        return next(r for r in runs if r['verdict'] == top)
    return {'verdict': top, 'missing': [], 'contradicted': [], 'why': 'split vote'}


def grade(chat, item, table, answer):
    """-> {'id', 'verdict', 'correct', 'judged_by', 'missing', 'contradicted', 'why', 'votes', 'judge'}"""
    base = {'id': item['id'], 'judge': P.JUDGE_VERSION}
    if not (answer or '').strip():
        return {**base, 'verdict': 'wrong', 'correct': False, 'judged_by': 'rule_no_answer', 'missing': [], 'contradicted': [],
                'why': 'empty answer (wrong by rule)', 'votes': []}
    runs = [_once(chat, item, table, answer)]
    if runs[0]['verdict'] == 'wrong':
        runs.append(_once(chat, item, table, answer))
        if runs[1]['verdict'] != 'wrong':
            runs.append(_once(chat, item, table, answer))
    pick = dict(combine(runs))
    votes = [r['verdict'] for r in runs]
    if pick['verdict'] == 'partial':
        flags = sorted({c for r in runs for c in r['contradicted'] if c})
        rr = [_reread(chat, item, table, answer, flags)['verdict'] for _ in range(P.REREADS)]
        votes += [f'reread:{v}' for v in rr]
        k = rr.count('correct')
        if rr.count('wrong') * 2 > len(rr):
            pick = {'verdict': 'wrong', 'missing': pick['missing'], 'contradicted': pick['contradicted'],
                    'why': f'Đọc lại {len(rr)} lượt: {rr.count("wrong")}/{len(rr)} lượt thấy ý hành động bị nêu khác (có trích '
                           f'dẫn) -> Sai. ' + pick['why']}
        elif k * 2 > len(rr):
            pick = {'verdict': 'correct', 'missing': [], 'contradicted': [],
                    'why': f'Đọc lại {len(rr)} lượt theo từng ý quyết định: {k}/{len(rr)} lượt thấy đủ mọi ý -> Đúng. '
                           f'Lượt chấm đầu (Đúng một phần): {pick["why"]}'}
    return script_rule.apply({**base, **pick, 'correct': pick['verdict'] == 'correct', 'judged_by': 'judge', 'votes': votes},
                             answer, item['id'])
