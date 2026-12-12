from abc import ABC, abstractmethod
import asyncio


class ModelClient(ABC):
    """
    Serves as base class through inheritance

    Note: Template Method Pattern
    """

    @abstractmethod
    async def generate(self, model, prompt):
        """
        Every Class that inherits ModelClient must implement.

        :param model: The name of the LLM to generate code from.
        :param prompt: The full prompt text.
        """
        pass

    async def generate_from_many(self, models, prompt):
        """Query every model concurrently. Returns {model: {success, error, output}}."""
        tasks = {
            model: asyncio.create_task(self.generate(model, prompt))
            for model in models
        }

        results = {}
        for model, task in tasks.items():
            try:
                results[model] = {"success": True, "error": None, "output": await task}
            except Exception as e:
                results[model] = {"success": False, "error": str(e), "output": None}
        return results
