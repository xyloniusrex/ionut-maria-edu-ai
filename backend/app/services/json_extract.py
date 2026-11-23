import json


def extract_json(text: str) -> dict:
    """Pull the first {...} JSON object out of a model response, tolerating
    stray markdown fences or commentary the model may have added despite
    instructions not to.
    """
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```", 2)[1]
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("Răspunsul modelului nu conține JSON valid.")

    return json.loads(cleaned[start : end + 1])
