import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from d2d.ca_profiles import get_profile
from tools.run_ca_workflow import main

class OriginalBoundaryTests(unittest.TestCase):
    def test_default_single_day_keeps_original_fields_despite_experimental_gate(self):
        predictions=[{'action_type':'STOCK_SPLIT_REVERSE','fields':{'ex_date':'2025-02-07'},'field_status':{'ex_date':'PRESENT'}}]
        class Core:
            mode='live_original_full_chain'
            def __init__(self,*a,**k):pass
            def search(self,*a,**k):return dict(documents=[],proposals=[],policy={},source_checks=[],stop_reason='PENDING_REVIEW',field_rejections=[{'field':'ex_date'}],original_chain={'predictions':predictions,'cases':[]})
        with tempfile.TemporaryDirectory() as tmp:
            policy=Path(tmp)/'policy.json';policy.write_text(json.dumps({'version':'test','required_sources':['sec'],'issuers':{'T':{}}}))
            with patch('tools.run_ca_workflow.SharedSearchCore',Core):
                result=main(['announcement','--ticker','T','--date','2025-02-05','--policy',str(policy),'--live','--model','off','--out',str(Path(tmp)/'out')])
            sweep=result['sweeps'][0]
            self.assertEqual(sweep['accepted_predictions'],predictions)
            self.assertEqual(sweep['supplemental_validation']['scoring_effect'],'NONE')
    def test_original_planner_prompt_has_no_added_strict_required_section(self):
        self.assertNotIn('CURRENT REQUIRED CONTRACT',get_profile('REGULAR_CASH_DIVIDEND').plan_system('original'))
    def test_daily_defaults_to_original_core_without_enabling_prompt_experiment(self):
        class Core:
            mode='live_original_full_chain'
            def __init__(self,*a,**kw):pass
            def search(self,*a,**kw):
                return dict(documents=[],proposals=[],policy={'version':'test','required_sources':['sec']},source_checks=[],
                            stop_reason='SOURCE_BLOCKED',missing_fields=[],requests_used=0,request_budget=80,
                            field_rejections=[],rejected_documents=[],model_planning_contract='original-profile-contract')
        with tempfile.TemporaryDirectory() as tmp:
            policy=Path(tmp)/'policy.json';policy.write_text(json.dumps({'version':'test','required_sources':['sec'],'issuers':{'T':{}}}))
            with patch('tools.run_ca_workflow.SharedSearchCore',Core):
                result=main(['daily','--ticker','T','--start','2025-02-05','--end','2025-02-06','--policy',str(policy),'--live','--model','off','--out',str(Path(tmp)/'out')])
            self.assertFalse(result['experimental_v4'])
            self.assertEqual(result['run_mode'],'live_original_full_chain')
            self.assertEqual(len(result['sweeps']),2)
if __name__=='__main__':unittest.main()
