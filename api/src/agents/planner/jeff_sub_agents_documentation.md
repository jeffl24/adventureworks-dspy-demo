# Sub Agents Documentation

## Overview
This file (`api/src/agents/planner/sub_agents.py`) contains specialized agent implementations for handling various aspects of query processing in an agentic AI system. The agents are built using the DSPy framework and handle clarification, fact lookup, fact learning, and query reformulation.

---

## Table of Contents
1. [Imports](#imports)
2. [DSPy Signatures](#dspy-signatures)
3. [Agent Classes](#agent-classes)
4. [Workflow & Architecture](#workflow--architecture)

---

## Imports

### Standard Library Imports
```python
import asyncio
import logging
from typing import Optional
```
- **asyncio**: Enables asynchronous programming for non-blocking operations
- **logging**: Provides logging capabilities for debugging and monitoring
- **Optional**: Type hint for optional parameters

### Third-Party Imports
```python
import dspy
```
- **dspy**: Framework for building declarative language model programs with signatures and modules

### Internal Imports
```python
from src.db.db import AsyncSessionLocal
from src.app_config.environment import (...)
from src.agents.agent_base.agent import DSPyAgentBase, AgentPrediction
from src.agents.agent_base.logging_utils import log_agent_method
```
- **AsyncSessionLocal**: Database session factory for async database operations
- **Environment configs**: Configuration variables for LLM models, caching, and feature flags
- **DSPyAgentBase**: Base class for all DSPy agents
- **AgentPrediction**: Standard response object for agent predictions
- **log_agent_method**: Decorator for logging agent method calls

### Conditional Imports
```python
if ENABLE_FACT_SYSTEM:
    from src.services.embedding_service import get_embedding_service
    from src.db.models import FactLearningQueue
```
- Only imports fact-related services if the fact system is enabled
- **get_embedding_service**: Service for creating and searching embeddings
- **FactLearningQueue**: Database model for queued facts pending review

---

## DSPy Signatures

DSPy Signatures define the input/output schema and instructions for language model prompts. They act as structured interfaces for LLM interactions.

### 1. ClarificationSignature

**Location**: Lines 25-40

**Purpose**: Generates clarifying questions for ambiguous user queries.

```python
class ClarificationSignature(dspy.Signature):
    """Generate 1 or 2 clarifying questions for ambiguous user questions."""
```

#### Docstring Instructions
- If user mentions a time span without timezone → clarify timezone
- If user requests charts/plots → inform system can't produce them yet
- Be concise, don't overwhelm with questions

#### Fields

| Field | Type | Description |
|-------|------|-------------|
| `current_question` | InputField | The question that the user asked |
| `reasoning` | OutputField | Reasoning for the clarification decision |
| `needs_clarification` | OutputField (bool) | Whether the question needs user clarification |
| `message_to_user` | OutputField | Complete formatted message with all clarifying questions |

---

### 2. QueryReformulationSignature

**Location**: Lines 43-50

**Purpose**: Reformulates user questions based on chat history to make them more specific and searchable.

```python
class QueryReformulationSignature(dspy.Signature):
    """Reformulate a user's question based on chat history."""
```

#### Fields

| Field | Type | Description |
|-------|------|-------------|
| `chat_history` | InputField (list[str]) | Previous conversation messages |
| `input` | InputField | Current user question |
| `reformulated_query` | OutputField | Reformulated query incorporating chat context |

**Use Case**: Converts "What about last month?" to "What were the sales metrics for November 2024?"

---

### 3. FactLookupSignature

**Location**: Lines 53-60

**Purpose**: Looks up relevant facts for a given question.

```python
class FactLookupSignature(dspy.Signature):
    """Look up relevant facts for the question"""
```

#### Fields

| Field | Type | Description |
|-------|------|-------------|
| `question` | InputField | The question to find facts for |
| `relevant_facts` | OutputField | Relevant facts found |
| `fact_sources` | OutputField | Sources of the facts |
| `confidence` | OutputField | Confidence level in the facts |

**Note**: This signature is defined but not actively used in the current FactAgent implementation, which uses semantic search directly.

---

### 4. FactLearnerSignature

**Location**: Lines 63-78

**Purpose**: Identifies and queues new facts for expert review.

```python
class FactLearnerSignature(dspy.Signature):
    """Identify and queue new facts for expert review."""
```

#### Docstring Instructions
- Extract **atomic** facts (self-contained and irreducible)
- Focus on **system behavior** facts that generalize across time
- Focus on facts helpful for **analysis**
- **Avoid** facts related to specific events

#### Fields

| Field | Type | Description |
|-------|------|-------------|
| `question` | InputField | The question being processed |
| `previous_results` | InputField | Everything found so far in the query process |
| `reasoning` | OutputField | Thinking about whether new facts exist |
| `new_facts_detected` | OutputField (bool) | Whether new facts were detected |
| `facts_list` | OutputField | Newline-separated list of new facts |

**Example Output Format**:
```
A fact about the system
a separate unrelated fact about the system
```

---

## Agent Classes

### 1. ClarificationAgent

**Location**: Lines 81-145

**Purpose**: Determines if a user's question needs clarification and generates appropriate clarifying questions.

#### Class Methods

##### `get_description()` (Lines 84-87)
```python
@classmethod
def get_description(cls) -> str:
    return "Considering asking for clarification..."
```
- **Purpose**: Returns user-facing description shown during agent execution
- **Returns**: String describing what the agent is doing

#### Instance Methods

##### `__init__()` (Lines 89-98)
```python
def __init__(self):
    super().__init__()
    self._lm = dspy.LM(...)
    self.predictor = dspy.ChainOfThought(ClarificationSignature)
```
- **Purpose**: Initializes the agent with a language model and predictor
- **Language Model Config**:
  - Model: From `QUERY_HANDLING_LLM_MODEL_ID`
  - Max tokens: From `QUERY_HANDLING_MAX_TOKEN_COUNT`
  - Temperature: From `QUERY_HANDLING_MODEL_TEMPERATURE`
  - Caching: Enabled if `ENABLE_DSPY_CACHE` is true
- **Predictor**: ChainOfThought wrapper around `ClarificationSignature`

##### `lm` property (Lines 100-103)
```python
@property
def lm(self):
    return self._lm
```
- **Purpose**: Getter for the language model instance
- **Returns**: The configured DSPy language model

##### `aforward()` (Lines 105-145)
```python
@log_agent_method
async def aforward(self, context) -> AgentPrediction:
```
- **Purpose**: Main async execution method for clarification logic
- **Decorator**: `@log_agent_method` for automatic logging
- **Parameters**: `context` object containing `current_question` and `session_id`
- **Returns**: `AgentPrediction` object

**Execution Flow**:
1. Logs current question and session ID (lines 108-109)
2. Calls ChainOfThought predictor with question (lines 113-116)
3. Checks if clarification is needed (line 120)
4. If clarification needed (lines 120-129):
   - Returns prediction with `needs_user_input=True`
   - Includes message to user
5. If no clarification needed (lines 130-137):
   - Returns prediction with summary
6. Exception handling (lines 139-145):
   - Logs error with stack trace
   - Returns failed prediction with error message

---

### 2. FactAgent

**Location**: Lines 148-239

**Purpose**: Looks up relevant facts using semantic search on stored embeddings.

#### Class Methods

##### `get_description()` (Lines 151-154)
```python
@classmethod
def get_description(cls) -> str:
    return "Looking up relevant facts..."
```

#### Instance Methods

##### `__init__()` (Lines 156-165)
```python
def __init__(self):
    super().__init__()
    self._lm = dspy.LM(...)
    self.predictor = dspy.ChainOfThought(FactLookupSignature)
```
- Similar configuration to ClarificationAgent
- Note: The predictor is created but not used in current implementation

##### `lm` property (Lines 167-170)
```python
@property
def lm(self):
    return self._lm
```

##### `aforward()` (Lines 172-239)
```python
@log_agent_method
async def aforward(self, context) -> AgentPrediction:
```
- **Purpose**: Execute fact lookup using semantic search
- **Parameters**: `context` with `current_question`
- **Returns**: `AgentPrediction` with retrieved facts

**Execution Flow**:

1. **Check if fact system enabled** (lines 178-184):
   - If disabled, returns early with empty result

2. **Get embedding service** (lines 186-188):
   - Retrieves the singleton embedding service

3. **Database session** (lines 191-231):
   - Creates async database session using `AsyncSessionLocal()`

4. **Semantic search** (lines 192-199):
   - Searches for similar facts using embeddings
   - Parameters:
     - `limit=25`: Return up to 25 facts
     - `threshold=0.7`: Minimum similarity score (0-1 scale)

5. **Process results** (lines 201-223):
   - If facts found:
     - Logs count and top similarity scores
     - Formats facts as bullet list
     - Returns prediction with `retrieved_facts`
   - If no facts found (lines 224-231):
     - Returns prediction with `facts_found=0`

6. **Exception handling** (lines 233-239):
   - Catches and logs errors
   - Returns failed prediction

**Key Features**:
- Uses **vector similarity search** instead of keyword matching
- Returns similarity scores for debugging
- Formats results as simple bullet list
- Designed for retrieval augmented generation (RAG)

---

### 3. FactLearnerAgent

**Location**: Lines 242-432

**Purpose**: Identifies new facts from query results and queues them for expert review with duplicate detection.

#### Class Methods

##### `get_description()` (Lines 245-248)
```python
@classmethod
def get_description(cls) -> str:
    return "I think I noticed a pattern. Determining if we should remember it..."
```

#### Instance Methods

##### `__init__()` (Lines 250-259)
```python
def __init__(self):
    super().__init__()
    self._lm = dspy.LM(...)
    self.predictor = dspy.ChainOfThought(FactLearnerSignature)
```

##### `lm` property (Lines 261-264)
```python
@property
def lm(self):
    return self._lm
```

##### `aforward()` (Lines 266-432)
```python
@log_agent_method
async def aforward(self, context) -> AgentPrediction:
```
- **Purpose**: Execute fact learning with duplicate detection and queue management
- **Parameters**: `context` with `current_question`, `step_results`, `session_id`
- **Returns**: `AgentPrediction` with processing statistics

**Execution Flow**:

1. **Check if fact system enabled** (lines 273-279):
   - Returns early if disabled

2. **LLM fact detection** (lines 282-288):
   - Uses ChainOfThought predictor to analyze if new facts exist
   - Passes question and previous results to LLM

3. **Parse facts if detected** (lines 292-314):
   - Checks if LLM detected new facts
   - Splits `facts_list` by newlines
   - Cleans and validates each fact line
   - Returns early if no valid facts

4. **Duplicate detection loop** (lines 318-381):
   - Gets embedding service for similarity search
   - For each fact:

     a. **Check existing facts** (lines 329-334):
        - Searches for similar facts with `threshold=0.9`
        - High threshold ensures only very similar facts flagged

     b. **Check queue** (lines 336-344):
        - Searches for similar items already in learning queue
        - Prevents duplicate queue entries

     c. **Handle duplicates** (lines 346-361):
        - If similar facts or queue items found:
          - Logs duplicate information
          - Skips adding to queue
          - Continues to next fact

     d. **Add new fact** (lines 363-380):
        - Creates queue item with embedding
        - Stores source context:
          - Session ID
          - Original question
          - Results that led to fact discovery
        - Commits to database
        - Logs success

5. **Create summary** (lines 383-418):
   - Reports facts added and duplicates skipped
   - Returns prediction with:
     - `facts_processed`: Count of new facts
     - `duplicates_skipped`: Count of duplicates
     - Detailed summary message

6. **Handle no facts case** (lines 420-424):
   - Returns prediction indicating no facts detected

7. **Exception handling** (lines 426-432):
   - Catches and logs errors
   - Returns failed prediction

**Key Features**:
- **Two-stage duplicate detection**: Checks both approved facts and pending queue
- **Embedding-based similarity**: Uses semantic similarity, not exact matching
- **High similarity threshold (0.9)**: Only very similar facts considered duplicates
- **Atomic fact extraction**: LLM trained to extract self-contained facts
- **Human-in-the-loop**: Facts queued for expert review before approval
- **Source tracking**: Maintains provenance of each discovered fact

---

### 4. QueryReformulationAgent

**Location**: Lines 435-496

**Purpose**: Reformulates user queries based on chat history to make them more specific and contextual.

#### Class Methods

##### `get_description()` (Lines 438-441)
```python
@classmethod
def get_description(cls) -> str:
    return "Rewording the user's message a bit..."
```

#### Instance Methods

##### `__init__()` (Lines 443-451)
```python
def __init__(self):
    self.lm = dspy.LM(...)
    self.predictor = dspy.ChainOfThought(QueryReformulationSignature)
```
- **Note**: Inherits from `dspy.Module`, not `DSPyAgentBase`
- Similar LLM configuration to other agents

##### `reformulate_query()` (Lines 453-477)
```python
async def reformulate_query(self, input_query: str, chat_history: list[str]) -> str:
```
- **Purpose**: High-level method to reformulate a query
- **Parameters**:
  - `input_query`: Current user question
  - `chat_history`: List of previous conversation messages
- **Returns**: Reformulated query string (or original if no change)

**Execution Flow**:
1. Creates agent-specific logger (line 455)
2. Logs input query and history length (lines 456-458)
3. Calls `aforward()` to get reformulation (line 461)
4. Checks if reformulation differs from original (line 464):
   - If different: logs change and returns reformulated version
   - If same: returns original query
5. Exception handling (lines 475-477):
   - Returns original query on error (fail-safe behavior)

##### `aforward()` (Lines 479-487)
```python
async def aforward(self, input_query: str, chat_history: list[str]) -> dspy.Prediction:
```
- **Purpose**: Internal async method that calls the predictor
- **Parameters**: Input query and chat history
- **Returns**: DSPy Prediction object with `reformulated_query`

**Execution Flow**:
1. Creates DSPy context with language model
2. Calls predictor with input and chat history
3. Returns raw prediction

##### `forward()` (Lines 489-495)
```python
def forward(self, question: str, chat_history: Optional[str] = None) -> AgentPrediction:
```
- **Purpose**: Synchronous wrapper for evaluation/optimization
- **Note**: Uses `asyncio.run()` to execute async method synchronously
- **Use Case**: Required for DSPy optimization and evaluation pipelines

**Key Features**:
- **Context-aware reformulation**: Incorporates conversation history
- **Fail-safe design**: Returns original query on error
- **Detailed logging**: Tracks reformulation changes
- **Synchronous compatibility**: Supports both async and sync usage

---

## Workflow & Architecture

### Agent Execution Pipeline

The sub-agents work together in a coordinated pipeline within the main planner:

```
User Query
    ↓
[1] ClarificationAgent
    ↓ (if no clarification needed)
[2] QueryReformulationAgent (if chat history exists)
    ↓
[3] FactAgent (lookup relevant facts)
    ↓
[Main Query Processing]
    ↓
[4] FactLearnerAgent (extract new facts from results)
    ↓
Final Response
```

### 1. Clarification Phase
- **Agent**: ClarificationAgent
- **Input**: Raw user question
- **Decision**: Does the question need clarification?
- **Output**: Either clarifying questions (pauses flow) or proceeds

### 2. Reformulation Phase
- **Agent**: QueryReformulationAgent
- **Input**: User question + chat history
- **Decision**: Can the query be made more specific?
- **Output**: Enhanced query with context

### 3. Fact Retrieval Phase
- **Agent**: FactAgent
- **Input**: Current question
- **Process**: Semantic search over fact database
- **Output**: Relevant facts to augment query processing

### 4. Fact Learning Phase
- **Agent**: FactLearnerAgent
- **Input**: Question + all results from query processing
- **Process**: Extract patterns, check duplicates, queue for review
- **Output**: New facts added to learning queue

---

## Design Patterns

### 1. Base Class Inheritance
Most agents inherit from `DSPyAgentBase` which provides:
- Standardized logging
- Common initialization
- `AgentPrediction` return format
- Error handling patterns

**Exception**: `QueryReformulationAgent` inherits from `dspy.Module` for optimization compatibility.

### 2. Async-First Design
All agents use `async/await` for:
- Non-blocking database operations
- Concurrent LLM calls
- Efficient resource utilization

### 3. Configuration-Driven
All agents read configuration from environment:
- `QUERY_HANDLING_LLM_MODEL_ID`: Which model to use
- `QUERY_HANDLING_MAX_TOKEN_COUNT`: Token limit
- `QUERY_HANDLING_MODEL_TEMPERATURE`: Randomness level
- `ENABLE_DSPY_CACHE`: Whether to cache LLM responses
- `ENABLE_FACT_SYSTEM`: Feature flag for fact system

### 4. Structured Logging
Every agent implements detailed logging:
- Info level: High-level decisions and outcomes
- Debug level: Detailed execution flow, inputs, outputs
- Error level: Exceptions with stack traces

**Example**:
```python
self.logger.info(f"Found {len(similar_facts)} relevant facts")
self.logger.debug(f"Top similarity scores: {', '.join(top_scores)}")
self.logger.error(f"Error in fact agent: {e}", exc_info=True)
```

### 5. Fail-Safe Error Handling
All agents handle errors gracefully:
- Catch exceptions at method level
- Log full stack traces
- Return structured error predictions
- Don't crash the overall system

### 6. Duplicate Detection Strategy
FactLearnerAgent uses a two-pronged approach:
- **Semantic similarity**: Vector embeddings, not exact string matching
- **Dual checking**: Searches both approved facts and pending queue
- **High threshold (0.9)**: Conservative to avoid false positives
- **Human review**: Queue system allows experts to verify

---

## Database Integration

### Fact System Tables

#### 1. Facts Table (referenced via embedding_service)
- Stores approved facts
- Includes embeddings for semantic search
- Used by FactAgent for retrieval

#### 2. FactLearningQueue Table
- Stores facts pending expert review
- Fields:
  - `fact_text`: The proposed fact
  - `source_session_id`: Where it was discovered
  - `source_context`: Question and results that led to discovery
  - `status`: "pending", "approved", "rejected"
  - Embedding vector for duplicate detection

### Database Sessions
Uses SQLAlchemy async sessions:
```python
async with AsyncSessionLocal() as session:
    # Database operations
    await session.commit()
```

---

## Key Algorithms

### Semantic Similarity Search
Used by FactAgent and FactLearnerAgent:

1. **Embedding Generation**:
   - Text → Vector (e.g., 768 or 1536 dimensions)
   - Uses embedding model (OpenAI, Sentence Transformers, etc.)

2. **Similarity Calculation**:
   - Typically cosine similarity: `cos(θ) = (A·B) / (||A|| × ||B||)`
   - Returns score between -1 and 1 (usually 0 to 1 for normalized vectors)

3. **Threshold Filtering**:
   - 0.7 threshold for retrieval: Moderately similar
   - 0.9 threshold for duplicates: Very similar
   - Higher threshold = stricter matching

### Chain of Thought Prompting
All agents use `dspy.ChainOfThought`:
- Prompts LLM to show reasoning before answering
- Improves accuracy for complex decisions
- Format:
  ```
  Question: [input]

  Reasoning: [LLM shows its work]

  Answer: [LLM provides structured output]
  ```

---

## Performance Considerations

### Caching
When `ENABLE_DSPY_CACHE=True`:
- LLM responses cached in memory
- Identical prompts return cached results
- Reduces API calls and latency
- Useful for development and testing

### Batch Processing
FactLearnerAgent processes multiple facts in single database session:
- Reduces connection overhead
- Atomic commits for data consistency

### Parallel Opportunities
Agents could potentially run in parallel:
- ClarificationAgent and FactAgent are independent
- FactLearnerAgent must run after main processing

---

## Error Handling Patterns

### Pattern 1: Early Return for Disabled Features
```python
if not ENABLE_FACT_SYSTEM:
    return AgentPrediction(
        success=True,
        summary="Fact system disabled",
    )
```

### Pattern 2: Try-Except with Structured Error
```python
try:
    # Agent logic
    return AgentPrediction(...)
except Exception as e:
    self.logger.error(f"Error: {e}", exc_info=True)
    return AgentPrediction(
        success=False,
        error=str(e),
        summary=f"Agent error: {str(e)}",
    )
```

### Pattern 3: Graceful Degradation
QueryReformulationAgent returns original query on error:
```python
except Exception as e:
    agent_logger.error(f"Error in query reformulation: {e}")
    return input_query  # Fail-safe
```

---

## Testing Considerations

### Unit Testing
Each agent can be tested independently:
```python
agent = ClarificationAgent()
context = MockContext(current_question="What is X?")
result = await agent.aforward(context)
assert result.needs_clarification == expected_value
```

### Integration Testing
Test agent pipeline:
```python
# Test clarification → reformulation → fact lookup flow
clarification_result = await clarification_agent.aforward(context)
if not clarification_result.needs_user_input:
    reformulated = await reformulation_agent.reformulate_query(...)
    facts = await fact_agent.aforward(reformulated_context)
```

### Mocking Strategies
- Mock DSPy LM for predictable responses
- Mock database sessions for fact operations
- Mock embedding service for similarity searches

---

## Future Enhancement Opportunities

### 1. Adaptive Thresholds
Currently hardcoded at 0.7 and 0.9. Could be:
- User-configurable
- Dynamically adjusted based on fact volume
- Different per domain/topic

### 2. Fact Versioning
Track fact updates over time:
- Mark outdated facts
- Version history
- Temporal validity

### 3. Multi-Model Support
Different models for different agents:
- Fast model for clarification
- Powerful model for fact learning
- Specialized model for reformulation

### 4. Fact Clustering
Group related facts:
- Topic modeling
- Hierarchical organization
- Improved retrieval precision

### 5. Active Learning
Prioritize facts for expert review:
- Confidence scoring
- Impact estimation
- Review queue prioritization

---

## Summary

This file implements a sophisticated multi-agent system for intelligent query processing:

1. **ClarificationAgent**: Ensures user intent is clear before processing
2. **QueryReformulationAgent**: Enhances queries with conversation context
3. **FactAgent**: Retrieves relevant knowledge via semantic search
4. **FactLearnerAgent**: Continuously learns and expands knowledge base

**Key Strengths**:
- Modular, reusable agent design
- Semantic understanding via embeddings
- Duplicate prevention
- Human-in-the-loop fact learning
- Comprehensive error handling
- Detailed logging for debugging

**Architecture Philosophy**:
- Each agent has a single, well-defined responsibility
- Agents communicate via structured predictions
- Fail-safe design prevents cascade failures
- Configuration-driven for flexibility
- Async-first for performance

This system represents a production-ready implementation of retrieval-augmented generation (RAG) with continuous learning capabilities.