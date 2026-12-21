
from autogen_ext.models.openai import OpenAIChatCompletionClient

from config.settings import (
    GROQ_API_KEY,
    MODEL,
    MAX_OUTPUT_TOKENS
)

model_client = OpenAIChatCompletionClient(
    model=MODEL,
    base_url="https://api.groq.com/openai/v1",
    api_key=GROQ_API_KEY,

    max_tokens=MAX_OUTPUT_TOKENS,

    model_info={
        "vision": False,
        "function_calling": True,
        "json_output": False,
        "family": "unknown",
        "structured_output": False
    },

    reasoning_effort="low"
)
