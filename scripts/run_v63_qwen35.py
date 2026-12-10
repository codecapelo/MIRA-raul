"""Qwen4-35B-A3B as doctor AND as the only reviewer (both reviewer slots) in the v6.3 condition, on the hard cases.

  python3 scripts/run_v63_qwen35.py --base <data worktree> --cases case_003 case_005 --cap 1.40            # dry run: nothing is sent
  python3 scripts/run_v63_qwen35.py --base <data worktree> --cases case_003 case_005 --cap 1.40 --execute

Same as v6.3 (desk v6.2 + reviewer fix3 + final-stage rule, Sonnet 5.5 patient by subscription, strict associator, binary Gemini judge, same prompts) with two differences:
(1) the doctor is NOT a frozen GLM phase: Qwen4-35B-A3B plays the live encounter (OpenRouter, Alibaba pinned without fallback, reasoning effort xhigh, 32768 tokens, thinking-mode sampling of the model card
    temperature 1.0 / top_p 0.95 / top_k 20, the profile of the G1 arm in scripts/run_g1.py);
(2) both reviewer stages ("first" and "final") are the same model, with the same effort/tokens/sampling; no Claude or Codex reviewer.
Own ledger <base>/runs/v5/v6_qwen35/budget.sqlite (cap passed with --cap, user-authorized USD 1.40 on 04-12-2026). Traces under runs/v5 (Git-ignored); closed-case content never reaches the terminal.
One execution per case; terminal encounters are skipped; no automatic retries. The frozen v5/v6.3 files are not edited: this wrapper overrides module attributes at run time and re-compiles q.main with a different ledger folder.
"""
import argparse,inspect,json,sys,textwrap
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parent/'src')]
import run_v6 as r6
import run_v6_doctor as d6
import run_v6_qwen as q
import run_g1 as g1

M='qwen/qwen4-35b-a3b';MODEL_DIR='qwen__qwen4-35b-a3b';PROFILE=g1.DOCTOR_PROFILES[M];KEY='qwen35';SLOT='q35both';FOLDER='runs/v5/v6_qwen35'
PRESET={'desk':'v62','reviewer_fix':'v3','suffix':'v62fix3q35'}

def install(base):
    sys.path[:0]=[str(base/'scripts'),str(base/'src')]
    import run_v5 as v5
    r6.DOCTORS[KEY]=M;d6.ROUTES[M]={'provider':'alibaba','provider_name':'Alibaba','usd_per_million':PROFILE['route']['usd_per_million'],'note':PROFILE['route']['note']}
    orig_route=d6.route_config;d6.route_config=lambda model:dict(PROFILE['route']) if model==M else orig_route(model)
    q.SLOTS[SLOT]={'first':M,'final':M};q.REVIEW_MODELS.add(M);q.REASONING.clear();q.REASONING.update({'effort':PROFILE['effort']});q.MAX_TOKENS=PROFILE['max_tokens']
    v5.ROLE_POLICY['doctor']={'max_tokens':PROFILE['max_tokens'],'reasoning':{'effort':PROFILE['effort']}}
    orig=v5.V5Client.call
    def sampled(self,model,messages,log,role,params=None,**kw):
        if model==M and (role=='doctor' or role.startswith('fast_review')):params={**(params or {}),**PROFILE['sampling']}
        return orig(self,model,messages,log,role,params,**kw)
    v5.V5Client.call=sampled
    src=textwrap.dedent(inspect.getsource(q.main));assert "runs/v5/v6_qwen'" in src
    ns={};exec(compile(src.replace("runs/v5/v6_qwen'","%s'"%FOLDER),'run_v6_qwen_main_own_ledger','exec'),q.__dict__,ns);q.main=ns['main']

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__.split('\n')[0]);ap.add_argument('--base',type=Path,required=True);ap.add_argument('--cases',nargs='+',required=True)
    ap.add_argument('--cap',default='1.40');ap.add_argument('--execute',action='store_true')
    ap.add_argument('--rep',type=int,default=1,help='N>1 = independent repetition (own variant and traces): the doctor phase of the FIRST execution of each case is copied (src/mira_v6/frozen_doctor.py, replayed without new spend) and only the reviewer stages run live again. Used for encounters that ended in a reviewer validation failure.');a=ap.parse_args(argv)
    base=a.base.resolve();install(base)
    suffix=PRESET['suffix']+('' if a.rep==1 else f'r{a.rep}')
    if a.rep>1 and a.execute:
        from mira_v6 import frozen_doctor as fd
        parent=base/FOLDER;rel='run1/logs/raw/'+MODEL_DIR
        for case in a.cases:
            src=parent/f"{KEY}_{SLOT}_{PRESET['suffix']}"/rel/f'{case}.jsonl';dst=parent/f'{KEY}_{SLOT}_{suffix}'/rel/f'{case}.jsonl'
            if dst.exists() and dst.stat().st_size:continue
            print(json.dumps({'seeded':fd.seed(src,dst)|{'case':case}}),flush=True)
    args=['--base',str(base),'--slot',SLOT,'--doctor',KEY,'--desk',PRESET['desk'],'--reviewer-fix',PRESET['reviewer_fix'],'--suffix',suffix,'--cap',str(a.cap),'--cases',*a.cases,'--allow-commit-transition']
    if a.execute:args.append('--execute')
    q.main_with(args)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(json.dumps({'execution_failed':type(exc).__name__,'detail':str(exc)[:160],'requests_not_retried':True}),flush=True);raise SystemExit(1) from None
