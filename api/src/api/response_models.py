import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel
from src.db.user_session.model import PlanningSession


class SignedURL(BaseModel):
    """ response for signed url request """
    key: str
    url: str


class MessageResponse(BaseModel):
    """ response model for routes that return a dictionary with a single key "message" """
    message: str


class NotFoundResponse(BaseModel):
    """ class used for generating 404 not found response OpenAPI documentation """
    detail: str = "Not found"


class NotAuthorizedResponse(BaseModel):
    """ class used for generating 403 not authorized response OpenAPI documentation """
    detail: str = "Not authorized"


class TextToSpeechResponse(BaseModel):
    """ response model for returning text to speech audio """
    audio_path: str

class SimpleSessionData(BaseModel):
    """ used for get all user sessions endpoint response """
    session_id: str
    last_date_updated: datetime.datetime
    summary_title: str # TODO: could rename this to session_summary or something

class GetAllUserSessionsResponse(BaseModel):
    """ response model for returning all chat sessions for a user """
    user_sessions: list[SimpleSessionData]


class DetailedSessionData(BaseModel):
    """ used for get single user session endpoint response """
    question: str
    answer: str
    question_tokens: int
    sources: list[dict]
    queries: list[str]
    requests: list[dict]
    planning_session: Optional[PlanningSession] = None

class GetUserSessionResponse(BaseModel):
    """ response model for returning a single chat session for a user """
    user_session: list[DetailedSessionData]

# Note delete user session endpoint does not return anything from the api, but might want that from db to verify delete succeeded
