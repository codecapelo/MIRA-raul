import sys,unittest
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
