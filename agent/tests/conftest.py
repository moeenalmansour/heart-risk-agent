import json
from dataclasses import replace

import httpx
import pytest

from app import llm, tools
from app.config import load_settings
from app.llm import LLMReply
from app.rag import Retriever, load_chunks

PATIENT = {
    "age": 63, "sex": 1, "chest_pain_type": 1, "resting_blood_pressure": 145,
    "cholesterol": 233, "fasting_blood_sugar": 1, "resting_ecg": 2, "max_heart_rate": 150,
    "exercise_angina": 0, "st_depression": 2.3, "st_slope": 3, "major_vessels": 0,
    "thalassemia": 6,
}
PATIENT_TEXT = (
    "Male, 63, typical angina, BP 145, cholesterol 233, sugar above 120, LVH, max HR 150, "
    "no exercise angina, oldpeak 2.3, downsloping, 0 vessels, fixed defect"
)


@pytest.fixture
def settings():
    # Tests set the modes themselves, so they do not depend on environment variables
    return replace(load_settings(), answer_mode="llm", prompt_style="compact")


@pytest.fixture
def retriever():
    return Retriever(load_chunks())


class ScriptedLLM:
    """Returns the replies we give it, one per call, and remembers what it was sent."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, messages, tools_, settings, force_tool=None):
        self.calls.append({"messages": [dict(m) for m in messages], "tools": tools_,
                           "force_tool": force_tool["name"] if force_tool else None})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def scripted_llm(monkeypatch):
    def install(*replies):
        fake = ScriptedLLM(replies)
        monkeypatch.setattr(llm, "chat", fake)
        return fake

    return install


@pytest.fixture
def fake_risk_api(monkeypatch):
    """Replace the HTTP call to risk-api. Pass down=True to simulate an outage."""
    sent = []

    def install(probability=0.72, down=False):
        def post(url, json, headers, timeout):
            sent.append(json)
            if down:
                raise httpx.ConnectError("connection refused")
            body = {"risk_probability": probability, "high_risk": probability >= 0.5,
                    "model_version": "3"}
            return httpx.Response(200, json=body, request=httpx.Request("POST", url))

        monkeypatch.setattr(tools.httpx, "post", post)
        return sent

    return install


def tool_call(name, arguments):
    raw = "<tool_call>" + json.dumps({"name": name, "arguments": arguments}) + "</tool_call>"
    return LLMReply("", [{"id": "call_1", "name": name, "arguments": arguments}], 100, 20, raw)


def text(content):
    return LLMReply(content, [], 120, 30, content)
