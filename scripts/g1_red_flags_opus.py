#!/usr/bin/env python3
"""Reference checklist of clinical red flags per presenting complaint, written by Claude Opus 5.5 (subscription CLI, effort high).

Why: the source articles of the G1 cases (treatment reviews) rarely say which red flags must be excluded, so there is no reference for that part of the visit. This gives a gabarito.
What Opus sees: only age, sex and the patient's chief complaint (no diagnosis, no history facts, no article), so the list is about the COMPLAINT and cannot be anchored on the answer.
What it must list: only features of history and physical examination (no tests, no imaging), at most 12, with the exact question or maneuver and the dangerous condition each one points to.
Output: cases_g1/<case>/red_flags.json (not read by the runner; the doctor never sees it). Status: written from the model's general medical knowledge, NOT from the article; pending clinician review.
One call per case, no automatic retries (an existing file is never overwritten without --force). Subscription calls cost nothing at OpenRouter; tokens and API-equivalent cost go into reports/g1_red_flags_opus_usage.json.

  python3 scripts/g1_red_flags_opus.py --cases g1_016            # one case
  python3 scripts/g1_red_flags_opus.py --all --workers 4
"""
import argparse, concurrent.futures as cf, datetime, json, shutil, subprocess, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = 'claude-opus-5-5'
SLUG = 'opus-5-5'
EFFORT = 'high'
SYSTEM = ('You are an experienced physician writing a reference checklist for a medical benchmark. Answer only with the JSON object requested. '
          'Do not use tools, files or the web; use your own medical knowledge.')
PROMPT = ('Presenting complaint at the visit: "{complaint}" (patient: {age}-year-old {sex}).\n\n'
          'List the clinical red flags for this presenting complaint: features of the HISTORY or PHYSICAL EXAMINATION that would point to a dangerous or secondary cause, '
          'or that would change urgency or management, and that a physician must ask about or look for before treating the problem as benign.\n'
          'Rules: only history and physical examination (symptoms to ask about, signs to examine, vital signs). Do NOT include laboratory tests or imaging. '
          'Be specific to this complaint, age and sex. At most 12 items, most important first. Do not guess a final diagnosis for this patient. '
          'For each item give: the exact question to ask or the examination to do, the dangerous condition it points to, and the type (history or examination).')
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['red_flags'], 'properties': {'red_flags': {'type': 'array', 'maxItems': 12, 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['flag', 'type', 'ask_or_examine', 'points_to'],
    'properties': {'flag': {'type': 'string'}, 'type': {'type': 'string', 'enum': ['history', 'examination']},
                   'ask_or_examine': {'type': 'string'}, 'points_to': {'type': 'string'}}}}}}


def call(prompt):
    cli = shutil.which('claude')
    if not cli:
        raise RuntimeError('claude CLI not installed')
    cmd = [cli, '--print', '--output-format', 'json', '--model', MODEL, '--effort', EFFORT, '--system-prompt', SYSTEM,
           '--json-schema', json.dumps(SCHEMA, separators=(',', ':')), '--tools', '', '--no-chrome', '--no-session-persistence', '--safe-mode']
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as cwd:  # empty cwd: no project memory or instructions can leak in
        done = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=900, check=False, cwd=cwd)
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
    flags = out['red_flags']
    assert isinstance(flags, list) and flags and all(isinstance(f, dict) and {'flag', 'type', 'ask_or_examine', 'points_to'} <= set(f) for f in flags)
    u = env.get('usage') or {}
    return flags, {'models_reported': reported, 'latency_s': round(time.monotonic() - t0, 1), 'input_tokens': u.get('input_tokens'),
                   'cache_tokens': int(u.get('cache_read_input_tokens', 0) or 0) + int(u.get('cache_creation_input_tokens', 0) or 0),
                   'output_tokens': u.get('output_tokens'), 'api_equivalent_cost_usd': env.get('total_cost_usd')}


def one(case, force):
    d = ROOT / 'cases_g1' / case
    out = d / 'red_flags.json'
    if out.exists() and not force:
        return case, 'skipped (exists)', None
    ini = json.loads((d / 'patient.json').read_text())['initial']
    complaint = ini['chief_complaint']
    flags, usage = call(PROMPT.format(complaint=complaint, age=ini['age_years'], sex=ini['sex_recorded']))
    out.write_text(json.dumps({
        'schema_version': '1.0.0', 'case_id': case, 'basis': 'presenting complaint only (age, sex, chief complaint); no diagnosis, no history facts, no article',
        'complaint': complaint, 'age_years': ini['age_years'], 'sex': ini['sex_recorded'],
        'model': MODEL, 'effort': EFFORT, 'generated': datetime.date.today().isoformat(), 'transport': 'claude_code_subscription_cli',
        'status': 'pending_clinician_review', 'note': "Written from the model's general medical knowledge, not from the source article. Clinical red flags only (history and examination).",
        'red_flags': flags}, ensure_ascii=False, indent=1) + '\n')
    return case, f'ok, {len(flags)} red flags', usage


def write_report():
    files = sorted((ROOT / 'cases_g1').glob('g1_*/red_flags.json'))
    usage = json.loads((ROOT / 'reports' / 'g1_red_flags_opus_usage.json').read_text())
    cost = sum(v.get('api_equivalent_cost_usd') or 0 for v in usage.values())
    out = ['# G1: red flags clínicas por queixa (gabarito escrito pelo Claude Opus 5.5)', '',
           'Gerado por `scripts/g1_red_flags_opus.py` em ' + datetime.date.today().isoformat() + '. Modelo `claude-opus-5-5`, esforço high, pela assinatura (CLI), sem custo no OpenRouter; custo equivalente de API US$ ' + f'{cost:.2f}'.replace('.', ',') + ' em ' + str(len(usage)) + ' chamadas.',
           '', '**O que é.** Para cada caso G1, o Opus recebeu só idade, sexo e a queixa do paciente (sem diagnóstico, sem história, sem artigo) e listou as red flags **clínicas** (história e exame físico, sem exames complementares), no máximo 12, com a pergunta ou manobra e a condição perigosa a que cada uma aponta. Serve de gabarito para a parte do atendimento que os artigos-fonte (revisões de tratamento) não cobrem.',
           '', '**Limites.** Vem do conhecimento geral do modelo, não do artigo; revisão médica pendente. Todas as listas bateram no teto de 12, então podem estar cortadas. O Opus não seguiu à risca a regra de não citar exame em 1 item (g1_016, proteinúria na urina) e citou medidas à beira do leito em 2 (g1_008, pico de fluxo; g1_018, saturação); o arquivo guarda o texto como veio. O médico simulado nunca vê estes arquivos (o runner não os lê).', '']
    for f in files:
        d = json.loads(f.read_text())
        out += [f"## {d['case_id']} · {d['complaint']}", f"({d['age_years']} anos, {d['sex']})", '']
        for typ, lab in (('history', 'História'), ('examination', 'Exame físico')):
            rows = [x for x in d['red_flags'] if x['type'] == typ]
            if rows:
                out += [f'**{lab}**']
                out += [f"- {x['flag']}. Perguntar/examinar: {x['ask_or_examine']} Aponta para: {x['points_to']}" for x in rows]
                out.append('')
    (ROOT / 'reports' / 'g1_red_flags_opus.md').write_text('\n'.join(out) + '\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cases', nargs='*', default=[])
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--report', action='store_true', help='only rewrite reports/g1_red_flags_opus.md from the saved files')
    a = ap.parse_args()
    if a.report:
        write_report()
        return
    cases = sorted(p.name for p in (ROOT / 'cases_g1').glob('g1_*')) if a.all else a.cases
    usage_path = ROOT / 'reports' / 'g1_red_flags_opus_usage.json'
    usage = json.loads(usage_path.read_text()) if usage_path.exists() else {}
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(one, c, a.force): c for c in cases}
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
