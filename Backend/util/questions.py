import json
from pathlib import Path

DEFAULT_QUESTIONS_FILE = (
    Path(__file__).resolve().parents[1] / "data" / "questions_v1.json"
)


def load_questions(file_path=None, filters=None):
    """
    Load the question set.

    Args:
        file_path: Path to a questions JSON file. Defaults to questions_v1.json.
        filters: Optional dict like {"difficulty": ["easy"], "category": ["array"]}.
            A question is kept only if each field's value is in the allowed list.

    Returns:
        A list of question dicts.
    """
    path = Path(file_path) if file_path else DEFAULT_QUESTIONS_FILE
    try:
        with open(path, "r") as f:
            questions = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise RuntimeError(f"Could not load questions from {path}: {e}") from e

    for key, allowed in (filters or {}).items():
        questions = [q for q in questions if q.get(key) in allowed]

    return questions


def load_question(question_id, file_path=None):
    """Return the question dict with this id, or None."""
    for question in load_questions(file_path):
        if question["id"] == question_id:
            return question
    return None
