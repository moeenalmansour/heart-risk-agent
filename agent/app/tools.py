"""The two tools the LLM can call.

predict_heart_risk  calls our Part 1 model (risk-api /predict) over HTTP.
search_heart_notes  searches the knowledge base (retrieval for RAG).
"""

import re
import time

import httpx
from opentelemetry import propagate
from opentelemetry.trace import Status, StatusCode

from app.config import Settings
from app.rag import Retriever
from app.telemetry import PREDICTED_RISK, TOOL_CALLS, TOOL_LATENCY, tracer

FIELDS = {
    "age": ("integer", "Age in years, 1-120"),
    "sex": ("integer", "1 = male, 0 = female", [0, 1]),
    "chest_pain_type": (
        "integer",
        "1 typical angina, 2 atypical angina, 3 non-anginal pain, 4 asymptomatic (no pain)",
        [1, 2, 3, 4],
    ),
    "resting_blood_pressure": ("integer", "Resting systolic blood pressure, mm Hg, 50-250"),
    "cholesterol": ("integer", "Serum cholesterol, mg/dl, 100-600"),
    "fasting_blood_sugar": ("integer", "1 if fasting blood sugar > 120 mg/dl, else 0", [0, 1]),
    "resting_ecg": ("integer", "0 normal, 1 ST-T abnormality, 2 LV hypertrophy", [0, 1, 2]),
    "max_heart_rate": ("integer", "Maximum heart rate during exercise, 50-250"),
    "exercise_angina": ("integer", "1 if chest pain during exercise, else 0", [0, 1]),
    "st_depression": ("number", "ST depression (oldpeak), 0-10"),
    "st_slope": ("integer", "1 upsloping, 2 flat, 3 downsloping", [1, 2, 3]),
    "major_vessels": ("integer", "Major vessels colored by fluoroscopy, 0-3", [0, 1, 2, 3]),
    "thalassemia": ("integer", "3 normal, 6 fixed defect, 7 reversible defect", [3, 6, 7]),
}

# Evidence check: a small LLM sometimes invents values the user never gave. Before we call
# the model, every value must be supported by the user's text: the number itself must appear,
# or (for coded fields) the measurement must at least be mentioned.
NUMBER_MUST_APPEAR = ["age", "resting_blood_pressure", "cholesterol", "max_heart_rate",
                      "st_depression"]
MUST_BE_MENTIONED = {
    "sex": r"\b(male|female|man|woman|boy|girl|he|she|his|her|sex)\b"
    r"|ذكر|أنثى|انثى|رجل|امرأة|سيدة|مريضة|مريض",
    "chest_pain_type": r"angina|chest pain|asymptomatic|non.?anginal|\bcp\b|ألم|ذبحة|أعراض",
    "fasting_blood_sugar": r"sugar|\bfbs\b|glucose|diabet|سكر",
    "resting_ecg": r"\becg\b|\bekg\b|electrocardiog|hypertroph|\blvh\b|st-t|تخطيط",
    "exercise_angina": r"exercise|exertion|\bexang\b|جهد|مجهود",
    "st_slope": r"slope|upsloping|downsloping|\bflat\b|ميل",
    "major_vessels": r"vessel|fluoroscop|\bca\b|أوعية|اوعية",
    "thalassemia": r"\bthal|defect|ثلاسيميا|ثاليوم|عيب",
}


def _field_schema(kind, description, allowed=None):
    schema = {"type": kind, "description": description}
    if allowed:
        schema["enum"] = allowed
    return schema


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "predict_heart_risk",
            "description": "Predict the heart disease risk of one patient with our trained "
            "model. Use only values the user gave. All 13 fields are required.",
            "parameters": {
                "type": "object",
                "properties": {name: _field_schema(*spec) for name, spec in FIELDS.items()},
                "required": list(FIELDS),
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_heart_notes",
            "description": "Search our notes about the 13 measurements, the risk model, its "
            "limits, heart risk factors and what to do after a result.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "What to look for"}},
                "required": ["query"],
            },
        },
    },
]


# Used when the agent forces the call (constrained decoding). The model must fill every field;
# values the user did not give are then caught by the evidence check below.
PREDICT_EXTRACTION = {
    "name": "predict_heart_risk",
    "parameters": TOOLS[0]["function"]["parameters"],
}


def numbers_in(text: str) -> set[float]:
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}


def unsupported_values(patient: dict, user_text: str) -> list[str]:
    """Fields whose value has no evidence in what the user wrote."""
    numbers = numbers_in(user_text)
    missing = [n for n in NUMBER_MUST_APPEAR if n in patient and float(patient[n]) not in numbers]
    missing += [
        name for name, pattern in MUST_BE_MENTIONED.items()
        if name in patient and not re.search(pattern, user_text, flags=re.IGNORECASE)
    ]
    return missing


def clean_patient(arguments: dict) -> tuple[dict, list[str]]:
    """Turn "63" or 63.0 into 63, and list the missing fields."""
    patient, missing = {}, []
    for name, spec in FIELDS.items():
        value = arguments.get(name)
        if value is None or value == "":
            missing.append(name)
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            missing.append(name)
            continue
        patient[name] = number if spec[0] == "number" else int(round(number))
    return patient, missing


def predict_heart_risk(arguments: dict, user_text: str, settings: Settings) -> dict:
    patient, missing = clean_patient(arguments)
    not_given = unsupported_values(patient, user_text)
    if missing or not_given:
        return {
            "error": "missing_values",
            "ask_user_for": missing + not_given,
            "note": "Do not guess. Ask the user for these values.",
        }
    headers = {}
    propagate.inject(headers)  # continue this trace inside risk-api
    response = httpx.post(
        f"{settings.risk_api_url}/predict", json=patient, headers=headers, timeout=10
    )
    if response.status_code == 422:
        return {"error": "invalid_values", "details": _short_errors(response.json())}
    response.raise_for_status()
    result = response.json()
    PREDICTED_RISK.observe(result["risk_probability"])
    return {**result, "patient": patient}


def _short_errors(body: dict) -> list[str]:
    return [f"{e['loc'][-1]}: {e['msg']}" for e in body.get("detail", []) if "loc" in e]


def search_heart_notes(arguments: dict, retriever: Retriever) -> dict:
    query = str(arguments.get("query", ""))
    with tracer.start_as_current_span("retrieval.search") as span:
        results = retriever.search(query, top_k=3)
        span.set_attribute("retrieval.query", query)
        span.set_attribute("retrieval.top_k", 3)
        span.set_attribute("retrieval.documents", [f"{c.source}#{c.title}" for c, _ in results])
        span.set_attribute("retrieval.scores", [score for _, score in results])
    return {
        "results": [
            {"title": chunk.title, "text": chunk.text, "score": score} for chunk, score in results
        ]
    }


def run_tool(name: str, arguments: dict, user_text: str, settings: Settings,
             retriever: Retriever) -> dict:
    with tracer.start_as_current_span(f"tool.{name}") as span:
        span.set_attribute("tool.name", name)
        span.set_attribute("tool.arguments", str(arguments))
        start = time.perf_counter()
        try:
            if name == "predict_heart_risk":
                result = predict_heart_risk(arguments, user_text, settings)
            elif name == "search_heart_notes":
                result = search_heart_notes(arguments, retriever)
            else:
                result = {"error": "unknown_tool", "details": name}
        except httpx.HTTPError as error:
            span.record_exception(error)
            result = {"error": "service_unavailable", "details": str(error)[:200]}
        # ok = worked, rejected = bad or missing input (normal), error = service failure
        status = "ok"
        if result.get("error"):
            failed = result["error"] in ("service_unavailable", "unknown_tool")
            status = "error" if failed else "rejected"
        if status == "error":
            span.set_status(Status(StatusCode.ERROR, result["error"]))
        span.set_attribute("tool.status", status)
        span.set_attribute("tool.result", str(result)[:500])
        TOOL_CALLS.labels(name, status).inc()
        TOOL_LATENCY.labels(name).observe(time.perf_counter() - start)
        return result
