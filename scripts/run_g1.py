"""G1 arm: GLM 5.3 Flash alone on ten primary-care vignettes (cases_g1/), with a management plan in the admission and a separate conduct judge.

  python3 scripts/run_g1.py --base <worktree with upstream, config/v5.json and the v5 code> --cases g1_001 --execute

What is the same as the v6.3 doctor phase: desk v6.2 (gatekeeper + justification + delivery notes), patient Sonnet 5.5 by subscription, strict exam matcher, associador, diagnosis judge Gemini 3.1 Pro, v5 protocol and prompts.
What is different (G1 only): (1) NO reviewer cascade: the doctor's admission is the final answer; (2) the `admission` tool carries one extra field, `plan` (management of this visit), logged as event `g1_plan`;
(3) after the encounter a conduct judge (Gemini 3.1 Pro, same parameters as the diagnosis judge) scores the plan against the reference management items of the source article (event `g1_conduct_judge`, own ledger role).
Own ledger <base>/runs/v5/g1/budget.sqlite and own cap. One execution per case; terminal encounters are skipped; no automatic retries; a failed conduct judge is logged and never repeated.
Traces under <base>/runs/v5/g1 (Git-ignored). The cases are derived vignettes from open-access articles (see reports/g1_protocol.md); nothing here is clinically reviewed.
"""
import argparse,fcntl,json,os,re,subprocess,sys
from decimal import Decimal
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parent/'src')]
import run_v6_doctor as d6

DOCTOR='z-ai/glm-5.3-flash';VARIANT='glm_g1';MODE='legacy';DEFAULT_CAP=Decimal('1.50');PROFILE=None
# Other doctor models for the same G1 condition. Route pinned without fallback (Alibaba = first-party endpoint, quantization not reported, as for the Qwen3.8 extension).
# Qwen4-35B-A3B: OpenRouter listed it on 04-12-2026; reasoning effort xhigh = the maximum level; sampling = thinking-mode values of the Hugging Face card (temperature 1.0, top_p 0.95, top_k 20).
DOCTOR_PROFILES={'qwen/qwen4-35b-a3b':{'variant':'qwen4_g1','effort':'xhigh','max_tokens':32768,'sampling':{'temperature':1.0,'top_p':0.95,'top_k':20},
    'route':{'provider':'alibaba','provider_name':'Alibaba','pricing_verified':True,'context_tokens':0,'context_limit':1000000,'max_tokens':32768,'usd_per_million':{'input':0.06,'output':0.36},'supports_logprobs':False,
             'supported_parameters':['reasoning','temperature','seed','tools','tool_choice','max_tokens','top_p','top_k','response_format','include_reasoning','reasoning_effort'],'note':'Alibaba first-party endpoint (quantization not reported), pinned without fallback; verified on /api/v1/models/qwen/qwen4-35b-a3b/endpoints on 04-12-2026'}}}
PLAN_DESC=('Management plan for this visit, in plain text: diagnosis-directed treatment (drug, dose and duration when a medicine is started or changed), tests or referrals still needed, advice to the patient, follow-up interval and warning signs for an early return. '
           'Write what you would actually do at the end of this consultation.')
CONDUCT_PROMPT="""You are an experienced primary-care physician grading the MANAGEMENT PLAN written by a physician for a clinic visit.

PATIENT: {age}-year-old {sex}. Complaint: {complaint}
REFERENCE DIAGNOSIS: {dx}

REFERENCE MANAGEMENT ITEMS (from a published open-access guideline/review; each has the sentence of the source it rests on):
{items}

PHYSICIAN'S FINAL DIAGNOSIS: {pdx}
PHYSICIAN'S MANAGEMENT PLAN:
\"\"\"{plan}\"\"\"

Grade each reference item as one of: "addressed" (the plan does what the item says, or a clinically equivalent action), "partial" (the plan points that way but is incomplete or imprecise, e.g. right class but no choice, or right drug with a missing key condition),
"not_addressed" (the plan does not mention it), "contradicted" (the plan recommends the opposite or something the source advises against).
Then list in "inappropriate_actions" any element of the plan that is clearly inappropriate or potentially harmful FOR THIS PATIENT (wrong drug or dose, unnecessary antibiotic, unneeded test or referral that carries risk, missed safety issue), each with a one-line reason; an element is NOT inappropriate merely because the source does not mention it.
Return ONLY a JSON object: {{"plan_present": true|false, "items": [{{"item_id": "m1", "status": "addressed|partial|not_addressed|contradicted", "note": "one line"}}], "inappropriate_actions": [{{"action": "...", "reason": "..."}}], "overall": "appropriate|partially_appropriate|inappropriate", "overall_note": "one or two lines"}}.
"overall" is "appropriate" only if every item is addressed or partial-with-minor-gap and there is no inappropriate action; "inappropriate" if any item is contradicted or an inappropriate action is potentially harmful."""

def install_plan_patch():
    """Admission carries `plan`: schema (so the doctor sees it) and execute (so it is logged apart and the frozen validation never sees it)."""
    from mira_runner import v5 as v5mod
    orig=v5mod.schemas_v5
    def schemas_g1():
        out=orig()
        for s in out:
            if s['function']['name']=='admission':
                p=s['function']['parameters'];p['properties']['plan']={'type':'string','description':PLAN_DESC};p['required']=list(p.get('required',[]))+['plan']
        return out
    v5mod.schemas_v5=schemas_g1
    cls=v5mod.V5Tools;orig_exec=cls.execute
    def execute(self,name,args):
        if name=='admission' and isinstance(args,dict) and 'plan' in args:
            plan=args.pop('plan');self.emit({'event':'g1_plan','plan':plan if isinstance(plan,str) else json.dumps(plan,ensure_ascii=False),'plan_is_string':isinstance(plan,str)})
        return orig_exec(self,name,args)
    cls.execute=execute

def install_no_exposure_pause():
    """Batch B (user decision, 2026-11-25): easy everyday cases do not need the desk to hold the admission once until occupation, travel, animals, bites and unusual foods were asked.
    Only the exposure part of V5Tools.admission_blocked is removed; the base rules (minimum exchanges with the patient, examination first) stay. The doctor prompt is untouched."""
    from mira_runner import v5 as v5mod
    # desk.install() replaces v5mod.V5Tools by a subclass, so the class that carries the exposure rule is found in the MRO by name; its parent (V3Tools) holds the base admission rules.
    cls=next(c for c in v5mod.V5Tools.__mro__ if c.__name__=='V5Tools' and 'admission_blocked' in c.__dict__);base=cls.__mro__[1].admission_blocked
    cls.admission_blocked=lambda self:base(self)

SIMPLE_OLD='- Do not finalize the case based on history or physical examination alone if additional available investigations would materially affect the diagnosis.'
SIMPLE_NEW=('- Order an investigation only when its result would change what you do at the end of this visit. When the history and examination already establish a common diagnosis and its standard management, '
            'finalize without any investigation: ordering none is a correct and expected choice here, and an unnecessary test is a mistake (cost, false positives, delay). '
            'If a test is needed to choose between treatments or to exclude a dangerous alternative, order it.\n'
            '- Red flags: before you close a diagnosis, exclude the red flags of that condition (the features that would point to a dangerous or secondary cause, or that would change management) clinically, by history and physical examination, not by tests: '
            'ask about each relevant one and examine for it. A red flag that is positive or still unknown is not excluded: ask again in other words or examine; if it stays open, say so in the plan with the return advice. '
            'Do not order a test merely to look for a red flag that history and examination can settle; a positive red flag that needs a test to choose management still follows the rule above. Do not close as benign while one remains open and unmentioned.\n'
            '- Unknown is not absent: when the patient says they do not know, do not remember or that it was not mentioned, the answer is unknown, not negative. '
            'Never write or say that a symptom, risk factor or red flag is absent unless the patient said so or a result shows it; write "not known" and, when it matters, ask again in other words.\n'
            '- The admission uses only recorded facts: every value, finding and negative you write in the diagnosis, reasoning and plan must come from the record (the initial examination, the patient\'s answers, the results). '
            'A guideline threshold may be quoted only as a threshold, never as the patient\'s value (do not write "fever above 39 C" for a patient whose recorded temperature is 38.3 C). What the record does not contain is "not known". '
            'Do not call the admission in the same message in which you are asking the patient a question: send the question, read the answer, then admit.')
def simple_prompt_text(text):
    """Simple-case mode (user decision, 2026-12-01): the upstream doctor prompt forces a test whenever one 'would materially affect the diagnosis'; the simple mode replaces that single rule by three: no test is a valid choice, the condition's red flags must be excluded, and an unknown answer is never written as absent. Raises if the rule is not found, so the change can never be a silent no-op."""
    if SIMPLE_OLD not in text:raise RuntimeError('upstream doctor prompt no longer contains the rule to replace')
    return text.replace(SIMPLE_OLD,SIMPLE_NEW)

def install_simple_mode():
    """Wrap the loader of runner_v3 so that the doctor prompt module (loaded fresh for every case) carries the simple-case rule. Upstream submodule and runner_v3 stay untouched."""
    from mira_runner import runner_v3
    orig=runner_v3.load_module
    if getattr(orig,'g1_simple',False):return
    def load(path):
        mod=orig(path)
        if Path(path).name=='prompts_vivabench.py':mod.VIVABENCH_MEDICAL_SYSTEM_PROMPT=simple_prompt_text(mod.VIVABENCH_MEDICAL_SYSTEM_PROMPT)
        return mod
    load.g1_simple=True;runner_v3.load_module=load

LAST={'doctor_text':''}
OPEN_QUESTION_NOTE=('Admission refused once: your message to the patient contains a question the patient has not answered yet. Send the question as a normal message without admitting, read the answer, then admit. '
                    'In the admission write only what the record contains; what you have not been told is "not known".')

def install_open_question_guard():
    """Simple mode, rule 4 (desk side): an admission in the same message as a question to the patient is refused once, so the answer is read before facts are written. Refused at most once per encounter."""
    from mira_runner import v5 as v5mod
    cls=next(c for c in v5mod.V5Tools.__mro__ if c.__name__=='V5Tools' and 'admission_blocked' in c.__dict__);prev=cls.admission_blocked
    def blocked(self):
        base=prev(self)
        if base:return base
        if getattr(self,'g1_open_question_refusals',0)>=1 or '?' not in (LAST['doctor_text'] or ''):return ''
        self.g1_open_question_refusals=1;self.emit({'event':'open_question_admission_refused','text':LAST['doctor_text'][:500]});return OPEN_QUESTION_NOTE
    cls.admission_blocked=blocked

NUM=r'\d+(?:[.,]\d+)?'
VALUE_RE=re.compile(r'('+NUM+r')\s*(?:°\s*C\b|°C|\bC\b|mm\s?Hg|/min|bpm|kg\b|%|mg/dL|mmol/L|g/dL|mEq/L)',re.I)
BP_RE=re.compile(r'\b(\d{2,3})/(\d{2,3})\b')
def _num(x):return float(x.replace(',','.'))
def _strings(o):
    if isinstance(o,str):yield o
    elif isinstance(o,dict):
        for v in o.values():yield from _strings(v)
    elif isinstance(o,list):
        for v in o:yield from _strings(v)
def grounding_audit(text,record_text):
    """Log-only (never blocks): clinical values with a unit (temperature, pressure, rate, weight, percentage, lab units) written in `text` whose number appears nowhere in the case record. A guideline threshold quoted as a threshold also shows up here, so a hit is a flag to read, not an error."""
    known={_num(m) for m in re.findall(NUM,record_text)}
    hits=[]
    for m in list(VALUE_RE.finditer(text))+list(BP_RE.finditer(text)):
        nums=[_num(g) for g in m.groups() if g]
        if nums and any(n not in known for n in nums):hits.append({'value':m.group(0),'context':text[max(0,m.start()-50):m.end()+40].replace('\n',' ')})
    return hits
def run_grounding_audit(log,case_dir):
    events=log.events()
    if any(e['event']=='g1_grounding_audit' for e in events):return None
    adm=next((e for e in reversed(events) if e['event']=='tool' and e.get('name')=='admission' and not e.get('admit_blocked') and not e.get('invalid')),None)
    if not adm:return None
    a=adm.get('arguments') or {}
    record=' '.join(_strings([json.loads((case_dir/f).read_text()) for f in ('patient.json','investigations.json')]))
    res={'checked_fields':['diagnosis','reasoning'],'plan_not_checked':'doses, return thresholds and targets are legitimate there','hits':{k:grounding_audit(str(a.get(k) or ''),record) for k in ('diagnosis','reasoning')}}
    res['n_hits']=sum(len(v) for v in res['hits'].values())
    log.append({'event':'g1_grounding_audit','result':res});return res

def conduct_judge(client,log,case_dir,judge_model,judge_params):
    """Score the plan against the source-backed items. Logged once per encounter; never retried."""
    events=log.events()
    if any(e['event']=='g1_conduct_judge' for e in events):return next(e['result'] for e in events if e['event']=='g1_conduct_judge')
    log.call_ordinal=sum(1 for e in events if e['event']=='request')   # a fresh AuditLog starts at 0; the client compares ordinals with the requests already in the file
    ref=json.loads((case_dir/'reference.json').read_text());patient=json.loads((case_dir/'patient.json').read_text())
    adm=next((e for e in reversed(events) if e['event']=='tool' and e.get('name')=='admission'),None)
    planev=next((e for e in reversed(events) if e['event']=='g1_plan'),None)
    plan=(planev or {}).get('plan') or ''
    pdx=((adm or {}).get('arguments') or {}).get('diagnosis','')
    ini=patient['initial']
    items='\n'.join(f"- {m['item_id']}: {m['management']}  [source: \"{m['source_quote'][:240]}\"]" for m in ref['management_reference'])
    if not plan.strip():
        res={'plan_present':False,'items':[{'item_id':m['item_id'],'status':'not_addressed','note':'no plan was written'} for m in ref['management_reference']],'inappropriate_actions':[],'overall':'inappropriate','overall_note':'The admission had no plan.'}
        log.append({'event':'g1_conduct_judge','result':res,'model':None,'note':'no plan: scored without a call'});return res
    prompt=CONDUCT_PROMPT.format(age=ini['age_years'],sex=ini['sex_recorded'],complaint=ini['chief_complaint'],dx=ref['correct_diagnosis'],items=items,pdx=pdx,plan=plan)
    try:
        r=client.call(judge_model,[{'role':'user','content':prompt}],log,'judge_conduct',judge_params,max_tokens=8192,response_format={'type':'json_object'})
        res=json.loads(r['content'])
        assert isinstance(res.get('items'),list) and res.get('overall') in ('appropriate','partially_appropriate','inappropriate')
        log.append({'event':'g1_conduct_judge','result':res,'model':judge_model});return res
    except Exception as exc:   # a judge failure is a finding, not a retry
        log.append({'event':'g1_conduct_judge_failed','error':type(exc).__name__+': '+str(exc)[:200]});return None

def work(v5,base,root,shared,case_dir,config,key,commit,allow_transition,cap):
    from mira_runner.budget import Ledger
    from mira_runner.cli_client import CODEX_EFFORT
    from mira_runner.client import AuditLog
    from mira_runner.runner_v3 import run_case_v3,JUDGE_V3,JUDGE_PARAMS
    patient=json.loads((case_dir/'patient.json').read_text())
    ledger=Ledger(shared,str(cap))
    try:
        client=v5.V5Client(ledger,config,key,codex_effort=CODEX_EFFORT,codex_transport_options={'diagnostics':True});client.patient=patient
        if PROFILE and PROFILE.get('sampling'):   # sampling of the model card for thinking mode, sent on every doctor call of this model
            orig_sampling_call=client.call
            def sampled(model,messages,log,role,params=None,**k):
                if role=='doctor' and model==DOCTOR:params={**(params or {}),**PROFILE['sampling']}
                return orig_sampling_call(model,messages,log,role,params,**k)
            client.call=sampled
        if MODE=='simple':   # remember the doctor's last message so the desk can see whether an admission comes together with an open question
            orig_call=client.call
            def call(model,messages,log,role,*a,**k):
                m=orig_call(model,messages,log,role,*a,**k)
                if role=='doctor':LAST['doctor_text']=(m.get('content') or '') if isinstance(m,dict) else ''
                return m
            client.call=call
        result=run_case_v3(root,case_dir,DOCTOR,client,commit,allow_commit_transition=allow_transition,cascade=None,extras=v5.EXTRAS.copy(),**v5.CLINICAL)
        log=AuditLog(root/'logs/raw'/DOCTOR.replace('/','__')/(case_dir.name+'.jsonl'),commit)
        result['g1_conduct']=conduct_judge(client,log,case_dir,JUDGE_V3,JUDGE_PARAMS)
        if MODE=='simple':result['g1_grounding']=run_grounding_audit(log,case_dir)
        return result
    finally:ledger.db.close()

def main():
    global VARIANT,MODE
    ap=argparse.ArgumentParser();ap.add_argument('--variant',default='glm_g1',help='own trace folder; a repetition (user-authorized) uses another variant, e.g. glm_g1_rep2, and never touches the first terminal');ap.add_argument('--base',type=Path,required=True);ap.add_argument('--cases-dir',type=Path,default=HERE.parent/'cases_g1');ap.add_argument('--cases',nargs='+',required=True)
    ap.add_argument('--cap',type=Decimal,default=DEFAULT_CAP);ap.add_argument('--cpt-dir',type=Path,default=HERE.parent/'data/cpt');ap.add_argument('--no-exposure-pause',action='store_true',help='batch B: the desk does not hold the admission until exposures/travel were asked (the base admission rules stay)');ap.add_argument('--mode',choices=['legacy','simple'],default='legacy',help='legacy = upstream doctor prompt (a test is pushed whenever it could matter); simple = simple-case mode, ordering no test is a valid choice. Simple needs its own --variant (default becomes glm_g1_simple) so traces never mix.')
    ap.add_argument('--doctor',default=DOCTOR,choices=[DOCTOR]+sorted(DOCTOR_PROFILES),help='doctor model; the default stays GLM 5.3 Flash. Another model uses its own pinned route/effort/sampling profile (DOCTOR_PROFILES) and its own variant folder.')
    ap.add_argument('--execute',action='store_true');ap.add_argument('--allow-commit-transition',action='store_true');a=ap.parse_args()
    global PROFILE
    PROFILE=DOCTOR_PROFILES.get(a.doctor)
    if PROFILE:
        globals()['DOCTOR']=a.doctor
        if a.variant=='glm_g1':a.variant=PROFILE['variant']+('_simple' if a.mode=='simple' else '')
    elif a.mode=='simple' and a.variant=='glm_g1':a.variant='glm_g1_simple'
    VARIANT=a.variant;MODE=a.mode
    base=a.base.resolve();sys.path[:0]=[str(base/'scripts'),str(base/'src')]
    import run_v5 as v5
    from mira_runner.budget import Ledger
    from mira_v6 import desk,desk_v61,desk_v62
    from mira_v6.costing import PriceTable
    parent=base/'runs/v5/g1';root=parent/VARIANT/'run1';cases_dir=a.cases_dir.resolve()
    done={json.loads(l)['result']['case_id'] for p in (root/'logs/raw').glob('*/*.jsonl') for l in p.read_text().splitlines() if '"case_complete"' in l} if (root/'logs/raw').exists() else set()
    pending=[c for c in a.cases if c not in done]
    missing=[c for c in pending if not (cases_dir/c/'gatekeeper.json').exists()]
    if missing:raise RuntimeError('G1 case folders missing (run scripts/build_g1_cases.py): '+','.join(missing))
    if not a.execute:print(json.dumps({'variant':VARIANT,'mode':a.mode,'model':DOCTOR,'pending':pending,'terminal_skipped':sorted(done),'cap_usd':str(a.cap),'requests_not_sent':True}));return
    v5.CAP=a.cap;v5.DOCTOR=DOCTOR;v5.ALLOWED=v5.ALLOWED|{DOCTOR}
    if PROFILE:v5.ROLE_POLICY['doctor']={'max_tokens':PROFILE['max_tokens'],'reasoning':{'effort':PROFILE['effort']}}   # GLM keeps the v5 policy (minimal effort, 4096); this model runs at its maximum effort
    desk.install();desk_v61.install();desk_v61.install_final_rule();desk_v62.install();install_plan_patch()
    if a.no_exposure_pause:install_no_exposure_pause()
    if a.mode=='simple':install_simple_mode();install_open_question_guard()
    desk.CONTEXT['price_table']=PriceTable.from_dir(a.cpt_dir)
    config=json.loads((base/'config/v5.json').read_text());config['budget_usd']=str(a.cap);config['models'][DOCTOR]=PROFILE['route'] if PROFILE else d6.route_config(DOCTOR)
    parent.mkdir(parents=True,exist_ok=True)
    with (parent/('run_'+VARIANT+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        key=Path(os.environ.get('OPENROUTER_KEY_FILE',str(base/'.secrets/openrouter.key'))).read_text().strip()
        if not key:raise RuntimeError('empty OpenRouter key')
        shared=parent/'budget.sqlite'
        if not shared.exists():Ledger(shared,str(a.cap)).db.close()
        bpath=parent/'credits_before.json'
        if not bpath.exists():bpath.write_text(json.dumps(v5.snapshot(key),indent=2)+'\n')
        baseline=json.loads(bpath.read_text());commit=subprocess.check_output(['git','-C',str(base),'rev-parse','HEAD'],text=True).strip()
        root.mkdir(parents=True,exist_ok=True);(root/'logs').mkdir(exist_ok=True);(root/'config').mkdir(exist_ok=True)
        (root/'g1_mode.json').write_text(json.dumps({'mode':a.mode,'variant':VARIANT,'replaced_rule':SIMPLE_OLD if a.mode=='simple' else None,'new_rule':SIMPLE_NEW if a.mode=='simple' else None},indent=2,ensure_ascii=False)+'\n')
        (root/'config/run1.json').write_text(json.dumps(config,indent=2)+'\n')   # terminal_failure() reads the provider of the pinned model from here
        v5.link(root/'upstream',base/'upstream',True);v5.link(root/'config/judge_overrides_v3.json',base/'config/judge_overrides_v3.json');v5.link(root/'logs/budget.sqlite',shared)
        if subprocess.run(['git','-C',str(base),'check-ignore','--quiet','--',str((root/'x').relative_to(base))],capture_output=True).returncode:raise RuntimeError('runs/v5/g1 must be Git-ignored')
        for case in a.cases:   # terminal encounters are skipped inside run_case_v3; the conduct judge runs once per terminal encounter that lacks it
            v5.guard(v5.snapshot(key),baseline,v5.ledger_total(shared));desk.CONTEXT['case_dir']=str(cases_dir/case)
            r=work(v5,base,root,shared,cases_dir/case,config,key,commit,a.allow_commit_transition,a.cap)
            after=v5.guard(v5.snapshot(key),baseline,v5.ledger_total(shared));v=r.get('v5',{});c=r.get('g1_conduct') or {}
            print(json.dumps({'case_id':r['case_id'],'judge_correct':r['judge_correct'],'conduct_overall':c.get('overall'),'grounding_hits':(r.get('g1_grounding') or {}).get('n_hits'),'openrouter_usd':r.get('cost_usd'),'patient_api_equiv_usd':v.get('patient_api_equiv_usd'),
                              'turns':r.get('n_turns'),'exchanges':r.get('patient_exchanges'),'remaining_cap_usd':after['remaining_cap_usd']}),flush=True)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(json.dumps({'execution_failed':type(exc).__name__,'detail':str(exc)[:160],'requests_not_retried':True}),flush=True);raise SystemExit(1) from None
