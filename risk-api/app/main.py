import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.drift import load_monitor
from app.predictor import HIGH_RISK_THRESHOLD, Predictor, load_predictor
from app.schemas import ModelInfo, Patient, Prediction
from app.telemetry import (
    DRIFT,
    DRIFT_WINDOW,
    PREDICTIONS,
    RISK,
    add_http_telemetry,
    setup_tracing,
    tracer,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.predictor = load_predictor(
        os.getenv("MODEL_PATH", "models/model.joblib"),
        os.getenv("METADATA_PATH", "models/metadata.json"),
    )
    app.state.drift = load_monitor(os.getenv("REFERENCE_PATH", "models/reference.json"))
    yield


setup_tracing("risk-api")
app = FastAPI(title="Heart Disease Risk API", lifespan=lifespan)
add_http_telemetry(app)


def get_predictor() -> Predictor:
    if app.state.predictor is None:
        raise HTTPException(status_code=503, detail="Model not loaded")
    return app.state.predictor


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    get_predictor()
    return {"status": "ready"}


@app.get("/model-info", response_model=ModelInfo)
def model_info():
    predictor = get_predictor()
    return ModelInfo(version=predictor.version, metrics=predictor.metrics)


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/drift")
def drift():
    if app.state.drift is None:
        return {"window": 0, "psi": {}}
    return {"window": len(app.state.drift.patients), "psi": app.state.drift.scores()}


@app.post("/predict", response_model=Prediction)
def predict(patient: Patient):
    predictor = get_predictor()
    values = patient.model_dump()
    with tracer.start_as_current_span("model.predict_proba") as span:
        probability = predictor.risk_probability(values)
        span.set_attribute("model.version", predictor.version)
        span.set_attribute("model.risk_probability", probability)
    high_risk = probability >= HIGH_RISK_THRESHOLD
    PREDICTIONS.labels(str(high_risk).lower()).inc()
    RISK.observe(probability)
    update_drift(values)
    return Prediction(
        risk_probability=round(probability, 4),
        high_risk=high_risk,
        model_version=predictor.version,
    )


def update_drift(values: dict):
    monitor = app.state.drift
    if monitor is None:
        return
    monitor.add(values)
    DRIFT_WINDOW.set(len(monitor.patients))
    for feature, score in monitor.scores().items():
        DRIFT.labels(feature).set(score)
