"""Claude Opus 5.6 and Claude Sonnet 5.6 (effort high, Claude subscription) as reviewers of the v6.3 comparison, both reviewer slots, on the frozen doctor phases.

  python3 scripts/run_v63_claude56.py --base <data worktree> --arm opus56 --cases case_003 case_005 --cap 5.50 [--execute]

Same preset, frozen doctor phases and rules as scripts/run_v63_reviewers.py (that file, run_v6_qwen.py and the frozen manifest are untouched); it only registers the two arms,
as scripts/run_v63_sonnet.py did for Sonnet 5.5. Variants: glm_opus56_v62fix3iso and glm_sonnet56_v62fix3iso.

Same ledger and cap as the other v6.3 reviewers, but the account check counts from a baseline of its own (<base>/runs/v5/v6_qwen/credits_before_claude56.json, written at the first --execute; the historical credits_before.json is not touched),
because other arms billed to other ledgers since then. Authorized by the user on 26-12-2026, with USD 0.28 as the limit for both arms together. Run one arm at a time: the check refuses while another call is unsettled.
"""
import json,sys
from decimal import Decimal
from pathlib import Path
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parent/'src')]
import run_v63_reviewers as m
import run_v6_qwen as q
NEW={'opus56':'claude-opus-5-6','sonnet56':'claude-sonnet-5-6'}
for arm,model in NEW.items():
    q.SLOTS[arm]={'first':model,'final':model}
    m.ARMS[arm]=model+' (Claude subscription, effort high), both reviewer slots'
LIMIT=Decimal('0.28')

def install_guard(argv):
    """Replace v5.guard (the module q.main imports) with the same checks counted from the new baseline."""
    base=Path(argv[argv.index('--base')+1]).resolve();sys.path[:0]=[str(base/'scripts'),str(base/'src')]
    import run_v5 as v5
    path=base/'runs/v5/v6_qwen/credits_before_claude56.json'
    def guard(snap,_historical,total):
        if not path.exists():path.write_text(json.dumps({**snap,'ledger_usd':str(total)},indent=2)+'\n')
        start=json.loads(path.read_text())
        usage,credit=Decimal(snap['total_usage']),Decimal(snap['total_credits'])
        account,ledger=usage-Decimal(start['total_usage']),total-Decimal(start['ledger_usd']);spent=max(account,ledger)
        if account>ledger+Decimal('0.02'):raise RuntimeError('Account spent more than this arm recorded: no new requests')
        if total>=v5.CAP:raise RuntimeError('ledger cap reached')
        if spent>=LIMIT:raise RuntimeError('USD 0.28 limit of the Claude 5.6 arms reached')
        if credit-usage<Decimal('0.02'):raise RuntimeError('Account credit almost exhausted')
        return {'account_delta_usd':str(account),'ledger_usd':str(total),'remaining_cap_usd':str(LIMIT-spent),'account_remaining_usd':str(credit-usage)}
    v5.guard=guard

if __name__=='__main__':
    try:
        if '--execute' in sys.argv:install_guard(sys.argv)
        m.main()
    except Exception as exc:
        print(json.dumps({'execution_failed':type(exc).__name__,'detail':str(exc)[:160],'requests_not_retried':True}),flush=True);raise SystemExit(1) from None
