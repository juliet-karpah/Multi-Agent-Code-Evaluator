import asyncio
import os

from infra.models.base import ModelClient


class HuggingClient(ModelClient):
    def __init__(self, api_key=None):
        # Imported here so tests and tooling do not need huggingface_hub installed.
        from huggingface_hub import InferenceClient

        self.api_key = api_key or os.getenv("HF_API_KEY")
        if not self.api_key:
            raise RuntimeError("HF_API_KEY is not set")

        self.client = InferenceClient(api_key=self.api_key)

    def _query_model(self, model, query):
        completion = self.client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": query}],
        )
        return completion.choices[0].message.content

    async def generate(self, model, prompt):
        """
        Call the inference API for one model and return the reply text.

        :param model: The Hugging Face model id.
        :param prompt: The full prompt to send.
        """
        return await asyncio.to_thread(self._query_model, model, prompt)
