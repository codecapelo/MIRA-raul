#!/usr/bin/env python3
"""Cost, tokens and latency of the Qwen4-35B-A3B arm (v6.3 condition) next to the other v6.3 arms, per encounter (read-only, no request is sent).

  python3 scripts/v63_q35_cost.py --base <data worktree> --out <dir>/v63q35_costs.json

Uses the same per-call rows and conventions as scripts/v63_commercial_cost.py (OpenRouter usage.cost = billed; Claude/Codex by subscription = API-equivalent, Codex an estimate at OpenRouter list prices).
The other arms had the frozen GLM 5.3 Flash doctor phase, paid once (Opus source encounters); here the doctor is the live Qwen4-35B-A3B, so its doctor phase is counted in the encounter.
Repetitions (r2) replay the doctor phase of the first execution without spend: only their reviewer-phase calls are counted.
Per encounter, "deploy" = doctor + associator/patient of the doctor phase + reviewer + associator/patient of the review phase; the two judges are evaluation, kept apart.
Closed cases (011, 017, 018) appear as ids and numbers only.
"""
import argparse, json, statistics as st, sys
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'src')]
import v63_commercial_cost as cc

Q35 = 'qwen35_q35both_v62fix3q35'
Q35R2 = 'qwen35_q35both_v62fix3q35r2'
GLMB = 'glm_glmboth_v62fix3glm'  # GLM 5.3 Flash doctor and both reviewers (scripts/run_v63_glm.py)
GLM_DIR = 'z-ai__glm-5.3-flash'
MODEL_DIR = 'qwen__qwen4-35b-a3b'
CASES10 = ['case_001', 'case_002', 'case_003', 'case_004', 'case_005', 'case_009', 'case_010', 'case_011', 'case_017', 'case_018']
COMMON8 = cc.CASES  # 001-005, 011, 017, 018
JUDGES = ('judge', 'judge_proposal')


def q35_rows(base, variant, case, keep_doctor, model_dir=MODEL_DIR):
    p = Path(base) / 'runs/v5/v6_qwen35' / variant / 'run1/logs/raw' / model_dir / f'{case}.jsonl'
    if not p.exists():
        return None
    rows, res = cc.rows_of('opus' if keep_doctor else 'q35', 1, case, p)  # arm 'opus' keeps the events before the first reviewer input
    return rows, res, p


def split(rows):
    """Cost by actor and phase for one encounter."""
    out = defaultdict(float)
    toks = defaultdict(lambda: [0, 0, 0, 0])
    for r in rows:
        ph = 'fase_medico' if r['phase'] == 'doctor_congelada' else 'fase_revisor'
        role = r['role']
        if role.startswith('fast_review'):
            k = 'revisor'
        elif role == 'doctor':
            k = 'medico'
        elif role in JUDGES:
            k = 'juizes'
        elif role == 'matcher':
            k = 'associador'
        elif role.startswith('patient'):
            k = 'paciente'
        else:
            k = 'outros'
        out[k] += r['cost_usd']
        t = toks[k]
        t[0] += r['tokens_in']; t[1] += r['tokens_out']; t[2] += r['tokens_reasoning'] or 0; t[3] += 1
        out[ph + ':' + k] += r['cost_usd']
    return out, toks


def encounter(base, variant, case, keep_doctor, model_dir=MODEL_DIR):
    got = q35_rows(base, variant, case, keep_doctor, model_dir)
    if not got:
        return None
    rows, res, p = got
    c, toks = split(rows)
    revs = [r for r in rows if r['role'].startswith('fast_review')]
    docs = [r for r in rows if r['role'] == 'doctor']
    lat = lambda xs: cc.pct([r['latency_s'] for r in xs if r['latency_s']], .5)
    deploy = sum(c[k] for k in ('medico', 'associador', 'paciente', 'revisor', 'outros'))
    return {'case': case, 'terminal': bool(res), 'medico': round(c['medico'], 6), 'revisor': round(c['revisor'], 6), 'associador': round(c['associador'], 6), 'paciente_api_equiv': round(c['paciente'], 6),
            'juizes': round(c['juizes'], 6), 'deploy': round(deploy, 6), 'total_com_juizes': round(deploy + c['juizes'], 6),
            'doctor_calls': len(docs), 'doctor_tokens_out': sum(r['tokens_out'] for r in docs), 'doctor_tokens_reasoning': sum(r['tokens_reasoning'] or 0 for r in docs),
            'reviewer_calls': len(revs), 'reviewer_tokens_in': sum(r['tokens_in'] for r in revs), 'reviewer_tokens_out': sum(r['tokens_out'] for r in revs), 'reviewer_tokens_reasoning': sum(r['tokens_reasoning'] or 0 for r in revs),
            'reviewer_latency_median_s': lat(revs), 'doctor_latency_median_s': lat(docs)}


def mean(xs):
    return round(sum(xs) / len(xs), 4) if xs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    base = a.base
    first = [e for e in (encounter(base, Q35, c, True) for c in CASES10) if e]
    reps = [e for e in (encounter(base, Q35R2, c, False) for c in ('case_001', 'case_009')) if e]
    glm = [e for e in (encounter(base, GLMB, c, True, GLM_DIR) for c in CASES10) if e]
    # other arms: reuse the existing aggregation (reviewer phase) and the frozen doctor phase, per encounter
    tmp = a.out.with_suffix('.others.json')
    cc.main(['--base', str(base), '--json', str(tmp)])
    d = json.loads(tmp.read_text())
    tmp.unlink()
    dp = d['doctor_phase']
    n_doc = 8
    doc_llm = sum(v['custo_usd'] for k, v in dp.items() if k.startswith('doctor|')) / n_doc
    doc_assoc = sum(v['custo_usd'] for k, v in dp.items() if k.startswith('matcher|')) / n_doc
    doc_pac = sum(v['custo_usd'] for k, v in dp.items() if k.startswith('patient|')) / n_doc
    arms = []
    for key, v in d['arms'].items():
        if key in ('sonnet_rep2',):
            continue
        n = v['encontros']
        oa = v['outros_atores']
        pr = lambda role: oa.get(role, {}).get('custo_usd', 0) / n
        rev = v['revisor']['custo_por_encontro_usd']
        assoc = pr('matcher'); pac = pr('patient_review'); jud = pr('judge') + pr('judge_proposal')
        deploy = doc_llm + doc_assoc + doc_pac + rev + assoc + pac
        arms.append({'arm': key, 'rotulo': v['rotulo'], 'encontros': n, 'medico': round(doc_llm, 4), 'associador': round(doc_assoc + assoc, 4), 'paciente_api_equiv': round(doc_pac + pac, 4), 'revisor': rev, 'revisor_base': v['revisor']['base'],
                     'juizes': round(jud, 4), 'deploy': round(deploy, 4), 'total_com_juizes': round(deploy + jud, 4),
                     'reviewer_calls': v['chamadas_revisor'], 'reviewer_tokens_in_per_enc': round(v['revisor']['entrada'] / n), 'reviewer_tokens_out_per_enc': round(v['revisor']['saida'] / n),
                     'reviewer_tokens_reasoning_per_enc': round(v['revisor']['raciocinio'] / n), 'reviewer_latency_call_median_s': v['revisor']['latencia_mediana_s'], 'reviewer_latency_call_p90_s': v['revisor']['latencia_p90_s'],
                     'billed_openrouter_per_enc': round(doc_llm + doc_assoc + assoc + (rev if v['revisor']['base'] == 'openrouter_cobrado' else 0) + jud, 4),
                     'frozen_doctor': True})

    def agg(es, label, arm='qwen35'):
        n = len(es)
        return {'arm': arm, 'rotulo': label, 'encontros': n, 'medico': mean([e['medico'] for e in es]), 'associador': mean([e['associador'] for e in es]), 'paciente_api_equiv': mean([e['paciente_api_equiv'] for e in es]),
                'revisor': mean([e['revisor'] for e in es]), 'revisor_base': 'openrouter_cobrado', 'juizes': mean([e['juizes'] for e in es]), 'deploy': mean([e['deploy'] for e in es]), 'total_com_juizes': mean([e['total_com_juizes'] for e in es]),
                'reviewer_calls': sum(e['reviewer_calls'] for e in es), 'reviewer_tokens_in_per_enc': round(sum(e['reviewer_tokens_in'] for e in es) / n), 'reviewer_tokens_out_per_enc': round(sum(e['reviewer_tokens_out'] for e in es) / n),
                'reviewer_tokens_reasoning_per_enc': round(sum(e['reviewer_tokens_reasoning'] for e in es) / n),
                'reviewer_latency_call_median_s': round(st.median([e['reviewer_latency_median_s'] for e in es if e['reviewer_latency_median_s']]), 2),
                'doctor_calls_per_enc': round(sum(e['doctor_calls'] for e in es) / n, 1), 'doctor_tokens_out_per_enc': round(sum(e['doctor_tokens_out'] for e in es) / n),
                'billed_openrouter_per_enc': mean([e['medico'] + e['associador'] + e['revisor'] + e['juizes'] for e in es]), 'frozen_doctor': False}
    q_common = [e for e in first if e['case'] in COMMON8]
    out = {'nota': 'Custos por encontro. Braços com médico GLM congelado: fase do médico paga uma vez (média dos 8 casos). Qwen4-35B: médico ao vivo. Juízes fora do custo de implantação. Casos fechados só como números.',
           'arms': arms, 'qwen35_8_casos_em_comum': agg(q_common, 'Qwen4-35B-A3B (médico + revisor), 8 casos em comum (001 incompleto)'),
           'qwen35_10_casos': agg(first, 'Qwen4-35B-A3B (médico + revisor), 10 casos'),
           'glm_10_casos': agg(glm, 'GLM 5.3 Flash (médico + revisor), 10 casos', 'glmboth'), 'glm_8_casos_em_comum': agg([e for e in glm if e['case'] in COMMON8], 'GLM 5.3 Flash (médico + revisor), 8 casos em comum', 'glmboth'), 'glm_encontros': glm, 'qwen35_encontros': first, 'qwen35_repeticoes': reps}
    a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for r in arms + [out['qwen35_8_casos_em_comum'], out['qwen35_10_casos'], out['glm_8_casos_em_comum'], out['glm_10_casos']]:
        print(f"{r['rotulo'][:46]:46} medico {r['medico']:.4f} assoc {r['associador']:.4f} pac {r['paciente_api_equiv']:.4f} rev {r['revisor']:.4f} deploy {r['deploy']:.4f} +juizes {r['total_com_juizes']:.4f} openrouter {r['billed_openrouter_per_enc']:.4f}")


if __name__ == '__main__':
    main()
