"""Client for any OpenAI-compatible chat server (vLLM or Ollama).

Tool calling is done in the prompt: we describe the tools in the system message (the
Hermes format that Qwen models are trained on) and read the <tool_call> blocks from the
answer ourselves. This works the same on vLLM, on every Ollama version and in CI, so the
golden-set evaluation measures exactly what runs in the cluster.
"""

import json
import re
import time
import uuid
from dataclasses import dataclass, field

import httpx
from opentelemetry.trace import Status, StatusCode

from app.config import Settings
from app.telemetry import LLM_LATENCY, LLM_REQUESTS, LLM_TOKENS, tracer


class LLMError(Exception):
    pass


@dataclass
class LLMReply:
    content: str
    tool_calls: list[dict] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    raw: str = ""


TOOL_INSTRUCTIONS = """

# Tools

You may call one or more functions to assist with the user query.

You are provided with function signatures within <tools></tools> XML tags:
<tools>
{tools}
</tools>

For each function call, return a json object with function name and arguments within \
<tool_call></tool_call> XML tags:
<tool_call>
{{"name": <function-name>, "arguments": <args-json-object>}}
</tool_call>"""


def with_tools(messages: list[dict], tools: list[dict]) -> list[dict]:
    """Add the tool descriptions to the system message."""
    block = TOOL_INSTRUCTIONS.format(tools="\n".join(json.dumps(t) for t in tools))
    first = {**messages[0], "content": messages[0]["content"] + block}
    return [first] + messages[1:]


def chat(messages: list[dict], tools: list[dict] | None, settings: Settings,
         force_tool: dict | None = None) -> LLMReply:
    """One call to the LLM.

    tools:      the model may call one of these tools (described in the prompt).
    force_tool: the model must call this tool. The server's constrained decoding
                (response_format json_schema, in vLLM and Ollama) makes the answer
                valid JSON for the tool's parameters, so it cannot skip the call.
    """
    body = {
        "model": settings.llm_model,
        "messages": with_tools(messages, tools) if tools else messages,
        "temperature": 0,
        "max_tokens": settings.max_output_tokens,
    }
    if force_tool:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": force_tool["name"], "schema": force_tool["parameters"]},
        }

    with tracer.start_as_current_span("llm.chat") as span:
        span.set_attribute("gen_ai.system", "openai_compatible")
        span.set_attribute("gen_ai.request.model", settings.llm_model)
        span.set_attribute("gen_ai.request.max_tokens", settings.max_output_tokens)
        span.set_attribute("gen_ai.request.message_count", len(messages))
        span.set_attribute("gen_ai.request.forced_tool", force_tool["name"] if force_tool else "")
        start = time.perf_counter()
        try:
            response = httpx.post(
                f"{settings.llm_base_url}/chat/completions",
                json=body,
                timeout=settings.llm_timeout_seconds,
            )
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as error:
            LLM_REQUESTS.labels(settings.llm_model, "error").inc()
            span.record_exception(error)
            span.set_status(Status(StatusCode.ERROR, str(error)))
            raise LLMError(f"LLM call failed: {error}") from error
        finally:
            LLM_LATENCY.labels(settings.llm_model).observe(time.perf_counter() - start)

        reply = parse_forced(data, force_tool["name"]) if force_tool else parse_reply(data)
        LLM_REQUESTS.labels(settings.llm_model, "ok").inc()
        LLM_TOKENS.labels(settings.llm_model, "prompt").inc(reply.prompt_tokens)
        LLM_TOKENS.labels(settings.llm_model, "completion").inc(reply.completion_tokens)
        span.set_attribute("gen_ai.usage.input_tokens", reply.prompt_tokens)
        span.set_attribute("gen_ai.usage.output_tokens", reply.completion_tokens)
        span.set_attribute("gen_ai.response.tool_calls", len(reply.tool_calls))
        return reply


def parse_reply(data: dict) -> LLMReply:
    message = data["choices"][0]["message"]
    usage = data.get("usage") or {}
    raw = message.get("content") or ""
    tool_calls = [
        {
            "id": call.get("id") or new_id(),
            "name": call["function"]["name"],
            "arguments": parse_arguments(call["function"].get("arguments")),
        }
        for call in message.get("tool_calls") or []
    ]
    tool_calls += tool_calls_in_text(raw)
    content = re.sub(r"<tool_call>.*?(</tool_call>|$)", "", raw, flags=re.DOTALL).strip()
    if tool_calls and content.startswith("{"):
        content = ""
    return LLMReply(
        content=content,
        tool_calls=tool_calls,
        prompt_tokens=usage.get("prompt_tokens", 0),
        completion_tokens=usage.get("completion_tokens", 0),
        raw=raw,
    )


def parse_forced(data: dict, name: str) -> LLMReply:
    """With a forced tool, the whole answer is the JSON arguments of that tool."""
    reply = parse_reply(data)
    arguments = parse_arguments(reply.raw)
    reply.tool_calls = [{"id": new_id(), "name": name, "arguments": arguments}] if arguments else []
    reply.content = ""
    return reply


def new_id() -> str:
    return f"call_{uuid.uuid4().hex[:8]}"


def parse_arguments(arguments) -> dict:
    if isinstance(arguments, dict):
        return arguments
    try:
        return json.loads(arguments or "{}")
    except json.JSONDecodeError:
        return {}


def tool_calls_in_text(content: str) -> list[dict]:
    """Read <tool_call>{...}</tool_call> blocks. A bare JSON call also counts."""
    blocks = re.findall(r"<tool_call>(.*?)(?:</tool_call>|$)", content, flags=re.DOTALL)
    if not blocks and content.strip().startswith("{"):
        blocks = [content]
    calls = []
    for block in blocks:
        match = re.search(r"\{.*\}", block, flags=re.DOTALL)
        try:
            data = json.loads(match.group(0)) if match else None
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "name" in data:
            calls.append({"id": new_id(), "name": data["name"],
                          "arguments": parse_arguments(data.get("arguments"))})
    return calls
