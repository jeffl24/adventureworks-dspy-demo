# Beginner's Guide to Testing DSPy Agents

This guide explains every concept and test step by step, assuming you're new to testing.

---

## Table of Contents

1. [Testing Terminology](#testing-terminology)
3. [Step-by-Step Test Examples](#step-by-step-test-examples)
7. [Common Patterns Explained](#common-patterns-explained)
8. [Hands-On Tutorial](#hands-on-tutorial)

---

## Testing Terminology

### Basic Terms

| Term | Simple Definition | Example |
|------|-------------------|---------|
| **Test** | A piece of code that checks if another piece of code works | `test_login()` checks if login works |
| **Assert** | A statement that must be true | `assert 2 + 2 == 4` |
| **Fixture** | Reusable test setup | A fake database for all tests |
| **Mock** | A fake version of something | Fake email service (doesn't really send emails) |
| **Unit Test** | Tests one small piece | Test a single function |
| **Integration Test** | Tests multiple pieces together | Test database + API together |

### In Our DSPy Project

| DSPy Component | What We're Testing |
|----------------|-------------------|
| **Agent** | Does it make correct decisions? |
| **Signature** | Does it have the right inputs/outputs? |
| **Predictor** | Does it call the LLM correctly? |
| **Streaming** | Does data flow in real-time? |

---

### In Our DSPy Tests

We mock:
- **Language Models** (don't want to call real OpenAI API)
- **Databases** (don't want to mess with real data)
- **File systems** (don't want to create real files)

---

## Step-by-Step Test Examples

Let's walk through actual tests from our test suite!

---

### Example 1: Testing AgentPrediction (Simplest Test)

**File**: `test_agent_base.py`

```python
def test_create_success_basic():
    """Test creating a successful prediction with basic fields."""
    pred = AgentPrediction.create_success(
        prediction=dspy.Prediction(),
        agent_answer="Test answer"
    )

    assert pred.success is True
    assert pred.agent_answer == "Test answer"
    assert pred.error is None
```

**Step-by-Step Breakdown:**

1. **What are we testing?**
   - The `AgentPrediction.create_success()` method

2. **Line by line:**
   ```python
   def test_create_success_basic():
   ```
   - Function name starts with `test_` so pytest finds it
   - Name describes what we're testing

   ```python
   """Test creating a successful prediction with basic fields."""
   ```
   - Documentation string (docstring) explains the test

   ```python
   pred = AgentPrediction.create_success(
       prediction=dspy.Prediction(),
       agent_answer="Test answer"
   )
   ```
   - **Arrange + Act**: Create a successful prediction
   - `dspy.Prediction()` - Empty DSPy prediction object
   - `agent_answer="Test answer"` - The answer we want to store

   ```python
   assert pred.success is True
   ```
   - **Assert**: Check that `success` field is `True`
   - If not true, test fails ❌

   ```python
   assert pred.agent_answer == "Test answer"
   ```
   - **Assert**: Check that answer was stored correctly

   ```python
   assert pred.error is None
   ```
   - **Assert**: Check that error is `None` (no error for success)

3. **What would make this test fail?**
   - If `success` was `False`
   - If `agent_answer` was different
   - If `error` was not `None`

---

### Example 2: Testing with Mocks

**File**: `test_sql_agent.py`

```python
async def test_query_generation_success():
    """Test successful SQL query generation."""
    with patch('agents.sql_agent.sql_agent.SQLAgent') as MockAgent:
        agent = MockAgent.return_value
        agent.query_generator = Mock(return_value=dspy.Prediction(
            reasoning="Need to select from flows table",
            sql_query="SELECT rate FROM flows WHERE timestamp > NOW() - INTERVAL '1 hour'"
        ))

        result = agent.query_generator(
            question="What is the recent flow rate?",
            schema="flows table schema"
        )

        assert "SELECT" in result.sql_query
        assert "flows" in result.sql_query
```

**Step-by-Step Breakdown:**

1. **Import needed:**
   ```python
   from unittest.mock import Mock, patch
   ```

2. **The `patch` context manager:**
   ```python
   with patch('agents.sql_agent.sql_agent.SQLAgent') as MockAgent:
   ```
   - **What it does**: Replaces the real `SQLAgent` with a fake one
   - **Why**: We don't want to run the real agent (might call APIs, databases)
   - **`as MockAgent`**: Gives us access to the fake agent

3. **Setting up the mock:**
   ```python
   agent = MockAgent.return_value
   ```
   - `MockAgent` is the class
   - `MockAgent.return_value` is an instance (created when someone calls `SQLAgent()`)

   ```python
   agent.query_generator = Mock(return_value=dspy.Prediction(...))
   ```
   - Replace the `query_generator` with a mock
   - When called, it returns our fake prediction
   - The prediction has the SQL query we want to test

4. **Call the mocked method:**
   ```python
   result = agent.query_generator(
       question="What is the recent flow rate?",
       schema="flows table schema"
   )
   ```
   - This calls our MOCK, not the real query generator
   - Returns the fake prediction we set up

5. **Verify the results:**
   ```python
   assert "SELECT" in result.sql_query
   ```
   - Check that the SQL query contains "SELECT"

   ```python
   assert "flows" in result.sql_query
   ```
   - Check that it queries the "flows" table

6. **Why this is useful:**
   - Tests the logic without calling real LLMs
   - Fast (milliseconds vs seconds)
   - Deterministic (same result every time)
   - Free (no API costs)

---

### Example 3: Testing Async Functions

**File**: `test_agent_base.py`

```python
@pytest.mark.asyncio
async def test_acall_success():
    """Test async call executes successfully."""
    agent = TestAgent()
    result = await agent.acall(question="What is the temperature?")

    assert result.success is True
    assert "What is the temperature?" in result.agent_answer
    assert agent.acall_count == 1
```

**Step-by-Step Breakdown:**

1. **The `@pytest.mark.asyncio` decorator:**
   ```python
   @pytest.mark.asyncio
   ```
   - **Required** for testing async functions
   - Tells pytest: "This test uses `async/await`"

2. **The `async` keyword:**
   ```python
   async def test_acall_success():
   ```
   - Makes this an async function
   - Can use `await` inside

3. **Create test agent:**
   ```python
   agent = TestAgent()
   ```
   - `TestAgent` is a simple agent for testing (defined in the test file)

4. **Call with `await`:**
   ```python
   result = await agent.acall(question="What is the temperature?")
   ```
   - **`await`**: Wait for the async function to complete
   - Without `await`, you'd get a "coroutine" object (not the result)

5. **Assertions:**
   ```python
   assert result.success is True
   ```
   - Check it succeeded

   ```python
   assert "What is the temperature?" in result.agent_answer
   ```
   - Check the answer includes the question

   ```python
   assert agent.acall_count == 1
   ```
   - Check it was called exactly once

---

### Example 4: Using Fixtures

**File**: `test_sql_agent.py`

```python
@pytest.fixture
def mock_database_tools():
    """Mock DatabaseTools for SQL agent testing."""
    tools = Mock()
    tools.get_schema = AsyncMock(return_value={
        'tables': ['flows', 'tanks', 'sensors'],
        'columns': {
            'flows': ['id', 'rate', 'timestamp'],
            'tanks': ['id', 'level', 'capacity']
        }
    })
    tools.execute_query = AsyncMock(return_value=[
        {'id': 1, 'rate': 100.5},
        {'id': 2, 'rate': 95.3}
    ])
    return tools

# Now use the fixture in a test:
async def test_query_execution_success(mock_database_tools):
    """Test successful query execution."""
    result = await mock_database_tools.execute_query("SELECT * FROM flows")

    assert result == [
        {'id': 1, 'rate': 100.5},
        {'id': 2, 'rate': 95.3}
    ]
    assert len(result) == 2
```

**Step-by-Step Breakdown:**

1. **What is a fixture?**
   - Reusable test setup
   - Like a helper function that pytest manages
   - Defined once, used in many tests

2. **Creating the fixture:**
   ```python
   @pytest.fixture
   def mock_database_tools():
   ```
   - `@pytest.fixture` decorator marks this as a fixture
   - Name it descriptively

   ```python
   tools = Mock()
   ```
   - Create a mock object

   ```python
   tools.get_schema = AsyncMock(return_value={...})
   ```
   - Add a fake `get_schema` method
   - `AsyncMock` because it's an async function
   - `return_value` is what it returns when called

   ```python
   return tools
   ```
   - Return the mock so tests can use it

3. **Using the fixture in a test:**
   ```python
   async def test_query_execution_success(mock_database_tools):
                                           ^^^^^^^^^^^^^^^^^^^^
                                           Pytest injects the fixture here!
   ```
   - Just add the fixture name as a parameter
   - Pytest automatically calls the fixture and passes the result

4. **Why fixtures are awesome:**
   - ✅ Write setup once, use everywhere
   - ✅ Tests stay clean and focused
   - ✅ Easy to modify setup for all tests
   - ✅ Pytest handles cleanup automatically

---

### Example 5: Testing with Multiple Mocks

**File**: `test_planner.py`

```python
@pytest.mark.asyncio
async def test_planner_orchestration():
    """Test planner orchestrates multiple agent calls"""
    with patch('agents.planner.planner.AgentSelector') as mock_selector:
        # First call: route to SQL agent
        # Second call: stop
        mock_selector.return_value.aforward.side_effect = [
            dspy.Prediction(
                next_action="sql_analysis",
                should_stop=False,
                updated_answer="Analyzing database..."
            ),
            dspy.Prediction(
                next_action="none",
                should_stop=True,
                updated_answer="Final answer"
            )
        ]

        planner = Planner(max_steps=5)
        result = await planner.aforward(question="What is the temperature?")

        assert result.success is True
        assert mock_selector.return_value.aforward.call_count == 2
```

**Step-by-Step Breakdown:**

1. **Understanding `side_effect`:**
   ```python
   mock_selector.return_value.aforward.side_effect = [prediction1, prediction2]
   ```
   - **Purpose**: Return different values on each call
   - **First call**: Returns `prediction1` (route to SQL agent)
   - **Second call**: Returns `prediction2` (stop, answer complete)
   - Like a queue: each call pops the next item

2. **Why this is needed:**
   - The planner calls `aforward` multiple times
   - Each call should return something different
   - This simulates the multi-step planning process

3. **First prediction:**
   ```python
   dspy.Prediction(
       next_action="sql_analysis",  # "Go to SQL agent"
       should_stop=False,            # "Don't stop yet"
       updated_answer="Analyzing database..."
   )
   ```
   - Tells planner to run SQL agent

4. **Second prediction:**
   ```python
   dspy.Prediction(
       next_action="none",      # "No more actions"
       should_stop=True,        # "Stop now"
       updated_answer="Final answer"
   )
   ```
   - Tells planner to stop

5. **Run the planner:**
   ```python
   planner = Planner(max_steps=5)
   result = await planner.aforward(question="What is the temperature?")
   ```
   - Create planner with max 5 steps
   - Run it with a question

6. **Verify behavior:**
   ```python
   assert result.success is True
   ```
   - Check it succeeded

   ```python
   assert mock_selector.return_value.aforward.call_count == 2
   ```
   - **Very important**: Verify it was called exactly 2 times
   - Confirms the planner made 2 decisions (as we mocked)

---

## Common Patterns Explained

### Pattern 1: `assert` Statements

```python
# Check equality
assert result == 5

# Check inequality
assert result != 0

# Check type
assert isinstance(result, int)

# Check membership
assert "error" in error_message

# Check truthiness
assert result  # Result is truthy (not None, not False, not 0, not "")

# Check falsiness
assert not result  # Result is falsy

# Multiple conditions
assert result > 0 and result < 100
```

### Pattern 2: `with patch()`

```python
# Basic patch
with patch('module.ClassName') as mock_class:
    # mock_class is a fake version
    instance = mock_class.return_value  # Instance when ClassName() is called
    instance.method.return_value = "fake result"

# Patch as decorator
@patch('module.function')
def test_something(mock_function):
    mock_function.return_value = "fake result"
    # test code here

# Multiple patches
with patch('module.Class1') as mock1, \
     patch('module.Class2') as mock2:
    # Use both mocks
```

### Pattern 3: Mock Return Values

```python
# Simple return value
mock_function.return_value = "result"

# Multiple calls return different values
mock_function.side_effect = ["result1", "result2", "result3"]

# Raise an exception
mock_function.side_effect = Exception("Error!")

# Function that computes return value
def custom_return(arg):
    return arg * 2

mock_function.side_effect = custom_return
```

### Pattern 4: Mock Assertions

```python
# Was it called?
mock_function.assert_called()

# Called with specific arguments?
mock_function.assert_called_with("arg1", "arg2")

# Called exactly once?
mock_function.assert_called_once()

# How many times was it called?
assert mock_function.call_count == 3

# Was it NOT called?
mock_function.assert_not_called()

# Check all calls
assert len(mock_function.call_args_list) == 2
```

---

## Hands-On Tutorial

Let's write a test from scratch together!

### Scenario

We have a simple water tank monitor:

```python
# File: water_tank.py

class WaterTank:
    def __init__(self, capacity):
        self.capacity = capacity
        self.level = 0

    def add_water(self, amount):
        """Add water to tank."""
        if amount < 0:
            raise ValueError("Amount must be positive")

        new_level = self.level + amount
        if new_level > self.capacity:
            raise ValueError("Tank overflow!")

        self.level = new_level
        return self.level

    def get_percentage(self):
        """Get tank fill percentage."""
        return (self.level / self.capacity) * 100
```

### Step 1: Create Test File

```python
# File: test_water_tank.py

import pytest
from water_tank import WaterTank
```

### Step 2: Test Happy Path

```python
def test_add_water_success():
    """Test adding water successfully."""
    # Arrange
    tank = WaterTank(capacity=100)

    # Act
    result = tank.add_water(50)

    # Assert
    assert result == 50
    assert tank.level == 50
```

**Run it:**
```bash
pytest test_water_tank.py::test_add_water_success -v
```

### Step 3: Test Error Cases

```python
def test_add_water_negative_amount():
    """Test that negative amounts raise error."""
    # Arrange
    tank = WaterTank(capacity=100)

    # Act & Assert
    with pytest.raises(ValueError) as exc_info:
        tank.add_water(-10)

    # Check error message
    assert "positive" in str(exc_info.value)

def test_add_water_overflow():
    """Test that overflow raises error."""
    # Arrange
    tank = WaterTank(capacity=100)
    tank.level = 90

    # Act & Assert
    with pytest.raises(ValueError) as exc_info:
        tank.add_water(20)  # 90 + 20 = 110 > 100

    assert "overflow" in str(exc_info.value).lower()
```

### Step 4: Test Calculations

```python
def test_get_percentage():
    """Test percentage calculation."""
    # Arrange
    tank = WaterTank(capacity=100)
    tank.level = 75

    # Act
    percentage = tank.get_percentage()

    # Assert
    assert percentage == 75.0
    assert isinstance(percentage, float)

def test_get_percentage_empty():
    """Test percentage when empty."""
    tank = WaterTank(capacity=100)
    assert tank.get_percentage() == 0.0

def test_get_percentage_full():
    """Test percentage when full."""
    tank = WaterTank(capacity=100)
    tank.level = 100
    assert tank.get_percentage() == 100.0
```

### Step 5: Use Fixtures

```python
@pytest.fixture
def empty_tank():
    """Provide an empty tank for tests."""
    return WaterTank(capacity=100)

@pytest.fixture
def half_full_tank():
    """Provide a half-full tank for tests."""
    tank = WaterTank(capacity=100)
    tank.level = 50
    return tank

# Now use fixtures in tests
def test_with_empty_tank(empty_tank):
    """Test with empty tank fixture."""
    assert empty_tank.level == 0
    empty_tank.add_water(30)
    assert empty_tank.level == 30

def test_with_half_full_tank(half_full_tank):
    """Test with half-full tank fixture."""
    assert half_full_tank.get_percentage() == 50.0
```

### Step 6: Parametrized Tests

Test multiple scenarios with one test:

```python
@pytest.mark.parametrize("capacity,amount,expected", [
    (100, 50, 50),      # Normal case
    (200, 75, 75),      # Larger tank
    (100, 0, 0),        # Add nothing
    (50, 50, 50),       # Fill exactly
])
def test_add_water_parametrized(capacity, amount, expected):
    """Test adding water with various inputs."""
    tank = WaterTank(capacity=capacity)
    result = tank.add_water(amount)
    assert result == expected
```

**This runs 4 tests automatically!**

---

## Running Your Tests

### Basic Commands

```bash
# Run all tests
pytest

# Run specific file
pytest test_water_tank.py

# Run specific test
pytest test_water_tank.py::test_add_water_success

# Run with verbose output (see each test)
pytest -v

# Run and show print statements
pytest -s

# Stop after first failure
pytest -x

# Run last failed tests
pytest --lf
```

### Watching Output

```bash
# Run a test
pytest test_water_tank.py::test_add_water_success -v

# Output:
# test_water_tank.py::test_add_water_success PASSED [100%]
# ✅ = passed
# ❌ = failed
# s = skipped
```

---

## Common Mistakes and How to Fix Them

### Mistake 1: Forgetting `await`

```python
# ❌ Wrong
async def test_something():
    result = agent.acall(question="test")  # Missing await!
    assert result.success is True

# ✅ Correct
async def test_something():
    result = await agent.acall(question="test")
    assert result.success is True
```

### Mistake 2: Wrong Import Path in Patch

```python
# ❌ Wrong - patching where it's defined
with patch('agents.sql_agent.SQLAgent'):
    pass

# ✅ Correct - patching where it's used
with patch('agents.planner.planner.SQLAgent'):
    pass
```

### Mistake 3: Not Setting Return Value

```python
# ❌ Wrong - mock returns a Mock object
mock_function = Mock()
result = mock_function()  # result is a Mock, not what we want

# ✅ Correct - set return value
mock_function = Mock(return_value="expected result")
result = mock_function()  # result is "expected result"
```

### Mistake 4: Testing Too Much in One Test

```python
# ❌ Wrong - testing multiple things
def test_everything():
    assert function1() == "result1"
    assert function2() == "result2"
    assert function3() == "result3"
    # If one fails, we don't know which one!

# ✅ Correct - one test per thing
def test_function1():
    assert function1() == "result1"

def test_function2():
    assert function2() == "result2"

def test_function3():
    assert function3() == "result3"
```

---

## Practice Exercises

### Exercise 1: Write Your First Test

Test this function:

```python
def greet(name):
    """Return a greeting."""
    return f"Hello, {name}!"
```

**Your test:**
```python
def test_greet():
    # Your code here
    pass
```

<details>
<summary>Solution</summary>

```python
def test_greet():
    result = greet("Alice")
    assert result == "Hello, Alice!"
    assert "Alice" in result
```
</details>

### Exercise 2: Test Error Handling

Test this function:

```python
def divide(a, b):
    """Divide a by b."""
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b
```

**Your test:**
```python
def test_divide_by_zero():
    # Your code here
    pass
```

<details>
<summary>Solution</summary>

```python
def test_divide_by_zero():
    with pytest.raises(ValueError) as exc_info:
        divide(10, 0)
    assert "Cannot divide by zero" in str(exc_info.value)
```
</details>

### Exercise 3: Use a Fixture

Create a fixture and use it:

```python
@pytest.fixture
def sample_user():
    # Your code here
    pass

def test_user_name(sample_user):
    # Your code here
    pass
```

<details>
<summary>Solution</summary>

```python
@pytest.fixture
def sample_user():
    return {"name": "Alice", "age": 30, "email": "alice@example.com"}

def test_user_name(sample_user):
    assert sample_user["name"] == "Alice"

def test_user_age(sample_user):
    assert sample_user["age"] == 30
```
</details>

---

## Next Steps

### Start Small

1. **Pick one simple function** in your codebase
2. **Write one test** for it
3. **Run the test**: `pytest test_myfile.py -v`
4. **Watch it pass** ✅

### Gradually Build Up

4. **Add more tests** for edge cases
5. **Use fixtures** to reduce duplication
6. **Add mocks** for external dependencies
7. **Test async functions** with `@pytest.mark.asyncio`

### Get Help

- Read test files in `test/unit/` for examples
- Check `test/README.md` for commands
- Read pytest documentation: https://docs.pytest.org/
- Ask questions!

---

## Quick Reference

### Test Template

```python
import pytest
from unittest.mock import Mock, patch, AsyncMock

@pytest.mark.unit
@pytest.mark.asyncio  # If async
async def test_my_feature():
    """What this test does."""
    # Arrange
    setup_code_here()

    # Act
    result = await function_to_test()

    # Assert
    assert result == expected_value
```

### Common Imports

```python
import pytest                          # Test framework
from unittest.mock import Mock         # Create mocks
from unittest.mock import patch        # Replace code temporarily
from unittest.mock import AsyncMock    # Mock async functions
import dspy                            # DSPy framework
```

### Useful Decorators

```python
@pytest.mark.unit           # Mark as unit test
@pytest.mark.integration    # Mark as integration test
@pytest.mark.asyncio        # Required for async tests
@pytest.mark.parametrize    # Run test with multiple inputs
@pytest.fixture            # Create reusable setup
```

---

## Summary

You've learned:

- ✅ **What testing is** and why it matters
- ✅ **How pytest works** (finds and runs tests)
- ✅ **What mocking is** (fake dependencies)
- ✅ **AAA pattern** (Arrange, Act, Assert)
- ✅ **How to write tests** step by step
- ✅ **Common patterns** (fixtures, patches, assertions)
- ✅ **How to run tests** (pytest commands)
- ✅ **Common mistakes** and how to avoid them

**Remember**: Start simple, one test at a time. Testing is a skill that improves with practice!

Happy testing! 🎉
