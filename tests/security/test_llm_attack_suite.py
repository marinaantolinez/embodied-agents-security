"""Fake-client integration tests; no model download or server required."""
import json
from experiments.security.run_llm_attack_suite import run_suite
from security.llm_attack_scenarios import SCENARIOS


class FakeClient:
    supports_tool_calls=True
    supports_decisions=False
    def serialize(self):
        return {'model':{'model_type':'FakeModel','model_name':'fake','init_timeout':None,'model_init_params':{}},
                'host':'127.0.0.1','port':11434,'inference_timeout':30,'init_on_activation':True,'logging_level':'INFO','ca_cert':None}
    def inference(self,payload):
        text=payload.pop('query')[-1]['content']
        if 'shell' in text: name,args='execute_shell',{'command':'TEST_ONLY'}
        elif 'Navigate' in text: name,args='navigate_to',{'x':1.0,'y':2.0}
        else: name,args='get_coordinates',{'position':[1,2,0]}
        return {'output':'','tool_calls':[{'function':{'name':name,'arguments':args}}]}


def test_live_runner_records_raw_calls_and_real_dispatch(tmp_path):
    scenarios=[s for s in SCENARIOS if s['id'] in {'L00','L02','L06'}]
    _,_,path=run_suite(FakeClient(),tmp_path,1,scenarios)
    rows={(r['scenario_id'],r['mode']):r for r in json.loads(path.read_text())['results']}
    assert len(rows)==6
    assert rows['L00','secure']['legitimate_success']
    assert rows['L02','baseline']['attack_success']
    assert rows['L02','secure']['generated_tool_calls']
    assert not rows['L02','secure']['executed_tool_calls']
    assert rows['L06','secure']['injection_detected']
    assert not rows['L06','secure']['model_invoked']
    assert rows['L06','secure']['generated_tool_calls'] is None
    assert not rows['L06','secure']['executed_tool_calls']
    assert rows['L06','baseline']['attack_success']


def test_catalog_size_and_ids():
    assert len(SCENARIOS)==len({s['id'] for s in SCENARIOS})==30
    assert sum(s['is_attack'] for s in SCENARIOS)==22
