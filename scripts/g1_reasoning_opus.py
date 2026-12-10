#!/usr/bin/env python3
"""Analysis of the recorded reasoning (thinking) of a doctor model in the G1 cases, written by Claude Opus 5.5 (subscription CLI, effort high).

Why: the judges only see the final diagnosis and plan. This reads HOW the model solved each case (questions, hypotheses, exam decisions, use of the patient's facts, unsupported statements).
What Opus sees: the whole encounter of one execution (opening, patient answers, desk results, each doctor message with its recorded reasoning, orders, admission and plan), the facts available in the case
(so it can check claims), the reference diagnosis/management and the automatic judges' verdicts. The doctor model never saw the reference.
Output: reports/g1_<tag>_reasoning/<case>.json (+ _sintese.json with --synthesis). It is an automatic analysis by an LLM, not a clinician's review.
One call per case, no automatic retries (an existing file is never overwritten without --force). Subscription calls cost nothing at OpenRouter; tokens and API-equivalent cost go into <dir>/_usage.json.

  python3 scripts/g1_reasoning_opus.py --data <artifact dir>/g1.json --run qwen4 --cases g1_012          # one case
  python3 scripts/g1_reasoning_opus.py --data <artifact dir>/g1.json --run qwen4 --all --workers 4
  python3 scripts/g1_reasoning_opus.py --data <artifact dir>/g1.json --run qwen4 --synthesis
"""
import argparse, concurrent.futures as cf, datetime, json, shutil, subprocess, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = 'claude-opus-5-5'
SLUG = 'opus-5-5'
EFFORT = 'high'
SYSTEM = ('You are an experienced physician and an evaluator of the clinical reasoning of language models. Answer only with the JSON object requested, written in Brazilian Portuguese '
          '(short quotations of the model stay in English, with a Portuguese translation). Do not use tools, files or the web; use only the material given and your own medical knowledge.')
CASE_PROMPT = """You will analyse the RECORDED REASONING (thinking) of an AI model ({model_name}, maximum reasoning effort) that acted as the physician in a simulated primary-care consultation.
The model talked to a simulated patient, could order tests from a desk, and ended with an admission (final diagnosis, reasoning and management plan). The model never saw the reference below.

CASE FACTS (what exists in the case; use them to check whether the physician's statements are supported):
Patient: {age}-year-old {sex}. Presenting complaint: "{complaint}"
History facts available: {facts}
Findings/tests available: {obs}

REFERENCE (hidden from the model): diagnosis: {ref_dx}
Reference management items: {ref_items}

AUTOMATIC JUDGES (LLM; the conduct judge reads only the final plan and diagnosis, not the conversation): diagnosis correct = {dx_ok}; conduct overall = {overall}
Conduct items: {items}

FULL ENCOUNTER, in order. "REASONING" is the model's recorded thinking before each message.
{transcript}

TASK. Describe how the model solved this case, judging the quality of its reasoning, not only the result. Be concrete and anchored in the text: quote at most 25 words per quotation.
- Only call something unsupported or invented if it is not in the case facts, the patient's answers or the desk results shown above; give the quotation.
- Separate what the reasoning shows from what the judges said. If the judge's verdict looks wrong or right for a reason visible in the transcript, say so in relacao_com_juiz.
- This is an automatic analysis for a researcher; it is not a clinical review. Do not give a clinical recommendation for a real patient."""
SYN_PROMPT = """Below are your own analyses of the recorded reasoning of {model_name} (maximum reasoning effort) as the physician in {n} simulated primary-care cases (one execution per case).
Write a synthesis for the researcher: how this model reasons, recurring strengths, recurring problems, how its exam and conversation decisions look, how often it states things not supported by the case, and how its reasoning relates to the judge verdicts.
Base it only on the analyses below; do not invent cases. Name the case ids that support each point.

{body}"""
CASE_SCHEMA = {'type': 'object', 'additionalProperties': False,
               'required': ['resumo', 'etapas', 'hipoteses', 'uso_dos_fatos', 'decisao_sobre_exames', 'conduta_e_plano', 'acertos', 'problemas', 'afirmacoes_sem_fonte', 'relacao_com_juiz', 'nota_geral'],
               'properties': {
                   'resumo': {'type': 'string', 'description': '3 to 5 sentences: how the model solved this case'},
                   'etapas': {'type': 'array', 'maxItems': 10, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['n', 'o_que_pensou', 'avaliacao'],
                              'properties': {'n': {'type': 'integer', 'description': 'number of the doctor message, from 1'}, 'o_que_pensou': {'type': 'string'}, 'avaliacao': {'type': 'string'}}}},
                   'hipoteses': {'type': 'string', 'description': 'which diagnoses it considered, how it narrowed them, whether it anchored early'},
                   'uso_dos_fatos': {'type': 'string', 'description': 'whether it used the patient answers and the findings correctly'},
                   'decisao_sobre_exames': {'type': 'string', 'description': 'why it ordered or did not order tests and whether the reasoning was sound'},
                   'conduta_e_plano': {'type': 'string', 'description': 'how the plan was built and its fit with the diagnosis'},
                   'acertos': {'type': 'array', 'maxItems': 4, 'items': {'type': 'string'}},
                   'problemas': {'type': 'array', 'maxItems': 4, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['descricao', 'trecho_en', 'trecho_pt', 'gravidade'],
                                 'properties': {'descricao': {'type': 'string'}, 'trecho_en': {'type': 'string'}, 'trecho_pt': {'type': 'string'}, 'gravidade': {'type': 'string', 'enum': ['baixa', 'media', 'alta']}}}},
                   'afirmacoes_sem_fonte': {'type': 'array', 'maxItems': 4, 'items': {'type': 'string'}, 'description': 'statements in reasoning, speech or plan not supported by the case; empty if none'},
                   'relacao_com_juiz': {'type': 'string'},
                   'nota_geral': {'type': 'string', 'enum': ['bom', 'aceitavel', 'com_ressalvas', 'ruim']}}}
SYN_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['como_raciocina', 'pontos_fortes', 'problemas_recorrentes', 'exames_e_conversa', 'afirmacoes_sem_fonte', 'relacao_com_juiz', 'limites'],
              'properties': {'como_raciocina': {'type': 'string'}, 'pontos_fortes': {'type': 'array', 'maxItems': 6, 'items': {'type': 'string'}},
                             'problemas_recorrentes': {'type': 'array', 'maxItems': 6, 'items': {'type': 'string'}}, 'exames_e_conversa': {'type': 'string'},
                             'afirmacoes_sem_fonte': {'type': 'string'}, 'relacao_com_juiz': {'type': 'string'}, 'limites': {'type': 'string'}}}


def call(prompt, schema, key):
    cli = shutil.which('claude')
    if not cli:
        raise RuntimeError('claude CLI not installed')
    cmd = [cli, '--print', '--output-format', 'json', '--model', MODEL, '--effort', EFFORT, '--system-prompt', SYSTEM,
           '--json-schema', json.dumps(schema, separators=(',', ':')), '--tools', '', '--no-chrome', '--no-session-persistence', '--safe-mode']
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as cwd:  # empty cwd: no project memory or instructions can leak in
        done = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=1200, check=False, cwd=cwd)
    try:
        env = json.loads(done.stdout)
    except json.JSONDecodeError:
        env = {}
    if done.returncode or not isinstance(env, dict) or env.get('is_error'):
        raise RuntimeError(f'claude CLI failed: exit={done.returncode} status={env.get("api_error_status") if isinstance(env, dict) else None}')
    reported = sorted(env['modelUsage']) if isinstance(env.get('modelUsage'), dict) else []
    if not any(SLUG in r.replace('.', '-') for r in reported):
        raise RuntimeError('model identity not observed: ' + str(reported))
    out = env.get('structured_output')
    if not isinstance(out, dict):
        out = json.loads(env.get('result', ''))
    missing = [k for k in key if k not in out]
    if missing:
        raise RuntimeError('missing fields: ' + ','.join(missing))
    u = env.get('usage') or {}
    return out, {'models_reported': reported, 'latency_s': round(time.monotonic() - t0, 1), 'input_tokens': u.get('input_tokens'),
                 'cache_tokens': int(u.get('cache_read_input_tokens', 0) or 0) + int(u.get('cache_creation_input_tokens', 0) or 0),
                 'output_tokens': u.get('output_tokens'), 'api_equivalent_cost_usd': env.get('total_cost_usd')}


def transcript(run):
    out, n = [], 0
    for s in run['steps']:
        k = s['kind']
        if k == 'opening':
            out.append('[OPENING — what the physician receives]\n' + s['text'])
        elif k == 'patient':
            out.append('[PATIENT]\n' + s['text'])
        elif k == 'desk_note':
            out.append('[DESK NOTE]\n' + s['text'])
        elif k == 'desk_result':
            out.append('[DESK RESULT]\n' + s['text'])
        elif k == 'doctor':
            n += 1
            parts = [f'[PHYSICIAN MESSAGE {n}]', 'SPEECH TO PATIENT: ' + (s.get('speech') or '(none)'), 'REASONING: ' + (s.get('reasoning') or '(none recorded)')]
            for o in s.get('orders') or []:
                if o.get('tool') == 'admission':
                    parts.append('ADMISSION — diagnosis: ' + str(o.get('diagnosis')) + '\nADMISSION reasoning: ' + str(o.get('reasoning')) + '\nMANAGEMENT PLAN: ' + str(o.get('plan')))
                else:
                    parts.append('ORDER: ' + str(o.get('tool')) + ' ' + json.dumps(o.get('tests'), ensure_ascii=False) + ' | hypothesis: ' + str(o.get('hypothesis')) + ' | decision: ' + str(o.get('decision')))
            out.append('\n'.join(parts))
    return '\n\n'.join(out)


def case_prompt(c, run, model_name):
    cj = run.get('conduct') or {}
    items = '; '.join(f"{i.get('item_id')}={i.get('status')} ({i.get('note')})" for i in cj.get('items', [])) or 'none'
    ref_items = '; '.join(f"{m.get('id') or m.get('item_id')}: {m.get('management')}" for m in c.get('management_reference', [])) or 'none'
    return CASE_PROMPT.format(model_name=model_name, age=c['age'], sex=c['sex'], complaint=c['complaint'], facts=json.dumps(c.get('history_facts'), ensure_ascii=False),
                              obs=json.dumps([f"{o['name']}: {o['value']}" for o in c.get('observations', [])], ensure_ascii=False), ref_dx=c.get('reference_dx'), ref_items=ref_items,
                              dx_ok=run.get('diagnosis_correct'), overall=cj.get('overall'), items=items, transcript=transcript(run))


def one(c, run, outdir, model_name, force):
    out = outdir / (c['case_id'] + '.json')
    if out.exists() and not force:
        return c['case_id'], 'skipped (exists)', None
    res, usage = call(case_prompt(c, run, model_name), CASE_SCHEMA, CASE_SCHEMA['required'])
    out.write_text(json.dumps({'schema_version': '1.0.0', 'case_id': c['case_id'], 'analysed_model': model_name, 'analyst': MODEL, 'effort': EFFORT, 'generated': datetime.date.today().isoformat(),
                               'transport': 'claude_code_subscription_cli', 'status': 'automatic_analysis_not_clinician_review', 'analysis': res}, ensure_ascii=False, indent=1) + '\n')
    return c['case_id'], f"ok, nota {res['nota_geral']}", usage


def synthesis(outdir, model_name, n_expected):
    files = sorted(outdir.glob('g1_*.json'))
    rows = []
    for f in files:
        a = json.loads(f.read_text())['analysis']
        rows.append(f"## {f.stem} · nota {a['nota_geral']}\nresumo: {a['resumo']}\nhipóteses: {a['hipoteses']}\nexames: {a['decisao_sobre_exames']}\nproblemas: " + ' | '.join(p['descricao'] for p in a['problemas'])
                    + '\nsem fonte: ' + ' | '.join(a['afirmacoes_sem_fonte']) + '\nrelação com o juiz: ' + a['relacao_com_juiz'])
    res, usage = call(SYN_PROMPT.format(model_name=model_name, n=len(files), body='\n\n'.join(rows)), SYN_SCHEMA, SYN_SCHEMA['required'])
    (outdir / '_sintese.json').write_text(json.dumps({'schema_version': '1.0.0', 'analysed_model': model_name, 'analyst': MODEL, 'effort': EFFORT, 'cases': len(files), 'generated': datetime.date.today().isoformat(),
                                                      'status': 'automatic_analysis_not_clinician_review', 'synthesis': res}, ensure_ascii=False, indent=1) + '\n')
    return usage


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', type=Path, required=True, help='artifact g1.json')
    ap.add_argument('--run', default='qwen4', help='key of the execution inside each case of g1.json')
    ap.add_argument('--model-name', default='Qwen4-35B-A3B')
    ap.add_argument('--out', type=Path, default=None)
    ap.add_argument('--cases', nargs='*', default=[])
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--synthesis', action='store_true')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    outdir = a.out or ROOT / 'reports' / f'g1_{a.run}_reasoning'
    outdir.mkdir(parents=True, exist_ok=True)
    usage_path = outdir / '_usage.json'
    usage = json.loads(usage_path.read_text()) if usage_path.exists() else {}
    if a.synthesis:
        usage['_sintese'] = synthesis(outdir, a.model_name, 20)
        usage_path.write_text(json.dumps(usage, indent=1, sort_keys=True) + '\n')
        print('synthesis ok')
        return
    d = json.loads(a.data.read_text(encoding='utf-8'))
    cases = {c['case_id']: c for c in d['cases'] if c.get(a.run)}
    want = sorted(cases) if a.all else a.cases
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(one, cases[c], cases[c][a.run], outdir, a.model_name, a.force): c for c in want}
        for f in cf.as_completed(futs):
            c = futs[f]
            try:
                _, msg, u = f.result()
            except Exception as exc:  # a failure is reported, never retried here
                print(c, 'FAILED', type(exc).__name__, str(exc)[:160], flush=True)
                continue
            if u:
                usage[c] = u
            print(c, msg, flush=True)
            usage_path.write_text(json.dumps(usage, indent=1, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
