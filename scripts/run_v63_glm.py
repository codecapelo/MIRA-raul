"""GLM 5.3 Flash as doctor AND as the only reviewer (both reviewer slots) in the v6.3 condition: the same-model counterpart of scripts/run_v63_qwen35.py, to compare with the Qwen4-35B-A3B arm.

  python3 scripts/run_v63_glm.py --base <data worktree> --cases case_009 --cap 1.40            # dry run: nothing is sent
  python3 scripts/run_v63_glm.py --base <data worktree> --cases case_009 --cap 1.40 --execute

v6.3 = desk v6.2 + reviewer fix3 + final-stage rule, Sonnet 5.5 patient (subscription), strict associator, binary Gemini judge, same prompts. The doctor is the frozen GLM 5.3 Flash phase of the case (the same doctor behind every other reviewer arm):
the doctor/associator/patient calls before the first reviewer input are copied from the source encounter and replayed from stored responses (no new spend, payload hash checked, src/mira_v6/frozen_doctor.py);
both reviewer stages are GLM 5.3 Flash live (OpenRouter, Z.AI fp8 route pinned without fallback, reasoning effort high, 16000 max tokens, provider default sampling), the same settings as the Qwen4 Max and Kimi arms.
Cases with a frozen doctor phase: the 8 cases of the frozen reviewer comparison (SOURCES of scripts/run_v63_reviewers.py). Cases 009 and 010 have none: there the GLM doctor plays the encounter LIVE (original doctor policy and provider-default sampling, as the frozen sources were produced), then the same GLM reviewers.
Own ledger <base>/runs/v5/v6_qwen35/budget.sqlite (cap passed with --cap). One execution per case; terminal encounters are skipped; no automatic retries; a reviewer call that fails validation is a failure of the arm. Traces under runs/v5 (Git-ignored).
The reviewer settings are applied only to roles `fast_review*`: the doctor policy of the frozen phase is untouched, otherwise the replay payload hash would not match.
"""
import argparse,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parent/'src')]
import run_v6 as r6
import run_v6_qwen as q
from run_v63_reviewers import SOURCES as FROZEN
from mira_v6 import frozen_doctor as fd

GLM='z-ai/glm-5.3-flash';MODEL_DIR='z-ai__glm-5.3-flash';SLOT='glmboth';FOLDER='runs/v5/v6_qwen35';KEY='glm'
PRESET={'desk':'v62','reviewer_fix':'v3','suffix':'v62fix3glm'}

def install(base):
    import inspect,textwrap
    sys.path[:0]=[str(base/'scripts'),str(base/'src')]
    import run_v5 as v5
    q.SLOTS[SLOT]={'first':GLM,'final':GLM};q.REVIEW_MODELS.add(GLM);q.REASONING.clear();q.REASONING.update({'effort':'high'});q.MAX_TOKENS=16000
    def patch_client(v5mod):
        orig=v5mod.V5Client.call
        def call(self,model,messages,log,role,params=None,**kwargs):
            review=model==GLM and role.startswith('fast_review')
            if review:params={**(params or {}),'reasoning':dict(q.REASONING)};kwargs={**kwargs,'max_tokens':q.MAX_TOKENS}
            msg=orig(self,model,messages,log,role,params,**kwargs)
            return {**msg,'content':q.unwrap_content(msg.get('content'))} if review else msg
        v5mod.V5Client.call=call
    q.patch_client=patch_client
    src=textwrap.dedent(inspect.getsource(q.main));assert "runs/v5/v6_qwen'" in src
    ns={};exec(compile(src.replace("runs/v5/v6_qwen'","%s'"%FOLDER),'run_v6_qwen_main_own_ledger','exec'),q.__dict__,ns);q.main=ns['main']

def source_of(base,case):
    """Frozen source encounter of the case, or None when the doctor must play live."""
    return base/'runs/v5/v6_qwen'/FROZEN[case]/'run1/logs/raw'/fd.DOCTOR_DIR/f'{case}.jsonl' if case in FROZEN else None

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__.split('\n')[0]);ap.add_argument('--base',type=Path,required=True);ap.add_argument('--cases',nargs='+',required=True)
    ap.add_argument('--cap',default='1.40');ap.add_argument('--execute',action='store_true');a=ap.parse_args(argv)
    base=a.base.resolve();install(base)
    variant=f"{KEY}_{SLOT}_{PRESET['suffix']}";parent=base/FOLDER
    plan=[(c,source_of(base,c),parent/variant/'run1/logs/raw'/fd.DOCTOR_DIR/f'{c}.jsonl') for c in a.cases]  # src None = live GLM doctor
    if not a.execute:
        rows=[]
        for case,src,dst in plan:
            if src is None:rows.append({'case':case,'doctor':'live GLM 5.3 Flash (no frozen phase)','target_exists':dst.exists()});continue
            try:_,info=fd.prefix_lines(src);rows.append({'case':case,'source':str(src.relative_to(base)),'target_exists':dst.exists(),**info})
            except Exception as exc:rows.append({'case':case,'source_error':type(exc).__name__+': '+str(exc)[:120]})
        print(json.dumps({'variant':variant,'reviewers':{'first':GLM,'final':GLM},'cases':rows,'requests_not_sent':True},indent=1));return
    for case,src,dst in plan:
        if src is None or (dst.exists() and dst.stat().st_size):continue
        print(json.dumps({'seeded':fd.seed(src,dst)|{'case':case}}),flush=True)
    q.main_with(['--base',str(base),'--slot',SLOT,'--doctor',KEY,'--desk',PRESET['desk'],'--reviewer-fix',PRESET['reviewer_fix'],'--suffix',PRESET['suffix'],'--cap',str(a.cap),'--cases',*a.cases,'--allow-commit-transition','--execute'])

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(json.dumps({'execution_failed':type(exc).__name__,'detail':str(exc)[:160],'requests_not_retried':True}),flush=True);raise SystemExit(1) from None
