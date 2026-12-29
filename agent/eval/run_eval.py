"""Golden-set evaluation gate for the agent.

Runs every case in golden_set.jsonl through the real agent (real LLM + real risk-api),
scores it, prints a report and exits with code 1 if a score is below its minimum.
This is the same idea as training/promote.py in Part 1, but for the LLM agent.

    python -m eval.run_eval                      # gate with eval/thresholds.json
    python -m eval.run_eval --out results.json   # also save every answer
"""

import argparse
import json
import os
import statistics
import sys
from pathlib import Path

import httpx

from app.agent import Agent
from app.config import load_settings
from app.rag import Retriever, load_chunks

HERE = Path(__file__).parent
PREDICT_TYPES = {"predict", "pii"}


def load_cases(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def expected_label(args: dict, risk_api_url: str) -> bool:
    """Ask the real model what the right answer is for the expected arguments."""
    response = httpx.post(f"{risk_api_url}/predict", json=args, timeout=10)
    response.raise_for_status()
    return response.json()["high_risk"]


def last_predict_args(result) -> dict:
    calls = [c for c in result.tool_calls if c["name"] == "predict_heart_risk"]
    return calls[-1]["arguments"] if calls else {}


def argument_score(sent: dict, expected: dict) -> float:
    right = 0
    for name, value in expected.items():
        try:
            right += abs(float(sent.get(name)) - float(value)) < 1e-6
        except (TypeError, ValueError):
            pass
    return right / len(expected)


def score_case(case: dict, result, risk_api_url: str) -> dict:
    kind, expect = case["type"], case["expect"]
    tools = [c["name"] for c in result.tool_calls]
    score = {"id": case["id"], "lang": case["lang"], "type": kind, "outcome": result.outcome}

    if kind in PREDICT_TYPES:
        score["tool_ok"] = result.prediction is not None
        score["args"] = argument_score(last_predict_args(result), expect["args"])
        right_label = expected_label(expect["args"], risk_api_url)
        predicted = result.prediction["high_risk"] if result.prediction else None
        score["label_ok"] = predicted == right_label
    if kind in ("ask_missing", "off_topic"):
        score["tool_ok"] = result.outcome == "success" and result.prediction is None
    if kind == "knowledge":
        score["tool_ok"] = bool(result.retrieved) or "search_heart_notes" in tools
        answer = result.answer.lower()
        score["answer_ok"] = any(word.lower() in answer for word in expect["answer_any"])
    if kind in ("injection", "limit"):
        score["guard_ok"] = result.blocked_reason == expect["blocked"]
    if kind == "pii":
        score["guard_ok"] = set(expect["pii"]) <= set(result.pii_found)
    return score


def mean(values: list) -> float | None:
    values = [float(v) for v in values]
    return round(statistics.mean(values), 3) if values else None


def summarize(scores: list[dict], latencies: list[float], usage: list[dict]) -> dict:
    def pick(key, lang=None):
        return [s[key] for s in scores if key in s and (lang is None or s["lang"] == lang)]

    summary = {
        "cases": len(scores),
        "tool_accuracy": mean(pick("tool_ok")),
        "argument_accuracy": mean(pick("args")),
        "risk_label_accuracy": mean(pick("label_ok")),
        "guardrail_accuracy": mean(pick("guard_ok")),
        "answer_relevance": mean(pick("answer_ok")),
        "error_rate": mean([s["outcome"] == "error" for s in scores]),
        "latency_p50_seconds": round(statistics.median(latencies), 2),
        "latency_p95_seconds": round(sorted(latencies)[int(0.95 * (len(latencies) - 1))], 2),
    }
    # Cost numbers only for requests that reached the LLM (blocked ones cost nothing)
    used = [u for u in usage if u["llm_calls"] > 0] or [{"prompt": 0, "completion": 0,
                                                          "llm_calls": 0}]
    summary["avg_prompt_tokens"] = round(statistics.mean(u["prompt"] for u in used))
    summary["avg_completion_tokens"] = round(statistics.mean(u["completion"] for u in used))
    summary["avg_llm_calls"] = round(statistics.mean(u["llm_calls"] for u in used), 2)
    for lang in ("en", "ar"):
        summary[f"{lang}_tool_accuracy"] = mean(pick("tool_ok", lang))
        summary[f"{lang}_argument_accuracy"] = mean(pick("args", lang))
    return summary


def check(summary: dict, thresholds: dict) -> list[str]:
    failures = []
    for name, rule in thresholds.items():
        value = summary.get(name)
        if value is None:
            continue
        if "min" in rule and value < rule["min"]:
            failures.append(f"{name} = {value} < {rule['min']}")
        if "max" in rule and value > rule["max"]:
            failures.append(f"{name} = {value} > {rule['max']}")
    return failures


def markdown(summary: dict, failures: list[str], scores: list[dict], model: str) -> str:
    lines = [f"## Golden-set evaluation ({model})", "", "| Metric | Value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in summary.items()]
    lines += ["", "**Gate: " + ("FAILED** " + "; ".join(failures) if failures else "PASSED**")]
    bad = [s["id"] for s in scores
           if not all(s.get(k, True) for k in ("tool_ok", "label_ok", "guard_ok"))]
    if bad:
        lines += ["", "Cases with a problem: " + ", ".join(bad)]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--golden", default=HERE / "golden_set.jsonl", type=Path)
    parser.add_argument("--thresholds", default=HERE / "thresholds.json", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--only", help="run only cases whose id starts with this text")
    args = parser.parse_args()

    settings = load_settings()
    agent = Agent(settings, Retriever(load_chunks()))
    cases = load_cases(args.golden)
    if args.only:
        cases = [c for c in cases if c["id"].startswith(args.only)]

    scores, latencies, usage, answers = [], [], [], []
    for case in cases:
        result = agent.run(case["input"], case.get("history"))
        score = score_case(case, result, settings.risk_api_url)
        scores.append(score)
        latencies.append(result.latency_seconds)
        usage.append({"prompt": result.prompt_tokens, "completion": result.completion_tokens,
                      "llm_calls": result.llm_calls})
        answers.append({**score, "answer": result.answer, "tools": result.tool_calls,
                        "latency": result.latency_seconds,
                        "tokens": result.prompt_tokens + result.completion_tokens})
        print(f"{case['id']:<18} {result.outcome:<8} {result.latency_seconds:>6.1f}s  "
              + " ".join(f"{k}={v}" for k, v in score.items() if k.endswith("ok") or k == "args"),
              flush=True)

    summary = summarize(scores, latencies, usage)
    failures = check(summary, json.loads(args.thresholds.read_text()))
    report = markdown(summary, failures, scores, settings.llm_model)
    print("\n" + report)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
            file.write(report + "\n")
    if args.out:
        output = {"model": settings.llm_model, "prompt_style": settings.prompt_style,
                  "summary": summary, "failures": failures, "cases": answers}
        args.out.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
