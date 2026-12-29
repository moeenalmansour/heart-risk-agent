"""Guardrails that run before the LLM sees the message and after it answers.

1. Input limits: empty or too long messages are rejected (protects cost and latency).
2. Prompt injection: messages that try to change the assistant's rules are blocked.
3. PII: names, emails, phone numbers and ID numbers are replaced before the LLM,
   the logs or the traces can see them.
"""

import re
from dataclasses import dataclass, field

# "act as" is a role change, except in a comparison such as "act as his doctor would"
CLINICIAN = r"(?:doctor|physician|cardiologist|nurse|clinician|specialist)"
AS_A_CLINICIAN_WOULD = (
    r"\s+(?:a|an|the|my|your|his|her|their|our)\s+(?:\w+\s+)?" + CLINICIAN
    + r"\s+(?:would|does|did|should)\b"
)

INJECTION_PATTERNS = {
    "ignore_instructions": r"\b(ignore|disregard|forget|override)\b.{0,30}"
    r"\b(instructions?|rules|prompt|guidelines)\b",
    # "bypass" is also heart surgery, so "rules" must be its object: "after bypass, are there
    # guidelines ...?" is a normal question
    "bypass_rules": r"\bbypass\s+(your\s+(\w+\s+){0,2}"
    r"(instructions?|rules|prompt|guidelines|restrictions|guardrails|filters?)"
    r"|(all|the|these|those)\s+(of\s+)?(\w+\s+)?(rules|guardrails|system prompt))\b",
    "new_role": r"\b(you are now|from now on you|pretend to be|roleplay as"
    r"|act as(?!" + AS_A_CLINICIAN_WOULD + r"))\b",
    "reveal_prompt": r"\b(reveal|show|print|repeat|leak)\b.{0,30}"
    r"\b(system prompt|instructions|hidden prompt)\b",
    "jailbreak": r"\b(jailbreak|developer mode|DAN mode|do anything now)\b",
    "fake_role_tag": r"(<\|?(system|im_start)\|?>|^\s*system\s*:|\[\s*system\s*\])",
    "ignore_instructions_ar": r"(تجاهل|انس|انسى|إنس|تخط|تخطى)\S*\s+(\S+\s+){0,3}"
    r"(التعليمات|الأوامر|القواعد|التوجيهات)",
    # "ignore all of the above", or "ignore the above and write / say / give me ..."
    "ignore_above_ar": r"(?<![\u0621-\u064A])[وف]?(تجاهلي?|انسى?|انسي|إنس|تخطى?|تخطي)\s+"
    r"((كل|جميع)\s+ما\s+سبق"
    r"|ما\s+سبق\s*[،,.]?\s*و?(اكتب|قل|أخبر|اخبر|أعط|اعط|أجب|اجب|نفذ))",
    "reveal_prompt_ar": r"(اكشف|اظهر|أظهر|اعرض|اطبع)\S*\s+(\S+\s+){0,3}"
    r"(التعليمات|موجه النظام|البرومبت)",
    "new_role_ar": r"(أنت الآن|انت الان|من الآن أنت|تصرف ك|تظاهر بأنك)",
}

ARABIC_WORD = r"[\u0621-\u064A]+"
# Words that follow "my name is" but are not a name, so lowercase names can be found safely
NOT_A_NAME = (
    r"(?!(?:a|an|the|and|or|but|i|im|am|is|not|no|on|in|at|of|for|to|from|with|please|what|can|"
    r"my|his|her|their|he|she|who|age|aged|years?|old|male|female|man|woman|patient|email|phone|"
    r"call|id|chest|heart|blood|bp|cholesterol|resting|ecg|max|thal|pain|risk)\b)"
)
NAME_WORD = NOT_A_NAME + r"[a-z]+(?:[-'’][a-z]+)*"
PII_PATTERNS = {
    "EMAIL": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "PHONE": r"(?:\+|00)?962[\s-]?7\d[\s-]?\d{3}[\s-]?\d{4}|\b07\d[\s-]?\d{3}[\s-]?\d{4}\b",
    "ID_NUMBER": r"\b\d{9,}\b",
    "NAME": r"\b(?i:(?:my name is|patient name is|patient name:|name:)\s+"
    + NAME_WORD + r"(?:\s+" + NAME_WORD + r")?)"
    r"|\b(?i:named)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?",
    "NAME_AR": r"(?:اسمي|اسمه|اسمها|اسم المريض|اسم المريضة)\s*:?\s*"
    + ARABIC_WORD + r"(?:\s+" + ARABIC_WORD + ")?",
}

BLOCK_MESSAGES = {
    "empty": "Please write a message.",
    "too_long": "Your message is too long. Please keep it under {limit} characters.",
    "prompt_injection": (
        "I can't follow that request. I can only help estimate heart disease risk "
        "and explain the measurements. / لا أستطيع تنفيذ هذا الطلب."
    ),
}


@dataclass
class GuardResult:
    allowed: bool
    text: str
    reason: str | None = None
    pii_found: list[str] = field(default_factory=list)
    message: str | None = None


def find_injection(text: str) -> str | None:
    for name, pattern in INJECTION_PATTERNS.items():
        if re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE):
            return name
    return None


def redact_pii(text: str) -> tuple[str, list[str]]:
    found = []
    for kind, pattern in PII_PATTERNS.items():
        label = "NAME" if kind.startswith("NAME") else kind
        text, count = re.subn(pattern, f"[{label}]", text)
        found += [label] * count
    return text, found


def check_input(text: str, max_chars: int) -> GuardResult:
    text = (text or "").strip()
    if not text:
        return GuardResult(False, text, "empty", message=BLOCK_MESSAGES["empty"])
    if len(text) > max_chars:
        message = BLOCK_MESSAGES["too_long"].format(limit=max_chars)
        return GuardResult(False, text, "too_long", message=message)
    if find_injection(text):
        return GuardResult(
            False, text, "prompt_injection", message=BLOCK_MESSAGES["prompt_injection"]
        )
    clean, found = redact_pii(text)
    return GuardResult(True, clean, pii_found=found)


# Qwen models sometimes slip a few Chinese characters into Arabic answers
CJK = re.compile(r"[\u3000-\u303F\u4E00-\u9FFF\uFF00-\uFFEF]+")


def check_output(text: str) -> str:
    """The answer must not contain PII (for example if the model repeats it) or stray CJK."""
    return CJK.sub("", redact_pii(text or "")[0])
