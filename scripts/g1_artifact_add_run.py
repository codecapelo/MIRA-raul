#!/usr/bin/env python3
"""Adds one extra execution of a G1 case (for example the simple-mode run) to the artifact data g1.json, as a third tab of that case.

  python3 scripts/g1_artifact_add_run.py --data <dir>/g1.json --case g1_012 --trace <base>/runs/v5/g1/glm_g1_simple/run1/logs/raw/z-ai__glm-5.3-flash/g1_012.jsonl \
      --label "Modo simples (regras novas)" --notes <notes.json>

`--notes` is a JSON written by hand (automatic analysis by Claude, labelled as such on the page): {"resumo": "...", "doctor": [{"tag": "bom|neutro|atencao|falha", "acao": "...", "analise": "..."}, ...]}
with one entry per doctor message, in order. Read-only on the trace: nothing is sent to any model. Run scripts/g1_exam_export.py afterwards to fill the exam block of the new tab.
"""
import argparse, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import g1_report, g1_timeline  # noqa: E402


def build(trace, cases_dir, notes):
    tl = g1_timeline.timeline(trace, cases_dir)
    enc = g1_report.encounter(trace, cases_dir)
    ev = [json.loads(line) for line in Path(trace).read_text().splitlines() if line.strip()]
    plan = next((e['plan'] for e in reversed(ev) if e['event'] == 'g1_plan'), '')
    steps, di = [], 0
    for s in tl['steps']:
        i = len(steps)
        if s['kind'] == 'patient_or_desk':
            if i == 0:
                steps.append({'i': i, 'kind': 'opening', 'text': s['text']})
            elif s['text'].startswith(('[Desk', 'Aviso do desk')):
                steps.append({'i': i, 'kind': 'desk_note', 'text': s['text']})
            else:
                steps.append({'i': i, 'kind': 'patient', 'text': s['text']})
        elif s['kind'] == 'desk_result':
            steps.append({'i': i, 'kind': 'desk_result', 'text': s['text']})
        elif s['kind'] == 'doctor':
            orders = []
            for tc in s.get('tool_calls', []):
                a = json.loads(tc['arguments']) if isinstance(tc['arguments'], str) else tc['arguments']
                if tc['name'] == 'admission':
                    orders.append({'tool': 'admission', 'tests': [], 'diagnosis': a.get('diagnosis'), 'reasoning': a.get('reasoning'), 'plan': plan, 'malformed': False})
                else:
                    j = a.get('justification') or {}
                    orders.append({'tool': tc['name'], 'tests': a.get('test_names') or [a.get('study_name')], 'hypothesis': j.get('hypothesis'), 'decision': j.get('decision'), 'malformed': False})
            n = notes['doctor'][di] if di < len(notes['doctor']) else {}
            di += 1
            steps.append({'i': i, 'kind': 'doctor', 'speech': s['speech'], 'reasoning': s['reasoning'], 'orders': orders, 'tag': n.get('tag'), 'acao': n.get('acao'), 'analise': n.get('analise')})
    duration = round(ev[-1]['time'] - ev[0]['time'], 1)
    stats = {'doctor_calls': enc['doctor_calls'], 'exam_requests': enc['exam_requests'], 'requests_not_on_record': enc['requests_not_on_record'], 'patient_exchanges': enc['patient_exchanges'],
             'cost_total_openrouter_usd': enc['cost_total_openrouter_usd'], 'cost_doctor_usd': enc['cost_doctor_usd'], 'cost_judge_usd': enc['cost_judge_usd'],
             'cost_conduct_judge_usd': enc['cost_conduct_judge_usd'], 'cost_matcher_usd': enc['cost_matcher_usd'], 'patient_api_equivalent_usd': enc['patient_api_equivalent_usd'],
             'turns': enc['turns'], 'items_addressed': enc['items_addressed'], 'items_partial': enc['items_partial'], 'items_contradicted': enc['items_contradicted'],
             'n_reference_items': enc['n_reference_items'], 'duration_s': duration}
    return {'agent_dx': tl['agent_dx'], 'diagnosis_correct': tl['diagnosis_correct'], 'diagnosis_rationale': tl['diagnosis_rationale'], 'model_failure': tl['model_failure'],
            'failure_reason': tl['failure_reason'], 'plan': plan, 'conduct': tl['conduct'], 'steps': steps, 'stats': stats, 'resumo': notes['resumo']}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', type=Path, required=True)
    ap.add_argument('--case', required=True)
    ap.add_argument('--trace', type=Path, required=True)
    ap.add_argument('--label', required=True)
    ap.add_argument('--notes', type=Path, required=True)
    ap.add_argument('--key', default='rep3')
    ap.add_argument('--cases-dir', type=Path, default=HERE.parent / 'cases_g1')
    a = ap.parse_args()
    d = json.loads(a.data.read_text(encoding='utf-8'))
    c = next(x for x in d['cases'] if x['case_id'] == a.case)
    c[a.key] = build(a.trace, a.cases_dir, json.loads(a.notes.read_text(encoding='utf-8')))
    c[a.key + '_label'] = a.label
    a.data.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
    print(a.case, a.key, 'added;', len(c[a.key]['steps']), 'steps; dx_correct', c[a.key]['diagnosis_correct'], '; conduct', (c[a.key]['conduct'] or {}).get('overall'))


if __name__ == '__main__':
    main()
