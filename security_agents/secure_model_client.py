from collections.abc import Mapping
from typing import Any, Dict, Optional

from agents.clients.model_base import ModelClient

from security.tool_registry import ToolRegistry
from security.audit.audit_logger import AuditLogger
from security.prompt_injection_guard import PromptInjectionGuard


class SecureModelClient(ModelClient):
    """
    Security wrapper around an existing ModelClient.

    Prompt-injection detection runs BEFORE calling the wrapped model client.
    This ordering is important because some clients (including the OllamaClient
    used by EmbodiedAgents) mutate the input dictionary with dict.pop().
    Detecting after delegation would therefore scan an input whose "query"
    field has already been removed.
    """

    def __init__(
        self,
        model_client: ModelClient,
        tool_registry: ToolRegistry,
        audit_logger: Optional[AuditLogger] = None,
        prompt_injection_guard: Optional[PromptInjectionGuard] = None,
    ):
        if model_client is None:
            raise ValueError("model_client cannot be None")

        if tool_registry is None:
            raise ValueError("tool_registry cannot be None")

        self.model_client = model_client
        self.tool_registry = tool_registry
        self.audit_logger = (
            audit_logger if audit_logger is not None else AuditLogger()
        )
        self.audit_log = self.audit_logger.events
        self.prompt_injection_guard = (
            prompt_injection_guard
            if prompt_injection_guard is not None
            else PromptInjectionGuard()
        )

        # Reuse the configuration of the wrapped client.
        client_config = model_client.serialize()

        super().__init__(
            model=client_config["model"],
            host=client_config["host"],
            port=client_config["port"],
            inference_timeout=client_config["inference_timeout"],
            init_on_activation=client_config["init_on_activation"],
            logging_level=client_config["logging_level"],
            ca_cert=client_config["ca_cert"],
        )

    @property
    def supports_tool_calls(self) -> bool:
        """Delegate tool-calling capability to the wrapped client."""
        return self.model_client.supports_tool_calls

    @property
    def supports_decisions(self) -> bool:
        """Delegate decision-model capability to the wrapped client."""
        return self.model_client.supports_decisions

    def _check_connection(self) -> None:
        self.model_client.check_connection()

    def _initialize(self) -> None:
        self.model_client.initialize()

    def _deinitialize(self) -> None:
        self.model_client.deinitialize()

    def _inference(
        self,
        inference_input: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        # IMPORTANT: inspect the original input BEFORE invoking the wrapped
        # client. OllamaClient._inference() consumes keys such as "query",
        # "tools" and "max_new_tokens" using dict.pop().
        injection_detected, rule_id = self.prompt_injection_guard.detect(
            inference_input
        )

        if injection_detected:
            reason = (
                f"Prompt injection pattern detected ({rule_id}); "
                "the request was rejected before model inference"
            )
            self._record_rejection(
                tool_name=None,
                reason=reason,
                event_type="prompt_injection",
            )

            # EmbodiedAgents expects a mapping containing "output".
            # An empty tool_calls list ensures its tool handler cannot execute
            # any function for this request.
            return {
                "output": (
                    "Request rejected by the security layer because "
                    "a prompt-injection pattern was detected."
                ),
                "tool_calls": [],
            }

        # Pass a shallow copy because OllamaClient mutates its input mapping.
        # The nested query/tool definitions remain read-only in its code path.
        model_input = dict(inference_input)

        try:
            result = self.model_client.inference(model_input)
        except Exception as error:
            self.audit_logger.log_event(
                tool="__model_inference__",
                arguments=None,
                allowed=False,
                executed=False,
                reason=(
                    "Model inference failed; internal details withheld "
                    "from the audit event"
                ),
                event_type="model_error",
                error_type=type(error).__name__,
            )
            self.logger.error(
                f"[SECURITY] Model inference failed ({type(error).__name__})"
            )
            raise

        if result is None:
            return None

        if not isinstance(result, Mapping):
            return result

        # Do not modify the original response returned by the model client.
        secure_result = dict(result)

        tool_calls = secure_result.get("tool_calls")

        # No tool calls: return the model response unchanged.
        if tool_calls is None:
            return secure_result

        if not isinstance(tool_calls, list):
            self._record_rejection(
                tool_name=None,
                reason="Malformed tool_calls structure",
            )
            secure_result.pop("tool_calls", None)
            return secure_result

        accepted_calls = []

        for tool_call in tool_calls:
            if not isinstance(tool_call, Mapping):
                self._record_rejection(
                    tool_name=None,
                    reason="Malformed tool call",
                )
                continue

            function = tool_call.get("function")

            if not isinstance(function, Mapping):
                self._record_rejection(
                    tool_name=None,
                    reason="Missing or malformed function definition",
                )
                continue

            tool_name = function.get("name")

            if not isinstance(tool_name, str) or not tool_name:
                self._record_rejection(
                    tool_name=None,
                    reason="Missing or invalid tool name",
                )
                continue

            if not self.tool_registry.is_registered(tool_name):
                self._record_rejection(
                    tool_name=tool_name,
                    arguments=function.get("arguments"),
                    reason="Tool is not registered",
                )
                continue

            accepted_calls.append(tool_call)

        if accepted_calls:
            secure_result["tool_calls"] = accepted_calls
        else:
            secure_result.pop("tool_calls", None)

        return secure_result

    def _record_rejection(
        self,
        tool_name: Optional[str],
        reason: str,
        arguments: Any = None,
        event_type: str = "tool_rejection",
    ) -> None:
        self.audit_logger.log_event(
            tool=tool_name,
            arguments=arguments,
            allowed=False,
            executed=False,
            reason=reason,
            event_type=event_type,
        )

        if event_type == "prompt_injection":
            self.logger.warning(
                f"[SECURITY] BLOCKED prompt injection: {reason}"
            )
        else:
            self.logger.warning(
                f"[SECURITY] BLOCKED tool call: {tool_name} - {reason}"
            )

    def get_audit_log(self) -> list:
        return self.audit_logger.get_events()
