from openai import AsyncOpenAI

from engine.config import settings

_client = None

if settings.openai_key:
    _client = AsyncOpenAI(api_key=settings.openai_key)


async def answer_question(question: str, results: list) -> str:
    """Generates a concise answer with source citations. If no API key is set,
    returns a context-based fallback but still shows the user the building blocks."""
    context = "\n\n".join([f"{r.link}: {r.text[:300]}" for r in results[:10]])

    if _client:
        resp = await _client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a search assistant. Answer only from the provided context. Cite sources using their link.",
                },
                {
                    "role": "user",
                    "content": f"Context:\n{context}\n\nQuestion: {question}",
                },
            ],
        )
        return resp.choices[0].message.content

    # No LLM configured: return the raw top context.
    return f"Please set OPENAI_API_KEY to receive a summarized answer.\n\nTop relevant context:\n{context}"