import copy,json,unittest
from dataclasses import asdict
from pathlib import Path
from d2d.ca_operational import normalize_operational,archive_contract
from d2d.ca_profiles import PROFILES_BY_ACTION,get_profile
from d2d.ca_engine_spec import ENGINE_REQUIRED_FIELDS
from d2d.ca_engine_benchmark import evaluate_engine_reference
ROOT=Path(__file__).resolve().parents[1]

class OperationalContractTests(unittest.TestCase):
    def test_other_nine_profiles_and_prompts_unchanged(self):
        baseline=json.loads((ROOT/'reports/ca-operational-v1/before/other-nine-profiles.json').read_text())
        current=json.loads(json.dumps({k:asdict(v) for k,v in PROFILES_BY_ACTION.items() if k not in {'DELISTING','TRADING_SUSPENSION'}}))
        self.assertEqual(baseline,current)
        for k in baseline:self.assertNotIn('Required operational fields',get_profile(k).plan_system('base'))
    def test_order_expiry_is_never_resumption(self):
        p={'action_type':'TRADING_SUSPENSION','fields':{'suspension_start':'2025-09-01','suspension_end':'2025-09-15'},'quotes':{}}
        out=normalize_operational(p)
        self.assertEqual(out['fields']['regulatory_suspension_end_at'],'2025-09-15')
        self.assertNotIn('trading_resumption_at',out['fields'])
        self.assertEqual(out['date_precision']['halt_start_at'],'day')
        self.assertEqual(p['fields'],{'suspension_start':'2025-09-01','suspension_end':'2025-09-15'})
    def test_frozen_parent_and_other_210_references_unchanged(self):
        pointer=json.loads((ROOT/'data/ca-gt-frozen-current.json').read_text())
        parent=json.loads((ROOT/pointer['announcement_gt']).read_text())
        candidate=json.loads((ROOT/'data/ca-announcement-operational-required-v1.json').read_text())
        self.assertEqual(len(parent['references']),len(candidate['references']))
        for before,after in zip(parent['references'],candidate['references']):
            if before['action_type'] not in {'DELISTING','TRADING_SUSPENSION'}:self.assertEqual(before,after)
    def test_unknown_archive_resumption_is_not_undisclosed_or_order_end(self):
        ref={'action_type':'TRADING_SUSPENSION','ticker':'TEST','archive_fields':{'suspension_start':'2025-09-01','suspension_end':'2025-09-15','market':'US'},'archive_field_status':{}}
        fields=archive_contract(ref)
        self.assertEqual(fields['trading_resumption_at']['status'],'UNRESOLVED')
        self.assertIsNone(fields['trading_resumption_at']['value'])
    def test_legacy_empty_contract_keeps_D(self):
        ref={'reference_id':'old','action_type':'DELISTING','engine_applicable':False,'engine_fields':{},'same_day_fields':{}}
        self.assertEqual(evaluate_engine_reference(ref,[])['completeness_group'],'D')
    def test_new_delisting_fields_are_scored(self):
        req=ENGINE_REQUIRED_FIELDS['DELISTING']
        vals={'last_trading_date':'2025-09-01','delisting_effective_date':'2025-09-02','affected_exchange':'Nasdaq','issuer_identity':{'ticker':'TEST'}}
        # The active 229 candidate GT scores delisting_effective_date only;
        # other operational fields remain available in extraction output but
        # are not unknown schema fields in the candidate's engine_fields.
        self.assertEqual(req, ('delisting_effective_date',))
        ref={'reference_id':'new','action_type':'DELISTING','engine_applicable':True,'engine_fields':{k:{'value':vals[k],'status':'PRESENT'} for k in req}}
        result=evaluate_engine_reference(ref,[{'action_type':'DELISTING','fields':vals}])
        self.assertEqual(result['completeness_group'],'A')

    def test_affected_exchange_is_not_first_mentioned_listing(self):
        from d2d.ca_operational import extract_operational_fields
        text = "Nasdaq continues trading. The company announced delisting its CDIs from ASX. The last day of trading is April 4, 2025. The delisting will become effective on April 8, 2025."
        out=extract_operational_fields('DELISTING',text,{'exchange':'Nasdaq'})
        self.assertEqual(out['affected_exchange'],'ASX')
        self.assertEqual(out['last_trading_date'],'2025-04-04')
        self.assertEqual(out['delisting_effective_date'],'2025-04-08')
    def test_suspension_never_uses_document_heading_as_start(self):
        from d2d.ca_operational import extract_operational_fields
        text='Order issued August 30, 2025. Trading is suspended for the period from September 1, 2025 through September 15, 2025.'
        out=extract_operational_fields('TRADING_SUSPENSION',text,{'suspension_start':'2025-08-30','suspension_end':'2025-09-01'})
        self.assertEqual(out['halt_start_at'],'2025-09-01')
        self.assertEqual(out['regulatory_suspension_end_at'],'2025-09-15')
        self.assertNotIn('trading_resumption_at',out)
    def test_operational_lifecycle_uses_start_and_market(self):
        from d2d.ca_workflow import link_event
        previous={'action_type':'TRADING_SUSPENSION','event_id':'one','fields':{'halt_start_at':'2025-09-01','affected_market':'US'},'followup_status':'OPEN'}
        current={'action_type':'TRADING_SUSPENSION','fields':{'halt_start_at':'2025-09-01','affected_market':'US','trading_resumption_at':'2025-09-16'}}
        self.assertEqual(link_event([previous],current),('one',False))
    def test_resumption_requires_explicit_role_evidence(self):
        from d2d.ca_official_policy import ROLE_PATTERNS
        import re
        self.assertIsNone(re.search(ROLE_PATTERNS['trading_resumption_at'],'suspension through September 15, 2025',re.I))
        self.assertIsNotNone(re.search(ROLE_PATTERNS['trading_resumption_at'],'Trading resumes September 16, 2025',re.I))

    def test_other_families_keep_original_model_and_allowance(self):
        from d2d.ca_operational import family_model_client
        original=object()
        self.assertIs(family_model_client(original,'RIGHTS_ISSUE','unused'),original)
        self.assertIsNone(family_model_client(None,'DELISTING','unused'))

if __name__=='__main__':unittest.main()
