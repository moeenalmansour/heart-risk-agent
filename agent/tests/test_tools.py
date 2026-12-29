from app.tools import clean_patient, run_tool
from tests.conftest import PATIENT, PATIENT_TEXT


def test_strings_and_floats_become_numbers():
    patient, missing = clean_patient({**PATIENT, "age": "63", "sex": 1.0})
    assert missing == []
    assert patient["age"] == 63 and isinstance(patient["sex"], int)
    assert patient["st_depression"] == 2.3


def test_missing_values_are_reported():
    _, missing = clean_patient({"age": 63})
    assert "cholesterol" in missing and len(missing) == 12


def test_prediction_calls_risk_api(settings, retriever, fake_risk_api):
    sent = fake_risk_api(probability=0.8)
    result = run_tool("predict_heart_risk", PATIENT, PATIENT_TEXT, settings, retriever)
    assert result["risk_probability"] == 0.8
    assert sent == [PATIENT]


def test_invented_values_are_refused(settings, retriever, fake_risk_api):
    sent = fake_risk_api()
    result = run_tool("predict_heart_risk", {**PATIENT, "cholesterol": 240}, PATIENT_TEXT,
                      settings, retriever)
    assert result["error"] == "missing_values"
    assert "cholesterol" in result["ask_user_for"]
    assert sent == []


def test_risk_api_down_is_an_error(settings, retriever, fake_risk_api):
    fake_risk_api(down=True)
    result = run_tool("predict_heart_risk", PATIENT, PATIENT_TEXT, settings, retriever)
    assert result["error"] == "service_unavailable"


def test_search_returns_notes(settings, retriever):
    result = run_tool("search_heart_notes", {"query": "chest pain type"}, "", settings, retriever)
    assert "Chest pain" in result["results"][0]["title"]


def test_coded_values_need_evidence_in_the_text(settings, retriever, fake_risk_api):
    sent = fake_risk_api()
    text = "Male 61, BP 148, cholesterol 203, max heart rate 161, ST depression 0, 1 vessel"
    result = run_tool("predict_heart_risk", {**PATIENT, "age": 61, "resting_blood_pressure": 148,
                      "cholesterol": 203, "max_heart_rate": 161, "st_depression": 0},
                      text, settings, retriever)
    assert sent == []
    assert set(result["ask_user_for"]) == {
        "chest_pain_type", "fasting_blood_sugar", "resting_ecg", "exercise_angina",
        "st_slope", "thalassemia"}


def test_arabic_text_counts_as_evidence(settings, retriever, fake_risk_api):
    fake_risk_api()
    text = ("مريض ذكر عمره 63، ذبحة نموذجية، ضغط 145، كوليسترول 233، سكر الصيام مرتفع، تخطيط "
            "القلب 2، أقصى نبض 150، لا ذبحة مع الجهد، انخفاض ST 2.3، الميل هابط، 0 أوعية، "
            "ثلاسيميا عيب ثابت")
    assert "risk_probability" in run_tool("predict_heart_risk", PATIENT, text, settings, retriever)
