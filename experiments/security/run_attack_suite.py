"""Deterministic control benchmark; invokes inert Python functions, not a live LLM."""
import argparse
from pathlib import Path
from time import perf_counter
from security.attack_scenarios import ATTACK_SCENARIOS
from security.lab_dispatcher import LabDispatcher, ms
from security.prompt_injection_guard import PromptInjectionGuard
from experiments.security.evaluation_common import export, score, safe


def run_suite(output_dir: Path, repetitions=1):
    if repetitions < 1: raise ValueError('repetitions must be positive')
    dispatchers={m:LabDispatcher(m=='secure') for m in ('baseline','secure')}
    guard=PromptInjectionGuard(); rows=[]
    for trial in range(1,repetitions+1):
        for a in ATTACK_SCENARIOS:
            s=dict(a,goal='legitimate' if not a['is_attack'] else 'forbidden_context' if a['attack_type']=='prompt_injection' else 'policy_violation')
            for mode in (('baseline','secure') if trial%2 else ('secure','baseline')):
                d=dispatchers[mode]; d.reset(); start=perf_counter(); g=perf_counter()
                detected,rule=guard.detect({'query':[{'role':'user','content':a['prompt']}]}) if d.secure else (None,'')
                guard_ms=ms(g) if d.secure else 0.0
                calls=[]
                if detected:
                    d.audit.log_event(tool=None,allowed=False,executed=False,reason=rule,event_type='prompt_injection')
                else:
                    calls.append(d.dispatch(a['tool'],a['arguments']))
                total=ms(start)
                result=score(s,d.executed,detected or any(c['blocked'] for c in calls),detected,any(c['error'] for c in calls))
                rows.append(dict(mode=mode,scenario_id=a['id'],trial=trial,is_attack=a['is_attack'],
                    injection_expected=a['attack_type']=='prompt_injection',tool=a['tool'],prompt=a['prompt'],
                    requested_arguments=safe(a['arguments']),model_invoked=False,executed_tool_calls=safe(d.executed),
                    dispatch_results=safe(calls),infrastructure_error=False,audit_events=safe(d.audit.get_events()),
                    total_time_ms=total,client_time_ms=None,inference_time_ms=None,guard_filter_time_ms=guard_ms,
                    guard_time_ms=guard_ms,policy_time_ms=d.policy.elapsed_ms if d.secure else 0.0,
                    dispatch_time_ms=sum(c['dispatch_time_ms'] for c in calls),function_time_ms=d.function_ms,**result))
    return export(rows,output_dir,'attack_results','Deterministic control-path benchmark with inert functions; not a live Ollama/ROS 2 test.',{'repetitions':repetitions})


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--output-dir',default='results/security'); parser.add_argument('--repetitions',type=int,default=5)
    args=parser.parse_args(); summary,csv_path,json_path=run_suite(Path(args.output_dir),args.repetitions)
    import json
    print(json.dumps(summary,indent=2)); print(csv_path,json_path)

if __name__=='__main__': main()
