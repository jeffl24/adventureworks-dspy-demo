# Beginner's Guide to `planner.py` - Structure & Logic

Let me break down this file like you're learning Python for the first time. I'll explain what each part does and why it exists.

---

## 📚 **File Overview**

Think of `planner.py` as a **project manager** for answering user questions. Just like a project manager decides which team member should handle each task, this planner decides which "agent" (specialized helper) should handle each part of a user's question.

---

## 🏗️ **Part 1: The Building Blocks (Lines 1-33)**

### **Imports (Lines 1-15)**
```python
import logging
import time
from typing import Any, Optional
from dataclasses import field
from pydantic import BaseModel
```

**What it means:**
- `logging`: Used to record what's happening (like a diary for the code)
- `time`: Used to track when things happen (timestamps)
- `typing`: Helps specify what type of data we expect (strings, numbers, etc.)
- `pydantic`: A tool for creating data structures with validation

### **PlannerContext Class (Lines 18-32)**

```python
class PlannerContext(BaseModel):
    """Lightweight context for planner decisions"""

    original_question: str
    current_question: str
    current_answer: str = ""
    chat_history: str = ""
    step_results: list[dict[str, Any]] = field(default_factory=list)
    # ... more fields
```

**Think of this as a "Backpack" that the planner carries around:**

- **`original_question`**: The user's original question (never changes)
- **`current_question`**: Might be reworded for clarity
- **`current_answer`**: The best answer we have so far (gets updated)
- **`chat_history`**: Previous conversation messages
- **`step_results`**: A list of what each agent has done so far
- **`max_steps`**: Maximum number of agents we can call (default: 5)
- **`current_step`**: Which step we're on now (1, 2, 3, etc.)
- **`status`**: Is it "active", "completed", "error", or "needs_clarification"?

**Why do we need this?**
As the planner works through a question, it needs to remember:
- What the user asked
- What we've learned so far
- What agents have already run
- Whether we're done or need more work

---

## 🎯 **Part 2: The Planner Class - The Boss (Lines 35-78)**

### **Initialization: Setting Up the Planner (Lines 46-78)**

```python
def __init__(self, session_id="", chat_history="", background_tasks=None, request_config=None):
    super().__init__()  # Set up parent class

    # Save the parameters
    self.session_id = session_id
    self.chat_history = chat_history
    self.background_tasks = background_tasks

    # Load configuration
    planner_config = load_planner_config()
    self.max_steps = planner_config.get("stepsLimit", MAX_PLANNING_TURNS)

    # Set up the agent registry (our team of workers)
    self.agent_registry = AgentRegistry()

    # Set up the decision maker (who decides which agent to use)
    self.decision_maker = AgentSelector(
        AgentSelectorSignature,
        self.agent_registry.get_available_actions()
    )
```

**What's happening:**

1. **Session ID**: A unique identifier for this conversation
2. **Chat History**: Previous messages in the conversation
3. **Max Steps**: How many times can we call agents? (Default: 5)
4. **Agent Registry**: A "phonebook" of all available agents (SQL agent, clarification agent, etc.)
5. **Decision Maker**: An AI that decides which agent should run next

**Real-world analogy:**
Imagine you're organizing a birthday party:
- **session_id** = Party ID
- **chat_history** = Previous planning discussions
- **agent_registry** = Contact list (caterer, DJ, decorator)
- **decision_maker** = You deciding who to call next

---

## 🚀 **Part 3: The Main Function - `aforward()` (Lines 85-400)**

This is the heart of the planner. It's called `aforward` because it's an **async forward** function (can do multiple things at once).

### **Step 1: Setup (Lines 98-158)**

```python
# Emit planning start event
self.emit_status({
    "answer": "🤔 Starting multi-turn planning...",
    "type": "planning_start",
})

# Reformulate the question if needed
reformulated_question = await self._reformulate_query_if_needed(question, context)

# Create the planner's backpack (context)
planner_context = PlannerContext(
    original_question=question,
    current_question=reformulated_question,
    chat_history=chat_history,
)
```

**What's happening:**
1. **Emit Status**: Send a message to the UI saying "I'm starting to work on this"
2. **Reformulate**: If there's chat history, reword the question to be clearer
   - Example: User says "What about yesterday?" → Reformulated: "What was the system performance on 2024-11-17?"
3. **Create Context**: Pack the backpack with all the info we need

---

### **Step 2: The Main Loop - Where the Magic Happens (Lines 160-313)**

```python
while planner_context.current_step < self.max_steps:
    planner_context.current_step += 1

    # 1. Make decision about next action
    decision = await self.decision_maker.acall(planner_context)

    # 2. Update current answer
    planner_context.current_answer = decision.updated_answer

    # 3. Check if we should stop
    should_stop = decision.should_stop
    next_action = decision.next_action

    if should_stop:
        break  # We're done!

    # 4. Execute the chosen agent
    agent_response = await self._execute_action(next_action, planner_context)

    # 5. Save the results
    planner_context.step_results.append({
        "step": planner_context.current_step,
        "action": next_action,
        "agent_response": agent_response,
    })

    # 6. Check if user input is needed
    if agent_response.needs_user_input:
        return "I need clarification..."
```

**Let me break this down step by step:**

#### **Sub-step 1: Ask the Decision Maker (Line 167)**
```python
decision = await self.decision_maker.acall(planner_context)
```

The decision maker (an AI) looks at:
- The user's question
- What we've done so far
- What agents are available

Then it decides:
- **`should_stop`**: Are we done? (True/False)
- **`next_action`**: Which agent should run next? ("sql", "clarification", etc.)
- **`updated_answer`**: Best answer so far
- **`reasoning`**: Why it made this decision

#### **Sub-step 2: Update the Answer (Lines 170-172)**
```python
planner_context.current_answer = decision.updated_answer
```

As we learn more, we update our best answer so far.

#### **Sub-step 3: Check if We Should Stop (Lines 174-202)**
```python
if should_stop:
    # Special rule: MUST run at least 1 agent
    if planner_context.current_step == 1:
        should_stop = False  # Keep going!
        next_action = "clarification"  # Default action
    else:
        break  # OK to stop after step 1
```

**Why this rule?**
The planner always wants to do at least SOME work. If the AI says "stop" immediately, we force it to run at least one agent.

#### **Sub-step 4: Create a Planning Step Record (Lines 204-225)**
```python
step = PlanningStep(
    id=f"{next_action}-{current_step}-{timestamp}",
    agent_name=next_action,
    agent_description="What this agent does",
    selection_reasoning="Why we chose this agent",
    status="in_progress",
    step_number=current_step,
)

# Tell the UI what we're doing
self.emit_status({
    "type": "agent_selected",
    "agent_name": next_action,
    "agent_description": "SQL Agent is analyzing...",
})
```

**What's this?**
We create a record of what we're about to do and send a status update to the user interface (UI) so the user can see progress in real-time.

#### **Sub-step 5: Execute the Agent (Lines 227-230)**
```python
agent_response = await self._execute_action(next_action, planner_context)
```

This runs the actual agent! For example:
- If `next_action = "sql"`, it runs the SQL agent to query the database
- If `next_action = "clarification"`, it asks the user for more info

#### **Sub-step 6: Save and Update (Lines 232-261)**
```python
# Update the step record
step.status = "completed" if agent_response.success else "error"
step.results_summary = agent_response.summary
step.agent_answer = agent_response.agent_answer

# Emit completion event
self.emit_status({
    "type": "agent_completed",
    "success": agent_response.success,
    "agent_answer": agent_response.agent_answer,
})

# Save to context
planner_context.step_results.append({
    "step": current_step,
    "action": next_action,
    "agent_response": agent_response,
})
```

**What's happening:**
1. Mark the step as "completed" or "error"
2. Tell the UI the agent is done
3. Save the results in our backpack (context)

#### **Sub-step 7: Special Handling (Lines 263-312)**

**Handle Facts (Lines 263-272):**
```python
if next_action == "fact" and agent_response.success:
    planner_context.retrieved_facts = agent_response.retrieved_facts
```
If we retrieved facts, save them for later use.

**Handle Clarification Needed (Lines 274-305):**
```python
if agent_response.needs_user_input:
    return AgentPrediction(
        success=True,
        agent_answer="I need some clarification..."
    )
```
If the agent needs user input, stop planning and return the clarification questions.

**Handle Errors (Lines 307-312):**
```python
if agent_response.error:
    break  # Stop the loop
```
If something went wrong, stop trying.

---

### **Step 3: Wrap Up and Return (Lines 314-400)**

After the loop ends, we need to clean up and return the final answer.

#### **Success Path (Lines 314-367)**
```python
# Mark as completed
planning_session.status = "completed"
planning_session.end_time = int(time.time() * 1000)

# Queue background tasks (like learning new facts)
if self.background_tasks:
    self.background_tasks.add_task(trigger_fact_learning_with_retry, ...)

# Tell the UI we're done
self.emit_status({
    "type": "planning_complete",
    "planning_complete": True,
})

# Return the final answer
return AgentPrediction(
    success=True,
    agent_answer=final_answer,
    summary=f"Planning completed in {current_step} steps",
)
```

**What's happening:**
1. Mark the session as complete
2. Optionally queue background tasks (learning from this session)
3. Tell the UI we're done
4. Return the final answer to the user

#### **Error Path (Lines 369-400)**
```python
except Exception as e:
    planning_session.status = "error"
    return AgentPrediction(
        success=False,
        agent_answer="An error occurred...",
        error=str(e),
    )
```

If anything goes wrong anywhere, catch the error and return a friendly message.

---

## 🛠️ **Part 4: Helper Functions (Lines 402-488)**

### **`_execute_action()` (Lines 402-432)**

```python
async def _execute_action(self, action: str, context: PlannerContext) -> AgentPrediction:
    # Get the agent from our registry
    agent = self.agent_registry.get_agent(action)

    if agent:
        return await agent.acall(context)  # Run the agent
    else:
        return AgentPrediction(success=False, error=f"Unknown action: {action}")
```

**What it does:**
Looks up the agent by name and runs it. Like looking up a phone number and making a call.

### **`_get_agent_description()` (Lines 434-436)**

```python
def _get_agent_description(self, agent_name: str) -> str:
    return self.agent_registry.get_description(agent_name)
```

Gets a friendly description of what an agent does (for the UI).

### **`_format_reasoning()` (Lines 438-447)**

```python
def _format_reasoning(self, context: PlannerContext) -> str:
    reasoning_parts = []
    for step_result in context.step_results:
        reasoning_parts.append(f"Step {step_num}: {action} - {summary}")
    return "; ".join(reasoning_parts)
```

Creates a summary of all the steps taken:
```
"Step 1: sql - Executed query; Step 2: clarification - Asked for date range"
```

### **`_reformulate_query_if_needed()` (Lines 449-487)**

```python
async def _reformulate_query_if_needed(self, question: str, context: Optional[dict]) -> str:
    if not context or not context.get("chat_history"):
        return question  # No history, return as-is

    # Use AI to reformulate based on history
    reformulated_query = await reformulation_agent.reformulate_query(
        input_query=question,
        chat_history=chat_history_list
    )

    return reformulated_query
```

**Example:**
```
History: "Show me RO A performance"
         "That's good. What about RO B?"

Original: "What about RO B?"
Reformulated: "Show me RO B performance"
```

---

## 🎬 **The Complete Flow - A Real Example**

Let's walk through a real user question:

**User asks:** "What was the recovery rate for RO A yesterday?"

### **Phase 1: Initialization**
```
1. Create planner with session_id, chat_history, etc.
2. Load agent registry (sql, clarification agents)
3. Set up decision maker
```

### **Phase 2: Planning Loop**

**Loop Iteration 1:**
```
Step 1:
- Decision Maker analyzes: "Need database query"
- Decision: should_stop=False, next_action="sql"
- Execute SQL Agent:
  * Discovers database schema
  * Generates SQL query
  * Executes query
  * Returns: "RO A recovery rate was 85% on 2024-11-17"
- Save results to context
- Updated answer: "RO A had 85% recovery rate yesterday"
```

**Loop Iteration 2:**
```
Step 2:
- Decision Maker analyzes: "We have complete data"
- Decision: should_stop=True
- Break out of loop
```

### **Phase 3: Completion**
```
1. Mark session as completed
2. Queue background fact learning
3. Emit completion status
4. Return final answer: "RO A had 85% recovery rate yesterday (85%)"
```

---

## 🧠 **Key Design Decisions & Rationale**

### **1. Why a Loop Instead of Single Agent?**

**Problem:** Some questions are complex and need multiple steps.

**Solution:** Use a loop that can call up to 5 agents.

**Example:**
- User: "Compare RO A and RO B performance"
- Step 1: SQL agent gets RO A data
- Step 2: SQL agent gets RO B data
- Step 3: Comparison analysis

### **2. Why Use Context Object?**

**Problem:** Agents need to know what happened before them.

**Solution:** Pass a "backpack" (PlannerContext) that contains all history.

**Benefit:** Each agent can see:
- Original question
- Previous agent results
- Retrieved facts
- Chat history

### **3. Why emit_status() Everywhere?**

**Problem:** Users want to see progress, not just final answer.

**Solution:** Send status updates at every stage.

**User sees:**
```
🤔 Starting planning...
📊 SQL Agent analyzing database...
✅ SQL Agent completed
✨ Planning complete!
```

### **4. Why Force at Least 1 Agent?**

**Problem:** Decision maker might say "stop" immediately.

**Solution:** Force at least one agent to run.

**Rationale:** We should always try to do SOMETHING, not just give up immediately.

### **5. Why Background Tasks?**

**Problem:** Learning facts from conversations takes time.

**Solution:** Queue it as a background task after returning answer.

**Benefit:** User gets fast response, learning happens in background.

---

## 📊 **Data Flow Diagram**

```
User Question
     ↓
[Reformulate if needed]
     ↓
Create PlannerContext
     ↓
┌─────── Loop (max 5 times) ──────┐
│                                   │
│  Decision Maker                   │
│    ↓                              │
│  Choose Next Agent                │
│    ↓                              │
│  Execute Agent                    │
│    ↓                              │
│  Update Context                   │
│    ↓                              │
│  Check: Done? → Yes ──────────┐   │
│         ↓ No                  │   │
│    Continue Loop              │   │
│                               │   │
└───────────────────────────────┘   │
                                    ↓
                            Finalize & Return
                                    ↓
                            Final Answer to User
```

---

## 🎓 **Summary: The Big Picture**

**The Planner is like a Project Manager:**

1. **Receives** a user question
2. **Reformulates** it if needed (based on chat history)
3. **Loops** up to 5 times:
   - Asks an AI "decision maker" which agent to call next
   - Executes that agent
   - Saves the results
   - Updates the answer
   - Checks if we're done
4. **Returns** the final answer to the user
5. **Queues** background learning tasks

**Key Features:**
- ✅ Multi-step reasoning
- ✅ Real-time progress updates
- ✅ Context accumulation
- ✅ Error handling
- ✅ Clarification support
- ✅ Background learning

This design allows the system to handle complex questions that require multiple steps, while keeping the user informed every step of the way!

---

## 📍 **File Reference**

**Location:** `@api/src/agents/planner/planner.py`

**Related Files:**
- `agent_selector.py` - The AI decision maker
- `agent_registry.py` - Agent management and loading
- `sub_agents.py` - Available agents (clarification, fact, etc.)
- `agent-config.json` - Configuration for available agents
