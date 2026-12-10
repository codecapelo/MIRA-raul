"""Grade 1 to 5 the DOCTOR's diagnosis (the proposal committed by the doctor model before any reviewer), with the same rubric, judges and code as scripts/likert_run.py (src/mira_v6/judge_likert.py).

  python3 scripts/likert_proposals.py --out <private>/likert_doctor.json --key-file <openrouter key> --base <data worktree>

Doctors: Qwen4-35B-A3B (own consultation, first execution of each case) and GLM 5.3 Flash (the frozen doctor behind the reviewer arms; only the 8 cases it ran).
Judges: Gemini 3.1 Pro through OpenRouter for every proposal (a family that wrote none of the texts) plus Claude Sonnet 5.5 high by subscription (neither doctor is a Claude model, so `openai` in likert_run's convention).
The judges see only the reference and the proposal, never the conversation. A doctor that never committed a diagnosis (empty proposal snapshot) is not sent to the judges: it is recorded as `sem_proposta`, score 1 by the definition of the scale ("no diagnosis committed").
OpenRouter cost of the first judge is outside the arm ledger: reconcile it with the account delta. Reads closed-case text in memory; `--out` must stay outside Git.
"""
import argparse, json, sys
from pathlib import Path
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'src'))
from mira_v6 import judge_likert as jl

CASES = ['case_001', 'case_002', 'case_003', 'case_004', 'case_005', 'case_009', 'case_010', 'case_011', 'case_017', 'case_018']
DOCTORS = {'qwen35_doctor': ['runs/v5/v6_qwen35/qwen35_q35both_v62fix3q35/run1/logs/raw/qwen__qwen4-35b-a3b/%s.jsonl'],
           # GLM 5.3 Flash of the earlier arm glm_both_q1 (8 cases, its own doctor encounters)
           'glm_doctor': ['runs/v5/v6_qwen/glm_both_q1/run1/logs/raw/z-ai__glm-5.3-flash/%s.jsonl'],
           # GLM 5.3 Flash doctor phase of THIS comparison (arm glm_glmboth, scripts/run_v63_glm.py): the frozen phase for 8 cases, the live GLM doctor for 009 and 010
           'glm_doctor_arm': ['runs/v5/v6_qwen35/glm_glmboth_v62fix3glm/run1/logs/raw/z-ai__glm-5.3-flash/%s.jsonl']}


def proposal(path):
    p = Path(path)
    if not p.exists():
        return None
    for l in p.read_text().splitlines():
        if '"proposal_snapshot"' in l:
            return (json.loads(l).get('diagnosis') or '').strip()
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--key-file', type=Path, required=True)
    ap.add_argument('--primary', default='google/gemini-3.1-pro-preview')
    a = ap.parse_args()
    c1 = jl.openrouter(a.primary, a.key_file)
    c2 = jl.claude_cli('claude-sonnet-5-5', 'high')
    out = json.loads(a.out.read_text()) if a.out.exists() else {}
    for name, tpl in DOCTORS.items():
        for case in CASES:
            key = f'{name}|{case}'
            if key in out:
                continue
            dx = next((d for d in (proposal(a.base / (t % case)) for t in tpl) if d is not None), None)
            if dx is None:
                continue
            ref = json.loads((a.base / 'runs/v5/v6/cases_v6' / case / 'reference.json').read_text())['correct_diagnosis']
            row = {'arm': name, 'case': case}
            if not dx:
                row.update(sem_proposta=True, primary={'score': 1, 'correct': False, 'justification': 'No diagnosis committed (scale definition); not sent to the judges.'}, second={'score': 1, 'correct': False, 'justification': 'No diagnosis committed (scale definition); not sent to the judges.'})
            else:
                try:
                    row['primary'] = jl.judge(c1, ref, dx)
                except Exception as exc:
                    row['primary'] = None
                    row['primary_error'] = type(exc).__name__ + ': ' + str(exc)[:120]
                row['primary_model'] = a.primary
                try:
                    row['second'] = jl.judge(c2, ref, dx)
                except Exception as exc:
                    row['second'] = None
                    row['second_error'] = type(exc).__name__
                row['second_model'] = 'claude-sonnet-5-5'
            out[key] = row
            a.out.write_text(json.dumps(out, ensure_ascii=False, indent=1))
            print(key, (row['primary'] or {}).get('score'), (row['second'] or {}).get('score'), 'sem proposta' if dx == '' else '', flush=True)
    print(len(out), 'graded')


if __name__ == '__main__':
    main()
