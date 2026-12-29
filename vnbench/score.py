"""Leaderboard numbers from graded rows, in the row format of the benchmark.asia results files: strict accuracy (% correct,
THE ranking metric) with a Wilson 95% interval, half credit (correct + 0.5 x partial), per topic."""
import collections
import math


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    w = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - w), 1), round(100 * (c + w), 1)]


def tally(verdicts):
    v = collections.Counter(verdicts)
    n = sum(v.values())
    return {'n': n, 'correct': v['correct'], 'partial': v['partial'], 'wrong': v['wrong'],
            'strict_pct': round(100 * v['correct'] / n, 1) if n else None, 'strict_ci95': wilson(v['correct'], n),
            'half_credit_pct': round(100 * (v['correct'] + 0.5 * v['partial']) / n, 1) if n else None}


def board_row(system_id, track, graded, items):
    """graded: [{'id', 'verdict'}]; items: {id: item} (for the topic)"""
    per = collections.defaultdict(list)
    for g in graded:
        per[items[g['id']]['topic']].append(g['verdict'])
    return {'system_id': system_id, 'track': track, 'evaluation_set': 'public', 'set_size': len(items),
            **tally(g['verdict'] for g in graded), 'complete': len(graded) == len(items),
            'per_topic': {k: tally(v) for k, v in sorted(per.items())}}
