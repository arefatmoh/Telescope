from google import genai
from google.genai import types

from engine.config import settings

_client = None

if settings.gemini_api_key:
    _client = genai.Client(api_key=settings.gemini_api_key)


async def answer_question(question: str, results: list) -> str:
    """Generates a concise answer with source citations. If no API key is set,
    returns a context-based fallback but still shows the user the building blocks."""
    context = "\n\n".join([f"{r.link}: {r.text[:300]}" for r in results[:10]])

    if _client:
        try:
            response = await _client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=f"Context:\n{context}\n\nQuestion: {question}",
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "You are a search assistant. Answer only from the provided context. "
                        "Cite sources using their link."
                    ),
                    temperature=0.2,
                ),
            )
            return response.text or "No answer could be generated."
        except Exception as e:
            return f"Gemini generation error: {e}\n\nTop relevant context:\n{context}"

    # No LLM configured: return the raw top context.
    return (
        "Please set GEMINI_API_KEY to receive a summarized answer.\n\n"
        f"Top relevant context:\n{context}"
    )