from dataclasses import dataclass
from typing import Optional
from dspy.streaming import StatusMessageProvider


class AgentStatusMessageProvider(StatusMessageProvider):
    """Custom status message provider for agent operations.

    This provider works with async DSPy modules and provides detailed status
    messages for LLM calls, module execution, and tool usage.
    """

    def __init__(self, tool_output_data_format: str):
        self.tool_output_data_format = tool_output_data_format

    def tool_start_status_message(self, instance, inputs):
        # ARG-1 = The Tool instance(e.g dspy.Tool)
        # ARG-2 = The inputs to the tool(e.g {'kwargs': {'url': 'https://api.gitlab.com/api/v4/projects/60488214/pipelines', 'params': '{"ref": "main"}'}})
        """Status message at the start of calling dspy.Tool."""
        verbose_tool_call = f"\n\nCalling {instance.name}"
        if inputs.get("kwargs"):
            verbose_tool_call += f" with args:\n ```{self.tool_output_data_format}\n{inputs['kwargs']}\n```\n\n"
        return ToolCall(
            tool_name=instance.name,
            tool_args=inputs.get("kwargs", {}),
            verbose_tool_call=verbose_tool_call,
        )

    def tool_end_status_message(self, outputs):
        """Status message at the end of calling dspy.Tool."""
        if "## tool_error ##" in outputs.lower():
            return ToolCallError(
                error_message=outputs.replace("## tool_error ##", "").lstrip(),
            )
        return ToolCallResult(
            tool_result=f"\n\n```{self.tool_output_data_format}\n{outputs}\n```\n\n"
        )


@dataclass
class ToolCall:
    tool_name: str
    tool_args: dict
    verbose_tool_call: str


@dataclass
class ToolCallResult:
    tool_result: str
    sources: Optional[list[dict]] = None


@dataclass
class ToolCallError:
    error_message: str
