"""Turns a traveller's sentence into a validated TripQuery (mock mode only)."""
import os

from dotenv import load_dotenv
from pydantic import ValidationError

from mock_llm import mock_parse_trip_request
from schemas import TripQuery

load_dotenv()


class LLMError(Exception):
    """The model gave an empty, invalid or unusable reply. The endpoint maps it to HTTP 502."""


def extract_trip_query(text: str) -> TripQuery:
    mode = os.getenv("LLM_MODE", "mock")
    if mode != "mock":
        raise LLMError(f"LLM_MODE '{mode}' is not supported; use LLM_MODE=mock")

    reply = mock_parse_trip_request(text)
    if not reply or not reply.strip():
        raise LLMError("The model returned an empty reply")

    try:
        return TripQuery.model_validate_json(reply)
    except ValidationError as exc:
        raise LLMError("The model returned an invalid reply") from exc
