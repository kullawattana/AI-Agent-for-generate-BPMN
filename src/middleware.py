from __future__ import annotations

from typing import Any

from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call


@wrap_model_call
def disable_parallel_tool_calls(request: ModelRequest, handler: Any) -> ModelResponse:
    """Ask providers that support the flag to emit at most one tool call per turn."""

    model_settings = {
        **request.model_settings,
        "parallel_tool_calls": False,
    }
    return handler(request.override(model_settings=model_settings))
