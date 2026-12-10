#!/usr/bin/env python3
"""Reasoning of Qwen4-35B-A3B in the v6.3 condition (doctor and reviewer) next to the reviewer reasoning of Qwen4 Max, in two parts.

  python3 scripts/v63_q35_reasoning.py metrics --base <data worktree> --out <dir>/reasoning_metrics.json     # deterministic, read-only, no model call
  python3 scripts/v63_q35_reasoning.py analyse --base <data worktree> --out <private dir> --cases case_002 ...   # Claude Opus 5.5 (subscription CLI, effort high), one call per case, no retries
  python3 scripts/v63_q35_reasoning.py synthesis --base <data worktree> --out <private dir>

Metrics: tokens of reasoning, reasoning/output ratio, hedging markers per 1000 characters, per stage (doctor of the 35B; reviewer stages of both arms). Closed cases only as numbers.
Analysis: Opus reads the recorded reasoning of the 35B as doctor and as reviewer, and the reasoning of Qwen4 Max as reviewer of the frozen GLM 5.3 Flash encounter of the same case, and describes how each reasoned. Caveat written into the prompt:
the two reviewers did NOT read the same encounter (35B reviewed its own consultation, Max the frozen GLM one), so differences mix reviewer and input. Subscription calls do not touch the OpenRouter ledger; tokens and API-equivalent cost go to _usage.json.
The analysis files hold text of closed (NEJM) cases: they live only in the git-ignored data folder and in the owner's artifact, never in the repository. An automatic analysis, not a clinician's review.
"""
import argparse, concurrent.futures as cf, datetime, json, re, statistics as st, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'src')]
import v63_q35_export as ex
import g1_reasoning_opus as g1

COMMON = ['case_001', 'case_002', 'case_003', 'case_004', 'case_005', 'case_011', 'case_017', 'case_018']
ALL = ['case_001', 'case_002', 'case_003', 'case_004', 'case_005', 'case_009', 'case_010', 'case_011', 'case_017', 'case_018']
STAGES = ['fast_review_sol', 'fast_review_sol_post_followup', 'fast_review_astra']
HEDGE = re.compile(r"\b(wait|actually|hmm|let me (?:re)?(?:check|verify|reconsider|re-read)|double[- ]check|on second thought|but then|alternatively|re-?evaluat\w*)\b", re.I)


def q35_path(base, case):
    return Path(base) / 'runs/v5/v6_qwen35' / ex.VARIANT / 'run1/logs/raw' / ex.MODEL_DIR / f'{case}.jsonl'


def max_path(base, case):
    return Path(base) / 'runs/v5/v6_qwen/glm_both_q1/run1/logs/raw/z-ai__glm-5.3-flash' / f'{case}.jsonl'


def events(p):
    return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]


def responses(ev):
    """(role, reasoning, content, completion_tokens, reasoning_tokens, finish) of every model response, in order."""
    out = []
    for e in ev:
        if e['event'] != 'response':
            continue
        ch = (e['response'].get('choices') or [{}])[0]
        m = ch.get('message') or {}
        u = e['response'].get('usage') or {}
        out.append({'role': str(e.get('role')), 'reasoning': m.get('reasoning') or m.get('reasoning_content') or '', 'content': m.get('content') or '', 'completion_tokens': u.get('completion_tokens') or 0,
                    'reasoning_tokens': (u.get('completion_tokens_details') or {}).get('reasoning_tokens') or 0, 'finish': ch.get('finish_reason'), 'model': e['response'].get('model')})
    return out


def stat(rows):
    r = sum(x['reasoning_tokens'] for x in rows)
    c = sum(x['completion_tokens'] for x in rows)
    rc = sum(len(x['reasoning']) for x in rows)
    h = sum(len(HEDGE.findall(x['reasoning'])) for x in rows)
    return {'calls': len(rows), 'reasoning_tokens': r, 'completion_tokens': c, 'reasoning_share': round(r / c, 3) if c else None, 'reasoning_chars': rc, 'content_chars': sum(len(x['content']) for x in rows),
            'hedges': h, 'hedges_per_1k_chars': round(1000 * h / rc, 2) if rc else None, 'length_stops': sum(1 for x in rows if x['finish'] == 'length')}


def metrics(base):
    out = {'cases': {}}
    for case in ALL:
        row = {}
        p = q35_path(base, case)
        if p.exists():
            rs = responses(events(p))
            row['q35_doctor'] = stat([x for x in rs if x['role'] == 'doctor'])
            for s in STAGES:
                row['q35_' + s] = stat([x for x in rs if x['role'] == s])
        p = Path(base) / 'runs/v5/v6_qwen35/glm_glmboth_v62fix3glm/run1/logs/raw/z-ai__glm-5.3-flash' / f'{case}.jsonl'
        if p.exists():
            rs = responses(events(p))
            for s in STAGES:
                row['glm_' + s] = stat([x for x in rs if x['role'] == s])
        p = max_path(base, case)
        if case in COMMON and p.exists():
            rs = responses(events(p))
            for s in STAGES:
                row['max_' + s] = stat([x for x in rs if x['role'] == s])
        out['cases'][case] = row

    def agg(prefix, cases, key):
        xs = [out['cases'][c].get(prefix) for c in cases if out['cases'][c].get(prefix)]
        xs = [x for x in xs if x['calls']]
        return xs

    out['summary'] = {}
    for name, prefixes, cases in (('q35_doctor', ['q35_doctor'], ALL), ('q35_reviewer_common8', ['q35_' + s for s in STAGES], COMMON), ('max_reviewer_common8', ['max_' + s for s in STAGES], COMMON), ('glm_reviewer_common8', ['glm_' + s for s in STAGES], COMMON), ('glm_reviewer_all10', ['glm_' + s for s in STAGES], ALL), ('q35_reviewer_all10', ['q35_' + s for s in STAGES], ALL)):
        rows = []
        for c in cases:
            parts = [out['cases'][c].get(p) for p in prefixes if out['cases'][c].get(p) and out['cases'][c][p]['calls']]
            if parts:
                rows.append({k: sum(x[k] for x in parts) for k in ('calls', 'reasoning_tokens', 'completion_tokens', 'reasoning_chars', 'content_chars', 'hedges', 'length_stops')})
        n = len(rows)
        tot = {k: sum(r[k] for r in rows) for k in rows[0]} if rows else {}
        out['summary'][name] = {'encounters': n, **tot, 'reasoning_tokens_per_encounter_median': st.median([r['reasoning_tokens'] for r in rows]) if rows else None,
                                'reasoning_tokens_per_call': round(tot['reasoning_tokens'] / tot['calls']) if rows else None, 'reasoning_share': round(tot['reasoning_tokens'] / tot['completion_tokens'], 3) if rows else None,
                                'hedges_per_1k_chars': round(1000 * tot['hedges'] / tot['reasoning_chars'], 2) if rows else None}
    # per stage, common 8
    out['summary']['by_stage_common8'] = {}
    for s in STAGES:
        d = {}
        for arm in ('q35', 'max', 'glm'):
            xs = [out['cases'][c].get(f'{arm}_{s}') for c in COMMON]
            xs = [x for x in xs if x and x['calls']]
            d[arm] = {'calls': sum(x['calls'] for x in xs), 'reasoning_tokens_per_call': round(sum(x['reasoning_tokens'] for x in xs) / max(sum(x['calls'] for x in xs), 1)), 'completion_tokens_per_call': round(sum(x['completion_tokens'] for x in xs) / max(sum(x['calls'] for x in xs), 1)),
                      'hedges_per_1k_chars': round(1000 * sum(x['hedges'] for x in xs) / max(sum(x['reasoning_chars'] for x in xs), 1), 2)}
        out['summary']['by_stage_common8'][s] = d
    return out


def cap(text, n, head=0.6):
    text = text or ''
    if len(text) <= n:
        return text
    h = int(n * head)
    return text[:h] + f'\n[... {len(text) - n} characters omitted ...]\n' + text[-(n - h):]


def doctor_section(ev):
    steps = ex.steps_of(ev)
    out, n = [], 0
    for s in steps:
        k = s['kind']
        if k == 'opening':
            out.append('[OPENING]\n' + cap(s['text'], 1500))
        elif k == 'patient':
            out.append('[PATIENT]\n' + cap(s['text'], 700))
        elif k in ('desk_note', 'desk_result'):
            out.append('[DESK]\n' + cap(s['text'], 900))
        elif k == 'doctor':
            n += 1
            parts = [f'[PHYSICIAN MESSAGE {n}]', 'SPEECH: ' + cap(s.get('speech') or '(none)', 500), 'REASONING: ' + cap(s.get('reasoning') or '(none recorded)', 3000)]
            for o in s.get('orders') or []:
                if o.get('tool') == 'admission':
                    parts.append('ADMISSION diagnosis: ' + str(o.get('diagnosis')) + '\nADMISSION reasoning: ' + cap(str(o.get('reasoning')), 1200) + '\nPLAN: ' + cap(str(o.get('plan')), 1200))
                else:
                    parts.append('ORDER: ' + str(o.get('tool')) + ' ' + json.dumps(o.get('tests'), ensure_ascii=False) + ' | hypothesis: ' + cap(str(o.get('hypothesis')), 300))
            out.append('\n'.join(parts))
    return '\n\n'.join(out)


def reviewer_section(ev, with_input):
    rs = [r for r in responses(ev) if r['role'] in STAGES]
    inputs = {e['stage']: e for e in ev if e['event'] == 'fast_review_input'}
    out = []
    if with_input and inputs:
        first = inputs.get('sol') or next(iter(inputs.values()))
        out.append('[ENCOUNTER AS THE REVIEWER SAW IT]\n' + cap(first.get('blinded_input'), 14000))
    pipe = ex.review_pipeline(ev)
    for r in rs:
        out.append(f"[REVIEWER STAGE {r['role'].replace('fast_review_', '')}] finish={r['finish']} reasoning_tokens={r['reasoning_tokens']}\nREASONING:\n{cap(r['reasoning'], 12000)}\nOUTPUT:\n{cap(r['content'], 6000)}")
    qa = [p for p in pipe if p['tipo'] in ('pergunta', 'resposta')]
    if qa:
        out.append('[FOLLOW-UP BETWEEN STAGES]\n' + '\n'.join(f"{p['tipo'].upper()} ({p.get('phase')}): " + cap(json.dumps(p.get('questions') or p.get('text'), ensure_ascii=False), 900) for p in qa))
    return '\n\n'.join(out)


def result_of(ev):
    return next((e['result'] for e in ev if e['event'] == 'case_complete'), None)


def verdicts(ev, label):
    res = result_of(ev)
    fail = next((e for e in ev if e['event'] == 'fast_review_failed'), None)
    if not res:
        return f"{label}: NO FINAL DIAGNOSIS: the final reviewer output failed validation ({fail.get('error_type') if fail else 'unknown'}); the encounter ended as a failure of that arm."
    return f"{label}: final diagnosis = {res.get('dx_agent')} | judge says correct = {res.get('judge_correct')} | doctor proposal before review = {res.get('proposal_dx')} | proposal judged correct = {res.get('proposal_correct')}"


SYSTEM = ('You are an experienced physician and an evaluator of the clinical reasoning of language models. Answer only with the JSON object requested, written in Brazilian Portuguese '
          '(short quotations of the model stay in English, with a Portuguese translation). Do not use tools, files or the web; use only the material given and your own medical knowledge.')
CASE_PROMPT = """You will analyse the RECORDED REASONING (thinking) of two AI models in a simulated emergency/primary-care workflow ("v6.3"): a doctor model talks to a simulated patient and orders tests from a desk, then reviewer stages give second opinions on the encounter and a final diagnosis is produced.
Models: A = Qwen4-35B-A3B (xhigh reasoning), which played BOTH the doctor and the reviewer. B = Qwen4 Max, which played only the reviewer, reading the frozen consultation of a different doctor (GLM 5.3 Flash) of the same case.
IMPORTANT LIMIT: A and B did NOT read the same encounter (A reviewed its own consultation, B the GLM one), so differences between their reviews mix reviewer quality and input quality. Say so when it matters.
The models never saw the reference below.

CASE: {age}-year-old {sex}. Presenting complaint: "{complaint}"
REFERENCE DIAGNOSIS (hidden from the models): {ref_dx}
OUTCOMES (automatic LLM judges, not clinicians; the diagnosis judge compares the final diagnosis text with the reference):
{verd_a}
{verd_b}

=== PART 1. MODEL A AS DOCTOR (full consultation, with its recorded reasoning; long reasoning is shortened) ===
{doctor_a}

=== PART 2. MODEL A AS REVIEWER (on its own consultation) ===
{rev_a}

=== PART 3. MODEL B AS REVIEWER (on the GLM 5.3 Flash consultation) ===
{rev_b}

TASK. Judge the quality of the REASONING, not only the result. Be concrete and anchored in the text; quote at most 25 words per quotation.
- Only call something unsupported if it is not in the patient's answers or the desk results shown; give the quotation.
- Describe how each model reasoned (depth, whether it anchored early, whether it used the follow-up answers and the tests, how it dealt with uncertainty, whether the reasoning and the final output agree, hedging and loops).
- Compare A and B as reviewers where Part 3 exists; if Part 3 is empty, leave comparison fields as "sem comparação neste caso" and set quem_raciocinou_melhor to nao_comparavel.
- This is an automatic analysis for a researcher, not a clinical review. Do not give recommendations for a real patient."""
PROB = {'type': 'object', 'additionalProperties': False, 'required': ['descricao', 'trecho_en', 'trecho_pt', 'gravidade'],
        'properties': {'descricao': {'type': 'string'}, 'trecho_en': {'type': 'string'}, 'trecho_pt': {'type': 'string'}, 'gravidade': {'type': 'string', 'enum': ['baixa', 'media', 'alta']}}}
REV = {'type': 'object', 'additionalProperties': False, 'required': ['o_que_fez', 'efeito_na_proposta', 'qualidade', 'observacoes'],
       'properties': {'o_que_fez': {'type': 'string', 'description': 'how it reasoned in each stage, 3 to 5 sentences'}, 'efeito_na_proposta': {'type': 'string', 'enum': ['melhorou', 'manteve', 'piorou', 'nao_aplicavel']},
                      'qualidade': {'type': 'string', 'enum': ['bom', 'aceitavel', 'com_ressalvas', 'ruim', 'sem_dados']}, 'observacoes': {'type': 'string'}}}
CASE_SCHEMA = {'type': 'object', 'additionalProperties': False,
               'required': ['resumo', 'medico_a', 'revisor_a', 'revisor_b', 'comparacao', 'quem_raciocinou_melhor', 'relacao_com_juizes', 'nota_geral_a'],
               'properties': {'resumo': {'type': 'string', 'description': '3 to 5 sentences'},
                              'medico_a': {'type': 'object', 'additionalProperties': False, 'required': ['como_conduziu', 'uso_dos_fatos', 'qualidade_do_raciocinio', 'problemas', 'afirmacoes_sem_fonte'],
                                           'properties': {'como_conduziu': {'type': 'string'}, 'uso_dos_fatos': {'type': 'string'}, 'qualidade_do_raciocinio': {'type': 'string', 'enum': ['bom', 'aceitavel', 'com_ressalvas', 'ruim']},
                                                          'problemas': {'type': 'array', 'maxItems': 4, 'items': PROB}, 'afirmacoes_sem_fonte': {'type': 'array', 'maxItems': 4, 'items': {'type': 'string'}}}},
                              'revisor_a': REV, 'revisor_b': REV,
                              'comparacao': {'type': 'string', 'description': 'differences in how A and B reasoned as reviewers: depth, hedging, anchoring, fidelity to the record, use of the follow-up answers, agreement between reasoning and output'},
                              'quem_raciocinou_melhor': {'type': 'string', 'enum': ['a', 'b', 'empate', 'nao_comparavel']},
                              'relacao_com_juizes': {'type': 'string'}, 'nota_geral_a': {'type': 'string', 'enum': ['bom', 'aceitavel', 'com_ressalvas', 'ruim']}}}
SYN_PROMPT = """Below are your own per-case analyses of the recorded reasoning of A = Qwen4-35B-A3B (doctor and reviewer, xhigh reasoning) and, where it existed, B = Qwen4 Max (reviewer of the frozen GLM 5.3 Flash consultation) in {n} cases of the v6.3 condition (one execution per case; two of A's encounters ended in a validation failure of the final reviewer output).
Deterministic numbers (do not recompute): {metrics}
Costs per encounter at billed OpenRouter prices: {costs}
Write a synthesis for the researcher: how A reasons as doctor and as reviewer, recurring strengths and problems, how A's reasoning differs from B's, where each was better, and what this implies for using the cheaper model. Base it only on the analyses and numbers given, name the case ids behind each point, and keep the caveat that A and B read different encounters.

{body}"""
SYN_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['como_a_raciocina_como_medico', 'como_a_raciocina_como_revisor', 'diferencas_para_b', 'onde_a_foi_melhor', 'onde_b_foi_melhor', 'problemas_recorrentes_a', 'custo_e_raciocinio', 'limites'],
              'properties': {k: {'type': 'string'} for k in ('como_a_raciocina_como_medico', 'como_a_raciocina_como_revisor', 'custo_e_raciocinio', 'limites')} | {k: {'type': 'array', 'maxItems': 6, 'items': {'type': 'string'}} for k in ('diferencas_para_b', 'onde_a_foi_melhor', 'onde_b_foi_melhor', 'problemas_recorrentes_a')}}


def build_prompt(base, case):
    ea = events(q35_path(base, case))
    pat = json.loads((Path(base) / 'runs/v5/v6/cases_v6' / case / 'patient.json').read_text())
    ref = json.loads((Path(base) / 'runs/v5/v6/cases_v6' / case / 'reference.json').read_text())
    pb = max_path(base, case)
    eb = events(pb) if case in COMMON and pb.exists() else None
    return CASE_PROMPT.format(age=pat['initial'].get('age_years'), sex=pat['initial'].get('sex_recorded'), complaint=pat['initial'].get('chief_complaint'), ref_dx=ref.get('correct_diagnosis'),
                              verd_a=verdicts(ea, 'A (Qwen4-35B-A3B)'), verd_b=verdicts(eb, 'B (Qwen4 Max, GLM doctor)') if eb else 'B: not run on this case.',
                              doctor_a=doctor_section(ea), rev_a=reviewer_section(ea, with_input=False), rev_b=reviewer_section(eb, with_input=True) if eb else '(none: Qwen4 Max did not review this case)')


def one(base, case, outdir, force):
    out = outdir / f'{case}.json'
    if out.exists() and not force:
        return case, 'skipped (exists)', None
    res, usage = g1.call(build_prompt(base, case), CASE_SCHEMA, CASE_SCHEMA['required'])
    out.write_text(json.dumps({'schema_version': '1.0.0', 'case_id': case, 'analyst': g1.MODEL, 'effort': g1.EFFORT, 'generated': datetime.date.today().isoformat(), 'transport': 'claude_code_subscription_cli',
                               'status': 'automatic_analysis_not_clinician_review', 'analysis': res}, ensure_ascii=False, indent=1) + '\n')
    return case, f"ok, nota A {res['nota_geral_a']}, melhor {res['quem_raciocinou_melhor']}", usage


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['metrics', 'analyse', 'synthesis'])
    ap.add_argument('--base', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--cases', nargs='*', default=[])
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--costs', type=Path, help='v63q35_costs.json, for the synthesis prompt')
    ap.add_argument('--metrics', type=Path, help='reasoning_metrics.json, for the synthesis prompt')
    a = ap.parse_args()
    if a.mode == 'metrics':
        m = metrics(a.base)
        a.out.write_text(json.dumps(m, ensure_ascii=False, indent=1))
        print(json.dumps(m['summary'], indent=1))
        return
    a.out.mkdir(parents=True, exist_ok=True)
    up = a.out / '_usage.json'
    usage = json.loads(up.read_text()) if up.exists() else {}
    if a.mode == 'synthesis':
        rows = []
        for f in sorted(a.out.glob('case_*.json')):
            x = json.loads(f.read_text())['analysis']
            rows.append(f"## {f.stem} · nota A {x['nota_geral_a']} · melhor: {x['quem_raciocinou_melhor']}\nresumo: {x['resumo']}\nmédico A: {x['medico_a']['como_conduziu']} (qualidade {x['medico_a']['qualidade_do_raciocinio']}; problemas: " + ' | '.join(p['descricao'] for p in x['medico_a']['problemas'])
                        + f")\nrevisor A: {x['revisor_a']['o_que_fez']} (efeito {x['revisor_a']['efeito_na_proposta']}, {x['revisor_a']['qualidade']})\nrevisor B: {x['revisor_b']['o_que_fez']} (efeito {x['revisor_b']['efeito_na_proposta']}, {x['revisor_b']['qualidade']})\ncomparação: {x['comparacao']}\njuízes: {x['relacao_com_juizes']}")
        met = json.dumps(json.loads(a.metrics.read_text())['summary'], ensure_ascii=False) if a.metrics else 'n/a'
        cst = 'n/a'
        if a.costs:
            c = json.loads(a.costs.read_text())
            cst = json.dumps({'qwen35_10_casos': {k: c['qwen35_10_casos'][k] for k in ('medico', 'revisor', 'deploy', 'billed_openrouter_per_enc')}, 'qwen4_max': next({k: x[k] for k in ('revisor', 'deploy', 'billed_openrouter_per_enc')} for x in c['arms'] if x['arm'] == 'both')})
        res, u = g1.call(SYN_PROMPT.format(n=len(rows), metrics=met, costs=cst, body='\n\n'.join(rows)), SYN_SCHEMA, SYN_SCHEMA['required'])
        (a.out / '_sintese.json').write_text(json.dumps({'schema_version': '1.0.0', 'analyst': g1.MODEL, 'effort': g1.EFFORT, 'cases': len(rows), 'generated': datetime.date.today().isoformat(), 'status': 'automatic_analysis_not_clinician_review', 'synthesis': res}, ensure_ascii=False, indent=1) + '\n')
        usage['_sintese'] = u
        up.write_text(json.dumps(usage, indent=1, sort_keys=True) + '\n')
        print('synthesis ok')
        return
    want = ALL if a.all else a.cases
    with cf.ThreadPoolExecutor(a.workers) as pool:
        futs = {pool.submit(one, a.base, c, a.out, a.force): c for c in want}
        for f in cf.as_completed(futs):
            c = futs[f]
            try:
                _, msg, u = f.result()
            except Exception as exc:  # a failure is reported, never retried here
                print(c, 'FAILED', type(exc).__name__, str(exc)[:200], flush=True)
                continue
            if u:
                usage[c] = u
            print(c, msg, flush=True)
            up.write_text(json.dumps(usage, indent=1, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
