import json
import re

from Backend.prompts.loader import load_prompt

FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_judge_output(text):
    """
    Parse the judge's reply into {"winner", "reason", "confidence", "error"}.

    A reply that cannot be parsed gives winner=None and an error message; it is
    never turned into a win for either side.
    """
    try:
        data = json.loads(FENCE.sub("", text.strip()))
        winner = str(data.get("winner", "")).strip().upper()
        if winner not in ("A", "B"):
            raise ValueError(f"invalid winner: {data.get('winner')!r}")
        confidence = min(1.0, max(0.0, float(data.get("confidence", 0.0))))
        return {
            "winner": winner,
            "reason": str(data.get("reason", "")),
            "confidence": confidence,
            "error": None,
        }
    except (json.JSONDecodeError, ValueError, TypeError, AttributeError) as e:
        return {"winner": None, "reason": "", "confidence": 0.0, "error": f"unparseable judge output: {e}"}


class LLMJudge:
    def __init__(self, client, model, config, prompt_version):
        self.client = client
        self.model = model
        self.config = config
        self.prompt_version = prompt_version

    async def compare(self, question, response_a, response_b):
        """Ask the judge which of two (correct) solutions is better."""
        system_prompt = load_prompt("judge", self.prompt_version, "system")
        user_prompt = load_prompt("judge", self.prompt_version, "user").format(
            coding_question=question, model_a=response_a, model_b=response_b
        )
        try:
            text = await self.client.generate(self.model, f"{system_prompt}\n\n{user_prompt}")
        except Exception as e:  # API failure: record it, do not crash the run
            return {"winner": None, "reason": "", "confidence": 0.0, "error": f"judge call failed: {e}"}
        return parse_judge_output(text)
