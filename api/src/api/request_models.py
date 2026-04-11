from fastapi import Form, HTTPException
from pydantic import BaseModel, Field, field_validator
from typing import Optional

from src.db.models import User


class DictLike(BaseModel):
    """Base model that provides dict-like access to model fields"""

    def __getitem__(self, key: str):
        """Support bracket notation access like model['field_name']"""
        if hasattr(self, key):
            return getattr(self, key)
        raise KeyError(key)

    def __setitem__(self, key: str, value):
        """Support bracket notation assignment like model['field_name'] = value"""
        if hasattr(self, key):
            setattr(self, key, value)
        else:
            raise KeyError(key)

    def get(self, key: str, default=None):
        """Support dict.get() method like model.get('field_name', default)"""
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key: str) -> bool:
        """Support 'in' operator like 'field_name' in model"""
        return hasattr(self, key)


class UserInput(DictLike):
    input: str


class StreamingConfig(DictLike):
    configurable: dict = Field(default_factory=dict)
    callbacks: list = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)


class StreamingRequestModel(DictLike):
    input: UserInput
    config: StreamingConfig


class StreamingPayload(BaseModel):
    # This is the input that the agent will work with (usually original or reformulated)
    user_input: UserInput
    # This is the input after reformulation
    reformulated_user_input: str
    # This is the input prior to reformulation
    original_user_input: str
    session_id: str
    user: User
    current_token_usage: int
    config: StreamingConfig


class TextToSpeechRequest(BaseModel):
    """request model for passing response text to text-to-speech"""

    response_text: str


def form_data_streaming_request(payload: str = Form(...)) -> StreamingRequestModel:
    """
    Validate the given JSON payload and return a StreamingRequestModel
    instance. Required in order to pass JSON data alongside file uploads
    as a multipart/form request.
    """
    try:
        return StreamingRequestModel.model_validate_json(payload)
    except Exception as e:
        raise HTTPException(
            detail="Error parsing request payload.",
            status_code=500,
        ) from e
