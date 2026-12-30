"""vnbench: run, grade and score a model on a benchmark of the Vietnam AI Index with the official prompts, tools and judges.
Every answer file carries the run's identity (model, endpoint, prompt, generation settings, data): a resume under another
configuration is refused; every grade is bound to the answer, the key and the judge it was made with.

  vnbench law answer   --items test.jsonl --model M [--base-url U] [--api-key-env E] --out answers.jsonl [--tools brave]
  vnbench law judge    --items test.jsonl --answers answers.jsonl --out graded.jsonl [--sheets sheets.jsonl]
  vnbench law score    --items test.jsonl --graded graded.jsonl --system-id NAME [--track closed_book|tool_use]
                       (needs a grade for every question of the set; --partial prints a row marked official: false)
  vnbench law check    --items test.jsonl --answers answers.jsonl          (submission format check)
  vnbench hcc answer | judge | score | check   the same commands for hcc-vn; `hcc judge` also writes the grading tables
                       (--tables, one per question, made once and shared by every system's answers)
Items: data/test.jsonl or data/test.parquet of the Hugging Face dataset (gated; accept the terms first).
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import sys
import time
from urllib.parse import urlparse

from . import __version__
from . import search as S
from .client import Chat, ClaudeChat, GeminiChat
from .law import agent, judge
from .law import prompts as P
from .hcc import agent as hcc_agent
from .hcc import judge as hcc_judge
from .hcc import prompts as HP
from .score import board_row
from .tools import Tools


def load_items(path):
    if str(path).endswith('.parquet'):
        import pyarrow.parquet as pq
        return pq.read_table(path).to_pylist()
    return [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]


def read_jsonl(path):
    import os
    if not os.path.exists(path):
        return []
    return [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]


def append(path, row, lock):
    with lock, open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')


def sha(x):
    if not isinstance(x, (bytes, str)):
        x = json.dumps(x, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(x.encode('utf-8') if isinstance(x, str) else x).hexdigest()


def question_of(it):
    """the model input: the question with its asking date in front (law-vn `question_with_date`), else the question"""
    return it.get('question_with_date') or it['question']


def generation(a):
    """the answer request settings sent to the endpoint and recorded in the run identity"""
    extra = {}
    if getattr(a, 'reasoning_effort', None):
        extra['reasoning_effort'] = a.reasoning_effort
    if getattr(a, 'extra_body', None):
        extra['extra_body'] = json.loads(a.extra_body)
    return extra


def start_answers(a, bench, prompt):
    """the run identity of an answer file (written to <out>.run.json, its hash on every row). A non-resume run never appends
    to an existing file; a resume whose identity differs from the file's is refused."""
    config = {'vnbench': __version__, 'step': 'answer', 'benchmark': bench, 'items_sha': sha(open(a.items, 'rb').read()),
              'model': a.model, 'endpoint': urlparse(a.base_url).netloc if a.base_url else 'OpenAI default',
              'track': 'tool_use' if a.tools else 'closed_book', 'search_backend': a.tools, 'prompt_sha': sha(prompt),
              'input': 'question_with_date', 'max_tokens': a.max_tokens, 'generation': generation(a)}
    fp = sha(config)[:16]
    rows = read_jsonl(a.out)
    if rows and not a.resume:
        raise SystemExit(f'{a.out} exists: add --resume to continue the same run, or write to a new file')
    other = sorted({str(r.get('run_fp')) for r in rows} - {fp})
    if other:
        raise SystemExit(f'{a.out} was written by another configuration (run_fp {other[:3]}, this run {fp}): write to a new '
                         f'file, or resume with exactly the settings in {a.out}.run.json')
    with open(a.out + '.run.json', 'w', encoding='utf-8') as f:
        json.dump(dict(config, run_fp=fp), f, ensure_ascii=False, indent=1)
    return fp, {r['id'] for r in rows}


def judge_identity(a, prompt):
    return sha({'vnbench': __version__, 'judge_model': a.judge_model, 'prompt_sha': sha(prompt),
                'endpoint': urlparse(a.judge_base_url).netloc if a.judge_base_url else 'OpenAI default',
                'effort': getattr(a, 'judge_effort', None)})[:16]


def still_valid(a, jfp, answers, items):
    """ids whose last grade in --out was made with this judge on this exact answer and key; everything else is graded again
    (a non-resume run never appends to an existing file)"""
    old = read_jsonl(a.out)
    if old and not a.resume:
        raise SystemExit(f'{a.out} exists: add --resume to continue, or write to a new file')
    last = {r['id']: r for r in old}
    return {i for i, r in last.items() if r.get('judge_fp') == jfp and i in answers and i in items
            and r.get('answer_sha') == sha(answers[i]) and r.get('key_sha') == key_sha(items[i])}


def key_sha(it):
    return sha({k: it.get(k) for k in ('question', 'question_with_date', 'answer', 'legal_basis')})


def bind(row, jfp, answer, it):
    return dict(row, judge_fp=jfp, answer_sha=sha(answer), key_sha=key_sha(it))


def cmd_answer(a):
    import threading
    items = load_items(a.items)
    prompt = [P.SYSTEM, P.TOOL_NOTE, P.TOOLS, P.LIMIT_NOTE, P.MAX_TOOL_CALLS] if a.tools else [P.SYSTEM]
    fp, done = start_answers(a, 'law-vn', prompt)
    chat = Chat(a.model, a.base_url, a.api_key_env, a.max_tokens, extra=generation(a))
    backend = S.BACKENDS[a.tools] if a.tools else None
    lock = threading.Lock()

    def one(it):
        t0 = time.time()
        if backend:
            tools = Tools(backend, [it['source'].get('block') or it['source'].get('url')])
            ans, fin, steps = agent.run(chat, question_of(it), tools)
            extra = {'track': 'tool_use', 'tool_calls': tools.n, 'blocked_hits': tools.blocked_hits, 'trace': tools.log, 'steps': steps}
        else:
            ans, fin = chat(P.SYSTEM, question_of(it))
            if not ans.strip() or fin in ('length', 'content_filter'):                 # one retry with a new sample (official no-answer rule)
                ans2, fin2 = chat(P.SYSTEM, question_of(it), seed=1)
                if ans2.strip():
                    ans, fin = ans2, fin2
            extra = {'track': 'closed_book'}
        append(a.out, {'id': it['id'], 'answer': ans, 'finish_reason': fin, 'latency_s': round(time.time() - t0, 1), 'run_fp': fp, **extra}, lock)

    todo = [it for it in items if it['id'] not in done]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, todo))
    print(f'answered {len(todo)} -> {a.out}')


def cmd_judge(a):
    """law-vn: question sheets first (one per question, kept in --sheets and reused), then every answer against its sheet, blind by a second maker, and by a third where the two disagree;
    a right answer with a noted false statement is opened once more by the third"""
    import threading
    items = {it['id']: it for it in load_items(a.items)}
    js = {'response_format': {'type': 'json_object'}}

    def chat_of(model, effort):
        c = Chat(model, a.judge_base_url, a.judge_api_key_env, extra=dict(js, reasoning_effort=effort) if effort else js)
        return lambda system, user, seed=None: c(system, user, seed)[0]
    sheet_chat, vote_chat = chat_of(a.sheet_model, a.sheet_effort), chat_of(a.judge_model, None)

    def other(native, model, base_url, key_env, effort):
        c = Chat(model, base_url, key_env, extra=dict(js, reasoning_effort=effort) if effort else js) if base_url else native(model, key_env, effort=effort)
        return lambda system, user, seed=None: c(system, user, seed)[0]
    second_chat = other(ClaudeChat, a.second_model, a.second_base_url, a.second_api_key_env, a.second_effort)
    third_chat = other(GeminiChat, a.third_model, a.third_base_url, a.third_api_key_env, a.third_effort)
    last_chat = other(GeminiChat, a.third_model, a.third_base_url, a.third_api_key_env, P.LAST_EFFORT)
    lock = threading.Lock()
    answers = {r['id']: r['answer'] for r in read_jsonl(a.answers)}
    jfp = judge_identity(a, [P.SHEET_SYSTEM, P.PARTS_SYSTEM, P.SECOND_SYSTEM, P.LAST_SYSTEM, P.LAST_EFFORT, P.JUDGE_VOTES, P.SECOND_VOTES, a.sheet_model, a.sheet_effort, a.second_model, a.second_effort, a.third_model, a.third_effort])
    done = still_valid(a, jfp, answers, items)
    rows = [(i, x) for i, x in answers.items() if i not in done]
    sheets_path = a.sheets or a.out + '.sheets.jsonl'
    key = lambda i: sha([question_of(items[i]), items[i]['answer']['text'], [f['text'] for f in items[i]['answer']['decisive_facts']]])        # noqa: E731
    sheets = {r['id']: r['sheet'] for r in read_jsonl(sheets_path) if r['id'] in items and r.get('sheet_version') == P.SHEET_VERSION and r.get('key') == key(r['id'])}
    need = sorted({i for i, x in rows if (x or '').strip()} - set(sheets))
    if need:
        print(f'{len(need)} question sheet(s) made now with your judge call -> {sheets_path} (reused on the next run)', file=sys.stderr)

    def sheet(i):
        sheets[i] = judge.make_sheet(sheet_chat, items[i])
        append(sheets_path, {'id': i, 'sheet_version': P.SHEET_VERSION, 'key': key(i), 'sheet': sheets[i]}, lock)
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(sheet, need))
        list(ex.map(lambda r: append(a.out, bind(judge.grade(vote_chat, second_chat, third_chat, last_chat, items[r[0]], sheets.get(r[0]), r[1]), jfp, r[1], items[r[0]]), lock), rows))
    print(f'sheets made {len(need)} -> {sheets_path}; graded {len(rows)} -> {a.out}')


def cmd_hcc_answer(a):
    """hcc-vn: as cmd_answer, with the hcc-vn answer prompt (closed book) or tool loop"""
    import threading
    items = load_items(a.items)
    prompt = [HP.SYSTEM_TOOLS, HP.TOOL_NOTE, HP.TOOLS, HP.LIMIT_NOTE, HP.MAX_TOOL_CALLS] if a.tools else [HP.SYSTEM]
    fp, done = start_answers(a, 'hcc-vn', prompt)
    chat = Chat(a.model, a.base_url, a.api_key_env, a.max_tokens, extra=generation(a))
    backend = S.BACKENDS[a.tools] if a.tools else None
    lock = threading.Lock()

    def one(it):
        t0 = time.time()
        if backend:
            tools = Tools(backend, [it['source'].get('block') or it['source'].get('url')])
            ans, fin, steps = hcc_agent.run(chat, question_of(it), tools)
            extra = {'track': 'tool_use', 'tool_calls': tools.n, 'blocked_hits': tools.blocked_hits, 'trace': tools.log, 'steps': steps}
        else:
            ans, fin = chat(HP.SYSTEM, question_of(it))
            if not ans.strip() or fin in ('length', 'content_filter'):                 # one retry with a new sample (official no-answer rule)
                ans2, fin2 = chat(HP.SYSTEM, question_of(it), seed=1)
                if ans2.strip():
                    ans, fin = ans2, fin2
            extra = {'track': 'closed_book'}
        append(a.out, {'id': it['id'], 'answer': ans, 'finish_reason': fin, 'latency_s': round(time.time() - t0, 1), 'run_fp': fp, **extra}, lock)

    todo = [it for it in items if it['id'] not in done]
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(one, todo))
    print(f'answered {len(todo)} -> {a.out}')


def cmd_hcc_judge(a):
    """hcc-vn: grading tables first (one per question, kept in --tables and reused), then every answer against its table"""
    import threading
    items = {it['id']: it for it in load_items(a.items)}
    extra = {'response_format': {'type': 'json_object'}}
    if a.judge_effort:
        extra['reasoning_effort'] = a.judge_effort
    jchat = Chat(a.judge_model, a.judge_base_url, a.judge_api_key_env, extra=extra)
    chat = lambda system, user, seed=None: jchat(system, user, seed)[0]            # noqa: E731
    lock = threading.Lock()
    answers = {r['id']: r['answer'] for r in read_jsonl(a.answers)}
    jfp = judge_identity(a, [HP.POINTS_PROMPT, HP.ACTION_PROMPT, HP.JUDGE_PROMPT, HP.REREAD_PROMPT, HP.REREADS])
    done = still_valid(a, jfp, answers, items)
    rows = [{'id': i, 'answer': x} for i, x in answers.items() if i not in done]
    tables_path = a.tables or a.out + '.tables.jsonl'
    key_md5 = lambda i: hashlib.md5(items[i]['answer']['text'].encode('utf-8')).hexdigest()             # noqa: E731
    tables = {t['id']: t['table'] for t in read_jsonl(tables_path)          # a table is reused only for the same key and
              if t['id'] in items and t.get('table_version') == HP.TABLE_VERSION and t.get('key_md5') == key_md5(t['id'])}  # version
    need = sorted({r['id'] for r in rows if (r.get('answer') or '').strip()} - set(tables))
    if need:
        print(f'{len(need)} grading table(s) made now with your judge call -> {tables_path} (reused on the next run)',
              file=sys.stderr)
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, t in zip(need, ex.map(lambda i: hcc_judge.make_table(chat, items[i]), need)):
            tables[i] = t
            append(tables_path, {'id': i, 'table_version': HP.TABLE_VERSION, 'key_md5': key_md5(i), 'table': t}, lock)
    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(lambda r: append(a.out, bind(hcc_judge.grade(chat, items[r['id']], tables.get(r['id']), r['answer']), jfp,
                                                  r['answer'], items[r['id']]), lock), rows))
    print(f'tables made {len(need)} -> {tables_path}; graded {len(rows)} -> {a.out}')


def cmd_score(a):
    """a leaderboard row needs a grade for every question of --items (the whole public set): with any question missing it
    stops; --partial prints the row anyway, marked official: false (not a leaderboard score)"""
    items = {it['id']: it for it in load_items(a.items)}
    graded = {}
    for r in read_jsonl(a.graded):
        graded[r['id']] = r                                        # the last grade of an id wins
    judges = {r.get('judge_fp') for r in graded.values()}
    if len(judges) > 1:
        raise SystemExit(f'{a.graded}: the last grades come from {len(judges)} judge configurations; grade again with one judge')
    unknown = sorted(set(graded) - set(items))
    if unknown:
        raise SystemExit(f'{a.graded}: {len(unknown)} graded id(s) are not in {a.items} (e.g. {unknown[:3]}): '
                         f'score with the items file the answers were made from')
    missing = len(set(items) - set(graded))
    if missing and not a.partial:
        raise SystemExit(f'{a.graded}: {len(graded)} of {len(items)} questions graded, {missing} missing. A leaderboard score '
                         f'covers every question of the set: answer and grade the rest (--resume), or add --partial to print '
                         f'a row marked "official": false')
    row = dict(board_row(a.system_id, a.track, list(graded.values()), items), official=not missing)
    print(json.dumps(row, ensure_ascii=False, indent=1))


def cmd_check(a):
    items = {it['id'] for it in load_items(a.items)}
    rows, errs, seen = read_jsonl(a.answers), [], set()
    for k, r in enumerate(rows, 1):
        if r.get('id') not in items:
            errs.append(f'line {k}: unknown id {r.get("id")!r}')
        if not isinstance(r.get('answer'), str):
            errs.append(f'line {k}: answer is not a string')
        if r.get('id') in seen:
            errs.append(f'line {k}: duplicate id {r["id"]}')
        seen.add(r.get('id'))
    missing = items - seen
    print(f'{len(rows)} answers, {len(missing)} ids missing, {len(errs)} problems')
    print('\n'.join(errs[:50]))
    return 1 if errs or missing else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog='vnbench')
    sub = ap.add_subparsers(dest='bench', required=True)
    law = sub.add_parser('law').add_subparsers(dest='cmd', required=True)
    p = law.add_parser('answer'); p.set_defaults(fn=cmd_answer)
    p.add_argument('--items', required=True); p.add_argument('--model', required=True); p.add_argument('--out', required=True)
    p.add_argument('--base-url'); p.add_argument('--api-key-env', default='OPENAI_API_KEY'); p.add_argument('--max-tokens', type=int)
    p.add_argument('--tools', choices=sorted(S.BACKENDS)); p.add_argument('--workers', type=int, default=8)
    p.add_argument('--resume', action='store_true')
    p.add_argument('--reasoning-effort', help='sent as reasoning_effort (official direct runs: high); recorded in the run identity')
    p.add_argument('--extra-body', help='JSON object sent as extra request fields (provider-specific); recorded in the run identity')
    p = law.add_parser('judge'); p.set_defaults(fn=cmd_judge)
    p.add_argument('--items', required=True); p.add_argument('--answers', required=True); p.add_argument('--out', required=True)
    p.add_argument('--sheets', help='question sheets file (default: <out>.sheets.jsonl); a missing sheet is made once and appended; share it between the systems you grade')
    p.add_argument('--judge-model', default=P.JUDGE_MODEL); p.add_argument('--judge-base-url')
    p.add_argument('--sheet-model', default=P.SHEET_MODEL); p.add_argument('--sheet-effort', default=P.SHEET_EFFORT, help="reasoning_effort for the sheets ('' to send none)")
    p.add_argument('--second-model', default=P.SECOND_MODEL, help='the blind judge of another maker'); p.add_argument('--second-effort', default=P.SECOND_EFFORT)
    p.add_argument('--second-base-url', help='an OpenAI-compatible endpoint for it (default: the Anthropic API)'); p.add_argument('--second-api-key-env', default='ANTHROPIC_API_KEY')
    p.add_argument('--third-model', default=P.THIRD_MODEL, help='the judge of a third maker; decides where the first two disagree'); p.add_argument('--third-effort', default=P.THIRD_EFFORT)
    p.add_argument('--third-base-url', help='an OpenAI-compatible endpoint for it (default: the Gemini API)'); p.add_argument('--third-api-key-env', default='GEMINI_API_KEY')
    p.add_argument('--judge-api-key-env', default='OPENAI_API_KEY'); p.add_argument('--workers', type=int, default=8)
    p.add_argument('--resume', action='store_true')
    p = law.add_parser('score'); p.set_defaults(fn=cmd_score)
    p.add_argument('--items', required=True); p.add_argument('--graded', required=True); p.add_argument('--system-id', required=True)
    p.add_argument('--track', default='closed_book', choices=['closed_book', 'tool_use'])
    p.add_argument('--partial', action='store_true', help='print the row even if questions are missing (marked official: false)')
    p = law.add_parser('check'); p.set_defaults(fn=cmd_check)
    p.add_argument('--items', required=True); p.add_argument('--answers', required=True)
    hcc = sub.add_parser('hcc').add_subparsers(dest='cmd', required=True)
    p = hcc.add_parser('answer'); p.set_defaults(fn=cmd_hcc_answer)
    p.add_argument('--items', required=True); p.add_argument('--model', required=True); p.add_argument('--out', required=True)
    p.add_argument('--base-url'); p.add_argument('--api-key-env', default='OPENAI_API_KEY'); p.add_argument('--max-tokens', type=int)
    p.add_argument('--tools', choices=sorted(S.BACKENDS)); p.add_argument('--workers', type=int, default=8)
    p.add_argument('--resume', action='store_true')
    p.add_argument('--reasoning-effort', help='sent as reasoning_effort (official direct runs: high); recorded in the run identity')
    p.add_argument('--extra-body', help='JSON object sent as extra request fields (provider-specific); recorded in the run identity')
    p = hcc.add_parser('judge'); p.set_defaults(fn=cmd_hcc_judge)
    p.add_argument('--items', required=True); p.add_argument('--answers', required=True); p.add_argument('--out', required=True)
    p.add_argument('--tables', help='grading tables file (default: <out>.tables.jsonl); a missing table is made once '
                   'with your judge and appended')
    p.add_argument('--judge-model', default='gpt-6-luna'); p.add_argument('--judge-base-url')
    p.add_argument('--judge-api-key-env', default='OPENAI_API_KEY')
    p.add_argument('--judge-effort', default='high', help="reasoning_effort sent to the judge ('' to send none)")
    p.add_argument('--workers', type=int, default=8); p.add_argument('--resume', action='store_true')
    p = hcc.add_parser('score'); p.set_defaults(fn=cmd_score)
    p.add_argument('--items', required=True); p.add_argument('--graded', required=True); p.add_argument('--system-id', required=True)
    p.add_argument('--track', default='closed_book', choices=['closed_book', 'tool_use'])
    p.add_argument('--partial', action='store_true', help='print the row even if questions are missing (marked official: false)')
    p = hcc.add_parser('check'); p.set_defaults(fn=cmd_check)
    p.add_argument('--items', required=True); p.add_argument('--answers', required=True)
    a = ap.parse_args(argv)
    return a.fn(a) or 0


if __name__ == '__main__':
    sys.exit(main())
