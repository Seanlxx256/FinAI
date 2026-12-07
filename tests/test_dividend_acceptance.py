from contextlib import redirect_stdout
from io import StringIO
import os
import stat
import sys
from tempfile import TemporaryDirectory
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from d2d.ai.config import configure
from d2d.ai.client import ModelResponse
from d2d.ai.shared_client import SharedClient, WEB_SEARCH_RESERVATION
from run_us_dividend_acceptance import capture, official_fields, score_positive


def event(amount='0.35', pay_date='2026-01-29', **options):
    return dict(fields={k:{'value':v} for k,v in (
        ('amount',amount),('record_date','2026-01-15'),('pay_date',pay_date))},**options)


class DividendAcceptanceTest(unittest.TestCase):
    def setUp(self):
        self.url = 'https://example.test/disclosures/dividend'
        self.fields = {'amount':'3.00','record_date':'2026-01-15','pay_date':'2026-01-29','component':'special'}
        self.ref = {'id':'special','ticker':'TEST','published':'2025-12-09','urls':[self.url],'fields':self.fields}

    def case(self, rules, models=()):
        return {'documents':[dict(url=self.url,publication_date='2025-12-09',
                                  rule_events=list(rules),model_events=list(models))]}

    def test_shared_source_and_dates_do_not_pass_missing_second_installment(self):
        result = score_positive(self.ref,self.case([event()]),2)
        self.assertTrue(result['reference_url_captured'])
        self.assertFalse(result['event_detected'])
        self.assertEqual(set(result['field_scores'].values()),{'missing'})

    def test_model_proposal_and_bare_dollar_sign_are_not_official_field_evidence(self):
        model = event('3.00',component='special',component_basis='model_proposal')
        model['fields']['currency'] = {'value':'USD','quote':'$3.00'}
        result = official_fields(model)
        self.assertNotIn('component',result)
        self.assertNotIn('currency',result)

    def test_disagreement_is_counted_even_when_one_candidate_is_correct(self):
        rule = event('3.00',component='special',component_evidence={'value':'special'})
        model = event('3.00','2026-02-01')
        result = score_positive(self.ref,self.case([rule],[model]),2)
        self.assertTrue(result['event_detected'])
        self.assertEqual(result['field_scores']['pay_date'],'incorrect')
        self.assertEqual(result['field_scores']['component'],'matched')

    def test_openai_wrapper_supplies_private_empty_config_to_child(self):
        protocol = {'window':['2025-10-01','2025-12-31'],'query':'window','model':'gpt-6.1-sol','acquisition':{}}
        fake_key = 'test-only-placeholder-key'

        def launch(command, *, env, **kwargs):
            config = Path(command[command.index('--model-env')+1])
            info = config.stat()
            self.assertTrue(stat.S_ISREG(info.st_mode))
            self.assertEqual(stat.S_IMODE(info.st_mode),0o600)
            self.assertEqual(config.read_bytes(),b'')
            self.assertNotIn(fake_key,command)
            client, status = configure(config,environ=env)
            self.assertEqual(status['configuration'],'ready')
            self.assertEqual(status['network_requests'],0)
            self.assertEqual(client.model_id,protocol['model'])

        with TemporaryDirectory() as directory, patch('run_us_dividend_acceptance.ROOT',Path(directory)), \
             patch.dict(os.environ,{'CA_EVIDENCE_MODEL_API_KEY':fake_key},clear=True), \
             patch('run_us_dividend_acceptance.subprocess.run',side_effect=launch) as run_child, \
             redirect_stdout(StringIO()):
            output,_ = capture('openai',protocol,['TEST'])
            log = (output.parent/'run.log').read_text()
            self.assertIn('"configuration": "ready"',log)
            self.assertNotIn(fake_key,log)
        run_child.assert_called_once()

    def test_search_budget_accounts_for_retrieved_context_before_dispatch(self):
        class Search:
            model_id = 'fixture-search'
            profile = 'responses_web'
            calls = 0

            def complete(self,**kwargs):
                self.calls += 1
                return ModelResponse(text='{}',finish_reason='stop',usage_known=True,
                                     input_tokens=13_000,output_tokens=200)

        with TemporaryDirectory() as directory:
            model=Search()
            ledger=Path(directory)/'budget.sqlite'
            call=dict(system='search',user='entity',max_output_tokens=640,timeout=1)
            short=SharedClient(ledger,model,5,WEB_SEARCH_RESERVATION-1)
            self.assertEqual(short.complete(**call).error_kind,'shared_budget_exhausted')
            self.assertEqual(model.calls,0)
            allowed=SharedClient(ledger,model,5,WEB_SEARCH_RESERVATION)
            self.assertTrue(allowed.complete(**call).ok)
            self.assertEqual(allowed.usage(),[{'state':'done','calls':1,'tokens':13200}])
