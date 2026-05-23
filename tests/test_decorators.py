"""Regression tests for SDK decorators — metadata propagation to wrappers.

Verifies that custom attributes (__task_config__, __event_handler__) are
accessible on the decorated callable, not just on the original function.
See: https://github.com/Eshaan-byte/AgentOrchestration/issues/3025
"""

import asyncio
import inspect
import pytest
from src.sdk.decorators import task, agent, on_event


class TestTaskDecoratorMetadata:
    """Ensure the @task wrapper exposes __task_config__ for registry introspection."""

    def test_wrapper_has_task_config(self):
        """Regression: task_config must live on the wrapper, not only the inner func."""

        @task(name="process", retries=3, timeout=60)
        async def process(payload):
            return payload

        assert hasattr(process, "__task_config__"), (
            "__task_config__ missing on decorated function; "
            "registry introspection will fail to discover this handler"
        )

    def test_task_config_values(self):
        @task(name="ingest", retries=5, timeout=120)
        async def ingest(data):
            return data

        cfg = ingest.__task_config__
        assert cfg["name"] == "ingest"
        assert cfg["retries"] == 5
        assert cfg["timeout"] == 120

    def test_task_config_defaults(self):
        @task()
        async def default_handler():
            pass

        cfg = default_handler.__task_config__
        assert cfg["name"] == "default_handler"
        assert cfg["retries"] == 0
        assert cfg["timeout"] == 300

    def test_functools_wraps_preserves_identity(self):
        """@functools.wraps should keep __name__ and __doc__ from the original."""

        @task(name="named")
        async def my_func():
            """Docstring."""

        assert my_func.__name__ == "my_func"
        assert my_func.__doc__ == "Docstring."

    def test_wrapped_ref_points_to_original(self):
        """functools.wraps sets __wrapped__; verify we can reach the inner func."""

        @task()
        async def inner():
            pass

        assert hasattr(inner, "__wrapped__")
        # __task_config__ should exist on both the wrapper and the original
        assert hasattr(inner.__wrapped__, "__task_config__")

    def test_task_config_on_class_method(self):
        """Registry typically introspects methods on a class — simulate that."""

        class MyAgent:
            @task(name="handle", retries=2, timeout=30)
            async def handle_task(self, payload):
                return payload

        # Introspect via the class, the way a registry would
        method = getattr(MyAgent, "handle_task")
        assert hasattr(method, "__task_config__"), (
            "Task discovery on class methods must find __task_config__"
        )
        assert method.__task_config__["name"] == "handle"

    @pytest.mark.asyncio
    async def test_decorated_task_executes(self):
        @task(name="add", timeout=5)
        async def add(a, b):
            return a + b

        assert await add(2, 3) == 5

    @pytest.mark.asyncio
    async def test_timeout_raises(self):
        @task(name="slow", timeout=0.1)
        async def slow():
            await asyncio.sleep(10)

        with pytest.raises(TimeoutError, match="slow timed out"):
            await slow()


class TestOnEventDecoratorMetadata:
    """Ensure the @on_event wrapper exposes __event_handler__."""

    def test_wrapper_has_event_handler(self):
        """Regression: __event_handler__ must live on the wrapper."""

        @on_event("task.completed")
        async def on_done(event):
            pass

        assert hasattr(on_done, "__event_handler__"), (
            "__event_handler__ missing on decorated function"
        )
        assert on_done.__event_handler__ == "task.completed"

    def test_event_handler_on_class_method(self):
        class MyAgent:
            @on_event("agent.started")
            async def on_start(self):
                pass

        method = getattr(MyAgent, "on_start")
        assert hasattr(method, "__event_handler__")
        assert method.__event_handler__ == "agent.started"


class TestAgentDecorator:
    """@agent decorates a class directly — no wrapper, so config is always present."""

    def test_agent_config_present(self):
        @agent(name="worker", version="2.0.0", description="Worker agent")
        class Worker:
            pass

        assert hasattr(Worker, "__agent_config__")
        cfg = Worker.__agent_config__
        assert cfg["name"] == "worker"
        assert cfg["version"] == "2.0.0"
        assert cfg["description"] == "Worker agent"
