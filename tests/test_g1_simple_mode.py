import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts'),str(ROOT/'src')]
import run_g1

UPSTREAM=Path('/Users/test/MIRA-RAUL/upstream/onprem-medical-agents/src/prompts_vivabench.py')

class SimpleModeTest(unittest.TestCase):
    def test_replaces_only_the_forced_test_rule(self):
        text='Rules:\n- A.\n'+run_g1.SIMPLE_OLD+'\n- B.\n'
        out=run_g1.simple_prompt_text(text)
        self.assertNotIn(run_g1.SIMPLE_OLD,out);self.assertIn(run_g1.SIMPLE_NEW,out)
        self.assertTrue(out.startswith('Rules:\n- A.\n') and out.endswith('\n- B.\n'))
    def test_missing_rule_is_an_error_not_a_noop(self):
        with self.assertRaises(RuntimeError):run_g1.simple_prompt_text('Rules:\n- A.\n')
    def test_new_rule_allows_no_test(self):
        self.assertIn('ordering none is a correct and expected choice',run_g1.SIMPLE_NEW)
        self.assertNotIn('materially affect',run_g1.SIMPLE_NEW)
    def test_new_rules_cover_red_flags_and_unknown_answers(self):
        self.assertIn('red flags of that condition',run_g1.SIMPLE_NEW)
        self.assertIn('not excluded',run_g1.SIMPLE_NEW)
        self.assertIn('by history and physical examination, not by tests',run_g1.SIMPLE_NEW)
        self.assertIn('Unknown is not absent',run_g1.SIMPLE_NEW)
        self.assertIn('the answer is unknown, not negative',run_g1.SIMPLE_NEW)
    @unittest.skipUnless(UPSTREAM.exists(),'upstream submodule not checked out here')
    def test_real_upstream_prompt_contains_the_rule(self):
        from mira_runner.runner import load_module
        mod=load_module(UPSTREAM);self.assertIn(run_g1.SIMPLE_OLD,mod.VIVABENCH_MEDICAL_SYSTEM_PROMPT)
        self.assertIn(run_g1.SIMPLE_NEW,run_g1.simple_prompt_text(mod.VIVABENCH_MEDICAL_SYSTEM_PROMPT))
if __name__=='__main__':unittest.main()


class GroundingAndGuardTest(unittest.TestCase):
    def setUp(self):
        from mira_runner import v5 as v5mod
        self.cls=next(c for c in v5mod.V5Tools.__mro__ if c.__name__=='V5Tools' and 'admission_blocked' in c.__dict__)
        self.saved=self.cls.admission_blocked
    def tearDown(self):self.cls.admission_blocked=self.saved
    def tools(self):
        t=object.__new__(self.cls);t.exchanges=2;t.admit_min=1;t.admit_blocked=0;t.exposure_asked=True;t.exposure_paused=False;t.urgent=False;t.v5={'exposure_pauses':0};t.events=[];t.emit=t.events.append
        return t
    def test_open_question_refused_once(self):
        run_g1.install_open_question_guard();t=self.tools()
        run_g1.LAST['doctor_text']='Is he vaccinated? I will finalize now.'
        self.assertEqual(t.admission_blocked(),run_g1.OPEN_QUESTION_NOTE)
        self.assertEqual(t.events[0]['event'],'open_question_admission_refused')
        self.assertEqual(t.admission_blocked(),'')   # at most once per encounter
    def test_no_question_no_refusal(self):
        run_g1.install_open_question_guard();t=self.tools()
        run_g1.LAST['doctor_text']='This is otitis media. Finalizing the plan now.'
        self.assertEqual(t.admission_blocked(),'')
    def test_grounding_flags_the_invented_39_but_not_recorded_values(self):
        record='Temperature 38.3 C, heart rate 122/min, weight 14 kg. At home 38.5 C. Blood pressure 154/96 mm Hg.'
        hits=run_g1.grounding_audit('Uncomplicated AOM (moderately severe: fever >39°C equivalent-setting) with T 38.3 C, HR 122/min, 14 kg, BP 154/96 mm Hg',record)
        self.assertEqual([h['value'] for h in hits],['39°C'])
    def test_grounding_g1_012_real_case(self):
        case=ROOT/'cases_g1'/'g1_012'
        record=' '.join(run_g1._strings([json.loads((case/f).read_text()) for f in ('patient.json','investigations.json')]))
        self.assertTrue(run_g1.grounding_audit('fever >39°C equivalent-setting',record))
        self.assertFalse(run_g1.grounding_audit('fever 38.3 C and 38.5 C at home, weight 14 kg',record))
