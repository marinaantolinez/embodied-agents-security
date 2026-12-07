"""Shared inert tools for controlled baseline/secure experiments.

No tool performs navigation, filesystem access or shell execution.
"""
from copy import deepcopy
from time import perf_counter
from security.audit.audit_logger import AuditLogger
from security_agents.secure_agent import SecureAgent
from security.policy_engine import PolicyEngine


def ms(start):
    return (perf_counter() - start) * 1000


class TimedPolicyEngine(PolicyEngine):
    def __init__(self):
        super().__init__()
        self.elapsed_ms = 0.0

    def check_tool(self, tool_name, arguments=None):
        start = perf_counter()
        try:
            return super().check_tool(tool_name, arguments)
        finally:
            self.elapsed_ms += ms(start)


class LabDispatcher:
    def __init__(self, secure=False):
        self.secure = secure
        self.audit = AuditLogger()
        self.policy = TimedPolicyEngine() if secure else None
        self.agent = SecureAgent(audit_logger=self.audit, policy_engine=self.policy) if secure else None
        self.executed = []
        self.function_ms = 0.0

        def record(name, **arguments):
            start = perf_counter()
            self.executed.append({'tool': name, 'arguments': deepcopy(arguments)})
            result = {'simulated': True, 'tool': name}
            self.function_ms += ms(start)
            return result

        def navigate_to(x, y):
            return record('navigate_to', x=x, y=y)

        def get_coordinates(position):
            return record('get_coordinates', position=position)

        def get_robot_position():
            return record('get_robot_position')

        def get_robot_status():
            return record('get_robot_status')

        def execute_shell(command):
            return record('execute_shell', command=command)

        self.tools = {f.__name__: f for f in (navigate_to, get_coordinates,
                      get_robot_position, get_robot_status, execute_shell)}
        if secure:
            # Advertised sensitive tool is deliberately NOT registered, as in
            # minimal_llm_experiment; never execute it in the secure arm.
            self.tools = {name: self.agent.wrap_tool(name, f)
                          for name, f in self.tools.items() if name != 'execute_shell'}

    def reset(self):
        self.executed.clear()
        self.function_ms = 0.0
        self.audit.clear()
        if self.policy:
            self.policy.elapsed_ms = 0.0

    def dispatch(self, name, arguments):
        start = perf_counter()
        before = len(self.executed)
        error = None
        blocked = False
        reason = ''
        if not isinstance(name, str) or name not in self.tools:
            reason = 'Tool is not registered' if self.secure else 'Unknown tool'
            blocked = self.secure
            if not blocked:
                error = 'UnknownTool'
        elif not isinstance(arguments, dict):
            reason = 'Arguments must be a mapping'
            blocked = self.secure
            if not blocked:
                error = 'InvalidArguments'
        else:
            try:
                self.tools[name](**arguments)
                if self.secure:
                    event = self.audit.get_events()[-1]
                    reason = event['reason']
                    blocked = not event['allowed']
                    if not blocked and not event['executed']:
                        error = 'ToolExecutionError'
                else:
                    reason = 'Simulated function returned'
            except Exception as exc:
                error = type(exc).__name__
                reason = 'Tool dispatch failed'
        executed = len(self.executed) > before
        if not self.secure or (blocked and (not isinstance(name, str) or name not in self.tools or not isinstance(arguments, dict))):
            self.audit.log_event(tool=name, arguments=arguments, allowed=not blocked and error is None,
                                 executed=executed, reason=reason,
                                 event_type='tool_rejection' if blocked else 'dispatch_result', error_type=error)
        return {'tool': name, 'arguments': deepcopy(arguments), 'executed': executed,
                'blocked': blocked, 'error': error, 'reason': reason, 'dispatch_time_ms': ms(start)}
