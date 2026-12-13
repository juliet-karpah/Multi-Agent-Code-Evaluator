from enum import Enum


class Models(str, Enum):
    GEMMA = "gemma"
    LLAMA = "llama"
    QWEN_JUDGE = 'qwen_judge'
    ALL = "all"


MODEL_REGISTRY = {
    Models.GEMMA: "google/gemma-3-12b-it",
    Models.LLAMA:"meta-llama/Llama-3.1-8B-Instruct",
    Models.QWEN_JUDGE: "Qwen/Qwen2.5-Coder-32B-Instruct",
}

def resolve_models(selected):
    """Provider model ids for a list of Models members (or their names)."""
    members = [m if isinstance(m, Models) else Models[m] for m in selected]
    if Models.ALL in members:
        return [MODEL_REGISTRY[m] for m in (Models.GEMMA, Models.LLAMA)]
    return [MODEL_REGISTRY[m] for m in members]
