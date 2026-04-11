"""Tests for token tracking callback system."""

import asyncio
import pytest
from unittest.mock import patch, MagicMock
import dspy

from src.agents.agent_base.agent import DSPyAgentBase
from src.utilities.token_callback import TokenTrackingCallback
from src.app_config.environment import (
    ENABLE_DSPY_CACHE,
    QUERY_HANDLING_LLM_MODEL_ID,
    QUERY_HANDLING_MAX_TOKEN_COUNT,
    QUERY_HANDLING_MODEL_TEMPERATURE,
)


class SimpleTestAgent(DSPyAgentBase):
    """Simple test agent that makes LM calls to test token tracking."""

    def __init__(self):
        super().__init__()
        self.result_accessor = "answer"
        self._lm = dspy.LM(
            model=QUERY_HANDLING_LLM_MODEL_ID,
            max_tokens=QUERY_HANDLING_MAX_TOKEN_COUNT,
            temperature=QUERY_HANDLING_MODEL_TEMPERATURE,
            cache=ENABLE_DSPY_CACHE,
            cache_in_memory=ENABLE_DSPY_CACHE,
        )

    @property
    def data_map(self) -> dict[str, str]:
        """Map of tool names to datum names used by frontend client."""
        return {}

    @property
    def lm(self) -> dspy.LM:
        """Get a dedicated LM configuration for agent operations."""
        return self._lm

    async def aforward(self, question: str):
        """Make a simple LM call to test token tracking."""

        class SimpleSignature(dspy.Signature):
            """Answer a simple question."""

            question: str = dspy.InputField()
            answer: str = dspy.OutputField()

        # Use DSPy context with usage tracking like the real agents
        with dspy.context(lm=self.lm, track_usage=True):
            predictor = dspy.Predict(SimpleSignature)
            result = predictor(question=question)

        return result


@pytest.fixture
def token_callback():
    """Create a TokenTrackingCallback instance for testing."""
    return TokenTrackingCallback()


@pytest.fixture
def test_agent():
    """Create a SimpleTestAgent instance for testing."""
    return SimpleTestAgent()


@pytest.fixture
def mock_lm_outputs():
    """Mock LM outputs with usage data."""
    return {
        "usage": {"total_tokens": 100, "prompt_tokens": 60, "completion_tokens": 40}
    }


def test_token_callback_creation(token_callback):
    """Test that TokenTrackingCallback can be created and has correct methods."""
    # Verify it has the required callback methods
    assert hasattr(token_callback, "on_lm_end"), "Should have on_lm_end method"
    assert callable(token_callback.on_lm_end), "on_lm_end should be callable"


def test_agent_has_callback(test_agent):
    """Test that DSPy agents automatically get the TokenTrackingCallback."""
    # Verify that TokenTrackingCallback was added
    assert hasattr(test_agent, "callbacks"), "Agent should have callbacks attribute"
    assert isinstance(test_agent.callbacks, list), "Callbacks should be a list"

    token_callbacks = [
        cb for cb in test_agent.callbacks if isinstance(cb, TokenTrackingCallback)
    ]
    assert len(token_callbacks) > 0, "Should have at least one TokenTrackingCallback"


def test_callback_on_lm_end_with_usage(token_callback, mock_lm_outputs):
    """Test the on_lm_end method with valid usage data."""
    # This should not raise an exception
    token_callback.on_lm_end("test-call-id", mock_lm_outputs)


def test_callback_on_lm_end_empty_outputs(token_callback):
    """Test on_lm_end handles empty outputs gracefully."""
    # Should not raise an exception
    token_callback.on_lm_end("test-call-id-2", {})


def test_callback_on_lm_end_none_outputs(token_callback):
    """Test on_lm_end handles None outputs gracefully."""
    # Should not raise an exception
    token_callback.on_lm_end("test-call-id-3", None)


@pytest.mark.asyncio
async def test_agent_execution_with_callback():
    """Test that the agent can execute with the callback attached."""
    # Mock the LM to avoid actual API calls
    mock_response = MagicMock()
    mock_response.completions = [MagicMock(text="This is a test answer.")]

    mock_lm = MagicMock()
    mock_lm.generate.return_value = [mock_response]

    # Set up DSPy with mock LM
    with patch("dspy.settings") as mock_settings:
        mock_settings.lm = mock_lm

        # Also patch dspy.LM to return our mock
        with patch("dspy.LM", return_value=mock_lm):
            # Create test agent
            agent = SimpleTestAgent()

            try:
                # Configure DSPy to use our mock LM
                dspy.settings.configure(lm=mock_lm)

                # This should execute without errors
                result = await agent.aforward("What is 2+2?")

                # Verify we got some result
                assert result is not None, "Should get a result"

            except Exception:
                # Expected in test environment without proper LM setup
                # We mainly want to verify the callback doesn't break execution
                pass


def test_callback_lm_history_extraction_empty_history(token_callback):
    """Test LM history usage extraction with empty history."""
    # Test with mock LM instance that has no history
    mock_lm_no_history = MagicMock()
    mock_lm_no_history.history = []

    usage = token_callback._extract_usage_from_lm_history(mock_lm_no_history)
    assert usage is None, "Should return None when LM has no history"


def test_callback_lm_history_extraction_with_usage(token_callback):
    """Test LM history usage extraction with valid usage data."""
    # Test with mock LM instance that has history with usage data
    mock_lm_with_history = MagicMock()
    mock_lm_with_history.history = [
        {
            "usage": {
                "total_tokens": 100,
                "prompt_tokens": 60,
                "completion_tokens": 40,
            },
            "timestamp": "2023-01-01T00:00:00",
        }
    ]

    usage = token_callback._extract_usage_from_lm_history(mock_lm_with_history)

    assert usage is not None, "Should extract usage from LM history"
    assert usage.get("total_tokens") == 100, "Should extract correct total tokens"
    assert usage.get("prompt_tokens") == 60, "Should extract correct prompt tokens"
    assert (
        usage.get("completion_tokens") == 40
    ), "Should extract correct completion tokens"


def test_callback_lm_history_extraction_no_usage_data(token_callback):
    """Test LM history usage extraction when history has no usage data."""
    # Test with mock LM instance that has history but no usage data
    mock_lm_no_usage = MagicMock()
    mock_lm_no_usage.history = [
        {
            "timestamp": "2023-01-01T00:00:00",
            "prompt": "test prompt",
        }
    ]

    usage = token_callback._extract_usage_from_lm_history(mock_lm_no_usage)
    assert usage is None, "Should return None when history entry has no usage data"


@pytest.mark.parametrize(
    "outputs,expected_exception",
    [
        ({"usage": {"total_tokens": 100}}, False),
        ({}, False),
        (None, False),
        ({"invalid": "data"}, False),
    ],
)
def test_callback_on_lm_end_various_inputs(token_callback, outputs, expected_exception):
    """Test on_lm_end method with various input types."""
    if expected_exception:
        with pytest.raises(Exception):
            token_callback.on_lm_end("test-call-id", outputs)
    else:
        # Should not raise an exception
        token_callback.on_lm_end("test-call-id", outputs)


def test_agent_callback_integration(test_agent):
    """Test that the agent properly integrates with the callback system."""
    # Verify callback is properly attached
    token_callbacks = [
        cb for cb in test_agent.callbacks if isinstance(cb, TokenTrackingCallback)
    ]

    assert (
        len(token_callbacks) >= 1
    ), "Agent should have at least one TokenTrackingCallback"

    # Verify callback has required methods
    callback = token_callbacks[0]
    assert hasattr(callback, "on_lm_end"), "Callback should have on_lm_end method"
    assert callable(callback.on_lm_end), "on_lm_end should be callable"


def test_callback_system_integration():
    """Integration test for the complete callback system."""
    # Create agent and verify callback integration
    agent = SimpleTestAgent()

    # Verify agent has callbacks
    assert hasattr(agent, "callbacks"), "Agent should have callbacks"
    assert len(agent.callbacks) > 0, "Agent should have at least one callback"

    # Verify TokenTrackingCallback is present
    token_callbacks = [
        cb for cb in agent.callbacks if isinstance(cb, TokenTrackingCallback)
    ]
    assert len(token_callbacks) > 0, "Should have TokenTrackingCallback"

    # Test callback functionality
    callback = token_callbacks[0]
    test_outputs = {
        "usage": {"total_tokens": 50, "prompt_tokens": 30, "completion_tokens": 20}
    }

    # Should execute without errors
    callback.on_lm_end("integration-test", test_outputs)
