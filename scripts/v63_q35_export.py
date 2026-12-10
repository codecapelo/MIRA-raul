#!/usr/bin/env python3
"""Exports the full encounters of the Qwen4-35B-A3B doctor+reviewer arm (v6.3 condition) for the artifact page, read-only on the traces (nothing is sent to any model).

  python3 scripts/v63_q35_export.py --base <data worktree> --out <dir>/v63q35.json

Per case: opening, every doctor message (speech, reasoning, orders with their justification, admission), every patient answer and desk reply (rebuilt from the doctor's own message history in the last doctor request),
then the post-admission review pipeline (proposal, each reviewer stage with its JSON, the follow-up questions and the patient/desk answer, the final working review), the judges and the cost.
Failed encounters (no case_complete) are exported up to the failure, with the raw output of the reviewer call that did not validate.
The output holds content of closed (NEJM) cases: write it only to a private place (the artifact of the owner), never into the repository.
"""
import argparse, json
from pathlib import Path

VARIANT = 'qwen35_q35both_v62fix3q35'
MODEL_DIR = 'qwen__qwen4-35b-a3b'
CASES = ['case_001', 'case_002', 'case_003', 'case_004', 'case_005', 'case_009', 'case_010', 'case_011', 'case_017', 'case_018']
REPS = [('case_001', 'qwen35_q35both_v62fix3q35r2', 2), ('case_009', 'qwen35_q35both_v62fix3q35r2', 2)]  # repetitions of the encounters that ended in a reviewer validation failure (doctor phase frozen from the first execution)
CLOSED = {'case_011', 'case_017', 'case_018'}


def args_of(tc):
    raw = tc['function']['arguments']
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return None


def order_of(tc, plan=None):
    name = tc['function']['name']
    a = args_of(tc)
    if a is None:
        return {'tool': name, 'tests': [], 'malformed': True}
    if name == 'admission':
        return {'tool': 'admission', 'tests': [], 'diagnosis': a.get('diagnosis'), 'reasoning': a.get('reasoning'), 'plan': a.get('plan'), 'malformed': False}
    j = a.get('justification') or {}
    return {'tool': name, 'tests': a.get('test_names') or [a.get('study_name')], 'hypothesis': j.get('hypothesis'), 'decision': j.get('decision'), 'malformed': False}


def doctor_step(i, m):
    return {'i': i, 'kind': 'doctor', 'speech': m.get('content') or '', 'reasoning': m.get('reasoning') or '', 'orders': [order_of(t) for t in (m.get('tool_calls') or [])]}


def steps_of(ev):
    reqs = [e for e in ev if e['event'] == 'request' and e.get('role') == 'doctor']
    resp = {e['request_id']: e for e in ev if e['event'] == 'response' and e.get('role') == 'doctor'}
    last = reqs[-1]['payload']['messages']
    steps = []
    for m in last:
        if m['role'] == 'system':
            continue
        i = len(steps)
        if m['role'] == 'user':
            t = str(m['content'])
            if i == 0:
                steps.append({'i': i, 'kind': 'opening', 'text': t})
            elif t.startswith(('[Desk', 'Aviso do desk', 'Desk note')):
                steps.append({'i': i, 'kind': 'desk_note', 'text': t})
            else:
                steps.append({'i': i, 'kind': 'patient', 'text': t})
        elif m['role'] == 'tool':
            steps.append({'i': i, 'kind': 'desk_result', 'text': str(m['content'])})
        elif m['role'] == 'assistant':
            steps.append(doctor_step(i, m))
    r = resp.get(reqs[-1]['request_id'])
    if r:
        msg = r['response']['choices'][0]['message']
        steps.append(doctor_step(len(steps), msg))
    return steps


def review_pipeline(ev):
    out = []
    for k, e in enumerate(ev):
        t = e['event']
        if t == 'proposal_snapshot':
            out.append({'tipo': 'proposta', 'diagnosis': e.get('diagnosis')})
        elif t == 'fast_review':
            out.append({'tipo': 'revisao', 'stage': e.get('stage'), 'review': e.get('review')})
        elif t == 'fast_followup_input':
            out.append({'tipo': 'pergunta', 'phase': e.get('phase'), 'questions': e.get('questions') or [], 'tests': e.get('tests') or []})
        elif t == 'fast_followup_result':
            out.append({'tipo': 'resposta', 'phase': e.get('phase'), 'text': e.get('text') or ''})
        elif t == 'fast_queue_release' and (e.get('text') or '').strip():
            out.append({'tipo': 'liberacao', 'phase': e.get('phase'), 'text': e.get('text')})
        elif t == 'working_final_review':
            out.append({'tipo': 'final', **{x: e.get(x) for x in ('diagnosis', 'reasoning', 'confidence', 'unconfirmed', 'next_steps')}})
        elif t == 'fast_review_failed':
            raw = ''
            for p in reversed(ev[:k]):
                if p['event'] == 'response' and str(p.get('role', '')).startswith('fast_review'):
                    c = p['response']['choices'][0]
                    raw = c['message'].get('content') or ''
                    out.append({'tipo': 'falha', 'stage': e.get('stage'), 'error': e.get('error_type'), 'finish': c.get('finish_reason'), 'raw_chars': len(raw), 'raw': raw})
                    break
            else:
                out.append({'tipo': 'falha', 'stage': e.get('stage'), 'error': e.get('error_type')})
    return out


def judge_texts(ev):
    res = {}
    for role in ('judge', 'judge_proposal'):
        r = [e for e in ev if e['event'] == 'response' and e.get('role') == role]
        if r:
            try:
                res[role] = json.loads(r[-1]['response']['choices'][0]['message']['content']).get('reasoning')
            except Exception:
                res[role] = None
    return res


def export(base, case, variant=VARIANT, rep=None):
    root = base / 'runs/v5/v6_qwen35' / variant / 'run1/logs/raw' / MODEL_DIR
    ev = [json.loads(l) for l in (root / f'{case}.jsonl').read_text().splitlines() if l.strip()]
    cdir = base / 'runs/v5/v6/cases_v6' / case
    pat = json.loads((cdir / 'patient.json').read_text())
    ref = json.loads((cdir / 'reference.json').read_text())
    done = next((e['result'] for e in ev if e['event'] == 'case_complete'), None)
    jt = judge_texts(ev)
    out = {'case_id': case if rep is None else f'{case}_r{rep}', 'rep': rep, 'closed': case in CLOSED, 'age': pat['initial'].get('age_years'), 'sex': pat['initial'].get('sex_recorded'), 'complaint': pat['initial'].get('chief_complaint'),
           'reference_dx': ref.get('correct_diagnosis'), 'terminal': bool(done),
           'steps': steps_of(ev), 'pipeline': review_pipeline(ev),
           'doctor_calls': sum(1 for e in ev if e['event'] == 'request' and e.get('role') == 'doctor'), 'duration_s': round(ev[-1]['time'] - (next((e['time'] for e in ev if e['event'] == 'fast_review_input'), ev[0]['time']) if rep else ev[0]['time']), 1), 'duration_scope': 'fase do revisor' if rep else 'encontro'}
    if done:
        out.update({'agent_dx': done.get('dx_agent'), 'judge_correct': done.get('judge_correct'), 'judge_rationale': jt.get('judge') or done.get('judge_rationale'), 'proposal_dx': done.get('proposal_dx'), 'proposal_correct': done.get('proposal_correct'),
                    'proposal_rationale': jt.get('judge_proposal'), 'cost_usd': done.get('cost_usd'), 'patient_exchanges': done.get('patient_exchanges'), 'turns': done.get('n_turns'), 'patient_api_equiv_usd': (done.get('v5') or {}).get('patient_api_equiv_usd')})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    data = {'variant': VARIANT, 'cases': [export(a.base, c) for c in CASES] + [export(a.base, c, v, r) for c, v, r in REPS]}
    a.out.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    for c in data['cases']:
        print(c['case_id'], 'terminal' if c['terminal'] else 'falha', len(c['steps']), 'passos', len(c['pipeline']), 'etapas de revisao')


if __name__ == '__main__':
    main()
