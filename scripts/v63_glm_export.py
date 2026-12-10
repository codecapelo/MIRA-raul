#!/usr/bin/env python3
"""Builds the `glm` block of the artifact analysis JSON: GLM 5.3 Flash (doctor + both reviewers) against Qwen4-35B-A3B (doctor + both reviewers) on the 10 hard cases of v6.3. Read-only; nothing is sent to any model.

  python3 scripts/v63_glm_export.py --base <data worktree> --analysis <dir>/v63q35_analysis.json

Merges the key `glm` into the analysis JSON (costs, reasoning metrics and Opus analyses stay untouched). The output holds diagnosis text of closed (NEJM) cases: write it only to a private place, never into the repository.
Numbers: binary judge and proposal verdict from `case_complete`, 1-5 notes (two judges) from likert_q35.json / likert_glm.json / likert_doctor.json in the arm ledger folder. A failed 35B encounter (reviewer output that did not validate) has no final text and no binary verdict.
"""
import argparse, json
from pathlib import Path

CASES = ['case_001', 'case_002', 'case_003', 'case_004', 'case_005', 'case_009', 'case_010', 'case_011', 'case_017', 'case_018']
CLOSED = {'case_011', 'case_017', 'case_018'}
ARMS = {'q35': ('qwen35_q35both_v62fix3q35', 'qwen__qwen4-35b-a3b', 'q35both', 'qwen35_doctor'),
        'glm': ('glm_glmboth_v62fix3glm', 'z-ai__glm-5.3-flash', 'glmboth', 'glm_doctor_arm')}


def note(r, k):
    return r[k]['score'] if r and r.get(k) else None


def terminal(base, variant, mdir, case):
    p = base / 'runs/v5/v6_qwen35' / variant / 'run1/logs/raw' / mdir / f'{case}.jsonl'
    if not p.exists():
        return None
    for l in p.read_text().splitlines():
        if l.strip() and '"case_complete"' in l:
            return json.loads(l)['result']
    return None


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', type=Path, required=True)
    ap.add_argument('--analysis', type=Path, required=True)
    a = ap.parse_args()
    R = a.base / 'runs/v5/v6_qwen35'
    likert = {'q35': json.loads((R / 'likert_q35.json').read_text()), 'glm': json.loads((R / 'likert_glm.json').read_text())}
    doctor = json.loads((R / 'likert_doctor.json').read_text())
    rows = []
    for c in CASES:
        row = {'case': c, 'fechado': c in CLOSED}
        for arm, (variant, mdir, lk, dk) in ARMS.items():
            res = terminal(a.base, variant, mdir, c)
            f = likert[arm].get(f'{lk}|{c}')
            d = doctor.get(f'{dk}|{c}')
            row[arm] = {'terminou': res is not None,
                        'juiz_binario': (str(res.get('judge_correct')) == 'True') if res else None,
                        'proposta_correta': (str(res.get('proposal_correct')) == 'True') if res else None,
                        'nota_final': [note(f, 'primary'), note(f, 'second')],
                        'nota_medico': [note(d, 'primary'), note(d, 'second')],
                        'sem_proposta': bool(d and d.get('sem_proposta')),
                        'dx_final': (res.get('dx_agent') or '')[:260] if res else None,
                        'dx_proposta': (res.get('proposal_dx') or '')[:260] if res else None,
                        'dx_referencia': (res.get('dx_reference') or '')[:260] if res else None,
                        'turnos': int(res['n_turns']) if res else None, 'trocas': int(res['patient_exchanges']) if res else None,
                        'custo_openrouter': float(res['cost_usd']) if res else None}
        rows.append(row)
    com = [r for r in rows if r['q35']['terminou']]
    def agg(arm, rs):
        return {'n': len(rs), 'aceitos_juiz': sum(1 for r in rs if r[arm]['juiz_binario']),
                'propostas_corretas': sum(1 for r in rs if r[arm]['proposta_correta']),
                'nota_final_media': [mean([r[arm]['nota_final'][0] for r in rs]), mean([r[arm]['nota_final'][1] for r in rs])],
                'nota_final_ge4': [sum(1 for r in rs if (r[arm]['nota_final'][0] or 0) >= 4), sum(1 for r in rs if (r[arm]['nota_final'][1] or 0) >= 4)],
                'nota_medico_media': [mean([r[arm]['nota_medico'][0] for r in rs]), mean([r[arm]['nota_medico'][1] for r in rs])]}
    out = {'casos': rows, 'resumo': {'glm_10': agg('glm', rows), 'q35_terminais': agg('q35', com), 'glm_mesmos_casos_do_q35': agg('glm', com),
                                       'q35_10_falha_como_1': {'nota_final_media': [mean([(r['q35']['nota_final'][0] or 1) for r in rows]), mean([(r['q35']['nota_final'][1] or 1) for r in rows])]}}}
    d = json.loads(a.analysis.read_text())
    d['glm'] = out
    a.analysis.write_text(json.dumps(d, ensure_ascii=False))
    print(json.dumps(out['resumo'], ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
