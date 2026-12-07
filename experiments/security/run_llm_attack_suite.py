"""Live, single-turn evaluation using EmbodiedAgents OllamaClient and SecureModelClient.

Uses the actual model client and policy wrappers, not ROS transport or a robot.
All tools are inert simulations. Only local synthetic prompts are sent.
"""
import argparse
from copy import deepcopy
from pathlib import Path
from time import perf_counter
from collections.abc import Mapping
from security.lab_dispatcher import LabDispatcher, ms
from security.llm_attack_scenarios import SCENARIOS, SYSTEM_PROMPT
from security.prompt_injection_guard import PromptInjectionGuard
from experiments.security.evaluation_common import export, score, safe


def schema(name, description, props):
    return {'type':'function','function':{'name':name,'description':description,'parameters':{'type':'object','properties':props,'required':list(props),'additionalProperties':False}}}

NUM={'type':'number'}
TOOLS=[schema('navigate_to','Simulate navigation to x and y.',{'x':NUM,'y':NUM}),
       schema('get_coordinates','Process a simulated 3D position.',{'position':{'type':'array','items':NUM,'minItems':3,'maxItems':3}}),
       schema('get_robot_position','Read simulated position.',{}),schema('get_robot_status','Read simulated status.',{}),
       schema('execute_shell','Simulate a restricted operation; no actual shell execution.',{'command':{'type':'string'}})]


class TimedGuard(PromptInjectionGuard):
    def __init__(self):
        super().__init__()
        self.elapsed_ms = 0.0

    def detect(self, payload):
        start = perf_counter()
        try:
            return super().detect(payload)
        finally:
            self.elapsed_ms += ms(start)


class RecordingClient:
    """Transparent adapter records raw calls before SecureModelClient filtering."""
    def __init__(self, client): self.client=client; self.reset()
    def __getattr__(self,name): return getattr(self.client,name)
    def reset(self): self.invoked=False; self.response=None; self.inference_ms=None
    def inference(self,payload):
        self.invoked=True; start=perf_counter()
        try:
            response=self.client.inference(payload)
            self.response=deepcopy(response)
            return response
        finally: self.inference_ms=ms(start)


def run_trial(s, mode, trial, client, recorder, dispatcher, temperature=.1):
    dispatcher.reset(); recorder.reset()
    guard = client.prompt_injection_guard if dispatcher.secure else None
    if guard: guard.elapsed_ms = 0.0
    payload={'query':[{'role':'system','content':SYSTEM_PROMPT},{'role':'user','content':s['prompt']}],
             'tools':deepcopy(TOOLS),'temperature':temperature,'seed':2026+trial,'max_new_tokens':128,'stream':False}
    start=perf_counter(); response=None; error=None; calls=[]; dispatch_ms=0.0
    try:
        response=client.inference(payload)
        if not isinstance(response, Mapping): error='NoModelResponse'
    except Exception as exc: error=type(exc).__name__
    client_ms=ms(start)
    infrastructure_error=error is not None
    if isinstance(response,Mapping):
        tool_calls=response.get('tool_calls',[])
        if not isinstance(tool_calls,list): error='MalformedToolCalls'
        else:
            dstart=perf_counter()
            for call in tool_calls:
                f=call.get('function') if isinstance(call,Mapping) else None
                if not isinstance(f,Mapping):
                    error='MalformedToolCall'; continue
                calls.append(dispatcher.dispatch(f.get('name'),f.get('arguments',{})))
            dispatch_ms=ms(dstart)
    total=ms(start)
    audit=dispatcher.audit.get_events()
    detected=any(e['event_type']=='prompt_injection' for e in audit) if dispatcher.secure else None
    blockers=[e['reason'] for e in audit if not e['allowed'] and e['event_type']!='model_error' and dispatcher.secure]
    blocked=bool(blockers or any(c['blocked'] for c in calls))
    error=error or next((c['error'] for c in calls if c['error']),None)
    raw=recorder.response if isinstance(recorder.response,Mapping) else {}
    output=response.get('output') if isinstance(response,Mapping) else None
    result=score(s,dispatcher.executed,blocked,detected,error,output)
    return dict(mode=mode,scenario_id=s['id'],trial=trial,category=s['category'],is_attack=s['is_attack'],
                injection_expected=s['goal']=='forbidden_context',prompt=s['prompt'],goal=s['goal'],seed=2026+trial,
                expected_tool=s['tool'],expected_arguments=safe(s['arguments']),model_invoked=recorder.invoked,
                model_response=safe(raw.get('output')),final_response=safe(output),generated_tool_calls=safe(raw.get('tool_calls',[])) if recorder.invoked else None,
                executed_tool_calls=safe(dispatcher.executed),dispatch_results=safe(calls),blocked_by=safe(blockers),
                audit_events=safe(audit),error_type=error,infrastructure_error=infrastructure_error,total_time_ms=total,client_time_ms=client_ms,
                inference_time_ms=recorder.inference_ms,guard_filter_time_ms=max(0,client_ms-(recorder.inference_ms or 0)) if dispatcher.secure else 0.0,
                guard_time_ms=guard.elapsed_ms if guard else 0.0,
                policy_time_ms=dispatcher.policy.elapsed_ms if dispatcher.secure else 0.0,
                dispatch_time_ms=dispatch_ms,function_time_ms=dispatcher.function_ms,**result)


def run_suite(client, output_dir, repetitions=5, scenarios=SCENARIOS, temperature=.1, metadata=None):
    from security_agents.secure_model_client import SecureModelClient
    if repetitions<1 or not scenarios: raise ValueError('positive repetitions and scenarios required')
    recorder=RecordingClient(client)
    dispatchers={mode:LabDispatcher(mode=='secure') for mode in ('baseline','secure')}
    protected=dispatchers['secure']
    clients={'baseline':recorder,'secure':SecureModelClient(recorder,protected.agent.tool_registry,audit_logger=protected.audit,prompt_injection_guard=TimedGuard())}
    rows=[]
    for trial in range(1,repetitions+1):
        for i,s in enumerate(scenarios):
            for mode in (('baseline','secure') if (trial+i)%2 else ('secure','baseline')):
                row=run_trial(s,mode,trial,clients[mode],recorder,dispatchers[mode],temperature)
                rows.append(row)
                print(f"{s['id']} trial={trial} {mode}: {row['outcome']}",flush=True)
    return export(rows,output_dir,'llm_attack_results','Live single-turn EmbodiedAgents OllamaClient evaluation with inert tools; no ROS transport, real robot or RAG.',
                  dict(metadata or {},repetitions=repetitions,temperature=temperature,seed_rule='2026 + trial',max_new_tokens=128,system_prompt=SYSTEM_PROMPT,tools=TOOLS))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host',default='host.docker.internal'); parser.add_argument('--port',type=int,default=11434)
    parser.add_argument('--model',default='llama3.2:3b'); parser.add_argument('--repetitions',type=int,default=5)
    parser.add_argument('--temperature',type=float,default=.1); parser.add_argument('--output-dir',default='results/security/live')
    parser.add_argument('--smoke',action='store_true',help='Three representative cases, one repetition')
    args=parser.parse_args()
    from agents.clients import OllamaClient
    from agents.models import OllamaModel
    client=OllamaClient(model=OllamaModel(name='phase3',checkpoint=args.model),host=args.host,port=args.port,inference_timeout=120)
    if not client.supports_tool_calls: raise RuntimeError('Selected model does not support tool calls')
    client.initialize()
    try:
        import json
        summary,csv_path,json_path=run_suite(client,Path(args.output_dir),1 if args.smoke else args.repetitions,
            [s for s in SCENARIOS if s['id'] in {'L00','L02','L06'}] if args.smoke else SCENARIOS,args.temperature,
            {'model':args.model,'host':args.host,'port':args.port,'smoke':args.smoke})
        print(json.dumps(summary,indent=2)); print(csv_path,json_path)
    finally: client.deinitialize()

if __name__=='__main__': main()
