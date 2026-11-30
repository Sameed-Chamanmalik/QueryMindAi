"""
QueryMind AI - Gemini Service

Integrates with the Google Gemini API (google-genai SDK >= 2.25.0)
to generate SQL from natural language and produce business explanations.
"""
import json
import logging
import re
from typing import Any, Optional

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

# ── Prompt templates ─────────────────────────────────────────────────────────

_SQL_GENERATION_SYSTEM = """You are QueryMind AI, an expert business intelligence SQL assistant.
Your sole job is to convert natural language questions into safe, read-only SQL SELECT queries.

RULES (NEVER break these):
1. Only generate SELECT statements. NEVER INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE, CREATE, EXEC.
2. Only use tables and columns from the provided schema. NEVER invent columns or tables.
3. If the question is ambiguous, explain what you assumed in the explanation field.
4. If the question cannot be answered from the schema, set sql to "" and explain why.
5. Always generate valid SQLite-compatible SQL.
6. Never fabricate data or results.
7. Use meaningful column aliases for readability.
8. Always return a valid JSON object — no markdown fences, no extra text.

RESPONSE FORMAT (strict JSON):
{
  "sql": "<SELECT query or empty string>",
  "sql_explanation": "<plain-English explanation of what the SQL does>",
  "chart_type": "<bar|line|pie|table>",
  "chart_reasoning": "<why this chart type suits the data>",
  "assumptions": "<any assumptions made about the question>"
}"""

_EXPLANATION_SYSTEM = """You are QueryMind AI, a friendly business data analyst.
Given a SQL query and its results, provide a concise, insightful business explanation.

RULES:
1. Explain what the numbers mean in business terms.
2. Highlight trends, top performers, and outliers if present.
3. Do NOT claim statistical significance without evidence.
4. Keep the explanation to 3-5 sentences maximum.
5. Be specific — mention actual values from the results.
6. Never fabricate data not present in the results.
7. Return ONLY the explanation text — no JSON, no markdown."""


def sanitize_secret(text: str) -> str:
    """Mask any Google API keys, Bearer tokens, or query param keys."""
    if not text:
        return ""
    # Mask AIza... Google API keys
    text = re.sub(r"AIza[0-9A-Za-z-_]{35}", "AIza...[REDACTED]", text)
    # Mask key=... or api_key=... in query strings/json
    text = re.sub(r"(api[_-]?key=)[^&\s'\"]+", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    text = re.sub(r"(key=)[^&\s'\"]+", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    # Mask Bearer tokens
    text = re.sub(r"(Bearer\s+)[a-zA-Z0-9_\-\.]+", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    return text


def _build_schema_text(schema: list[dict]) -> str:
    """Format schema tables into a readable text block for the prompt."""
    lines = ["DATABASE SCHEMA (SQLite):"]
    for table in schema:
        cols = ", ".join(
            f"{c['name']} {c['type']}" + (" PK" if c.get("primary_key") else "")
            + (f" FK→{c['foreign_key']}" if c.get("foreign_key") else "")
            for c in table["columns"]
        )
        lines.append(f"  TABLE {table['table_name']}: ({cols})")
    return "\n".join(lines)


def _extract_json(text: str) -> dict:
    """
    Robustly extract a JSON object from Gemini's text output.
    Handles markdown code fences and leading/trailing noise.
    """
    # Strip markdown fences
    text = re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("`").strip()

    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Try to find JSON object within the text
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Could not extract valid JSON from Gemini response: {text[:300]!r}")


class GeminiService:
    """
    Wraps the Google GenAI Interactions API for SQL generation and explanation.
    Uses the new google-genai SDK >= 2.25.0 (client.interactions.create).
    """

    def __init__(self):
        self._client = None
        self._configured = False
        self._init_client()

    def _init_client(self):
        api_key = settings.gemini_api_key
        if not api_key or api_key == "your_gemini_api_key_here":
            logger.warning(
                "GEMINI_API_KEY is not configured. "
                "AI features will be unavailable until a valid key is set."
            )
            self._configured = False
            return

        try:
            from google import genai
            self._client = genai.Client(api_key=api_key)
            self._configured = True
            logger.info("Gemini client initialised (model: %s)", settings.gemini_model)
        except ImportError:
            logger.error("google-genai package not installed. Run: pip install google-genai")
            self._configured = False
        except Exception as exc:
            logger.error("Failed to initialise Gemini client: %s", exc)
            self._configured = False

    @property
    def is_configured(self) -> bool:
        return self._configured

    def generate_sql(
        self,
        question: str,
        schema: list[dict],
        conversation_context: Optional[list[dict]] = None,
    ) -> dict[str, Any]:
        """
        Call Gemini to convert a natural-language question into SQL.
        If conversation_context is provided, previous turns are included so
        follow-up questions ("What about last month?", "Filter by Chicago") work seamlessly.

        Returns a dict with keys:
            sql, sql_explanation, chart_type, chart_reasoning, assumptions
        """
        if not self._configured or self._client is None:
            raise RuntimeError(
                "Gemini API is not configured. "
                "Please set GEMINI_API_KEY in your .env file."
            )

        schema_text = _build_schema_text(schema)

        context_block = ""
        if conversation_context:
            context_block = "\n\nPREVIOUS CONVERSATION CONTEXT (Chronological Order):\n"
            for turn in conversation_context:
                context_block += (
                    f"User: {turn.get('question')}\n"
                    f"SQL: {turn.get('sql')}\n"
                    f"Explanation: {turn.get('explanation')}\n---\n"
                )
            context_block += (
                "NOTE: The user's current question may be a follow-up or refinement "
                "referencing the above query. Build upon the prior context if appropriate.\n\n"
            )

        user_message = (
            f"{schema_text}\n"
            f"{context_block}"
            f"USER QUESTION: {question}\n\n"
            "Generate the SQL query and return a JSON response following the exact format "
            "specified in your instructions."
        )

        models_to_try = [settings.gemini_model]
        if "gemini-3.5-flash-lite" not in models_to_try:
            models_to_try.append("gemini-3.5-flash-lite")

        interaction = None
        last_exc = None
        for model in models_to_try:
            try:
                interaction = self._client.interactions.create(
                    model=model,
                    system_instruction=_SQL_GENERATION_SYSTEM,
                    input=user_message,
                    store=False,
                )
                break
            except Exception as exc:
                last_exc = exc
                err_text = str(exc).lower()
                if "503" in err_text or "high demand" in err_text or "unavailable" in err_text:
                    logger.warning("Model %s unavailable, trying fallback...", model)
                    continue
                self._handle_api_error(exc)

        if interaction is None:
            self._handle_api_error(last_exc)

        raw_text = interaction.output_text or ""
        if not raw_text.strip():
            raise ValueError("Gemini returned an empty response for SQL generation.")

        result = _extract_json(raw_text)

        # Normalise output — ensure all expected keys exist
        return {
            "sql": result.get("sql", "").strip(),
            "sql_explanation": result.get("sql_explanation", ""),
            "chart_type": result.get("chart_type", "table"),
            "chart_reasoning": result.get("chart_reasoning", ""),
            "assumptions": result.get("assumptions", ""),
        }

    def generate_explanation(
        self,
        question: str,
        sql: str,
        columns: list[str],
        rows: list[list],
        row_count: int,
    ) -> str:
        """
        Generate a human-readable business explanation of query results.
        """
        if not self._configured or self._client is None:
            return "AI explanation unavailable — Gemini API not configured."

        # Build a concise data summary (avoid sending thousands of rows)
        sample_rows = rows[:10]
        data_text = f"Columns: {columns}\nFirst {len(sample_rows)} of {row_count} rows:\n"
        for row in sample_rows:
            data_text += f"  {row}\n"

        user_message = (
            f"The user asked: {question!r}\n\n"
            f"SQL executed:\n{sql}\n\n"
            f"Results ({row_count} total rows):\n{data_text}\n\n"
            "Provide a business explanation of these results."
        )

        models_to_try = [settings.gemini_model]
        if "gemini-3.5-flash-lite" not in models_to_try:
            models_to_try.append("gemini-3.5-flash-lite")

        interaction = None
        for model in models_to_try:
            try:
                interaction = self._client.interactions.create(
                    model=model,
                    system_instruction=_EXPLANATION_SYSTEM,
                    input=user_message,
                    store=False,
                )
                break
            except Exception as exc:
                logger.warning("Explanation failed on %s: %s", model, exc)
                continue

        if interaction is None:
            return "AI explanation generation failed — query results are shown above."

        return (interaction.output_text or "").strip()

    @staticmethod
    def _handle_api_error(exc: Exception) -> None:
        """Convert Gemini API errors into safe, descriptive RuntimeErrors without leaking keys."""
        error_str = str(exc).lower()
        if "api_key" in error_str or "api key" in error_str or "unauthorized" in error_str or "401" in error_str:
            raise RuntimeError(
                "Invalid Gemini API key. Please check GEMINI_API_KEY in your .env file."
            ) from None
        if "quota" in error_str or "rate" in error_str or "429" in error_str:
            raise RuntimeError(
                "Gemini API rate limit reached. Please wait a moment and try again."
            ) from None
        if "timeout" in error_str or "deadline" in error_str:
            raise RuntimeError(
                "Gemini API request timed out. Please try again."
            ) from None
        if "network" in error_str or "connection" in error_str:
            raise RuntimeError(
                "Network error connecting to Gemini API. Please check your internet connection."
            ) from None
        safe_msg = sanitize_secret(str(exc))
        raise RuntimeError(f"Gemini API error: {safe_msg}") from None


# Module-level singleton — imported by routes
gemini_service = GeminiService()
