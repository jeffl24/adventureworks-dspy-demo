import logging
import importlib
from typing import Optional, Any

from src.app_config.environment import AGENT_CONFIG_PATH
from src.utilities.config_loader import load_json_config

logger = logging.getLogger(__name__)


class AgentRegistry:
    """Registry for dynamically loading and managing planner sub-agents based on configuration."""

    def __init__(self, config_path: str | None = None):
        self._agents: dict[str, Any] = {}  # name -> agent_instance
        self._config: dict[str, dict[str, Any]] = {}  # name -> config_dict
        self._config_path = config_path or AGENT_CONFIG_PATH
        self._load_config()
        self._initialize_agents()

    def _load_config(self):
        """Load agent configuration from file or S3."""
        try:
            full_config = load_json_config(self._config_path)

            # Extract planner sub-agents configuration
            planner_config = full_config.get("planner", {})
            self._config = planner_config.get("subAgents", {})

            if not self._config:
                raise ValueError(
                    "No planner.subAgents configuration found in agent-config.json"
                )

            logger.info(
                f"Loaded configuration for {len(self._config)} agents from {self._config_path}"
            )

        except Exception as e:
            logger.error(f"Failed to load agent configuration: {e}")
            raise RuntimeError(f"Agent configuration loading failed: {e}") from e

    def _initialize_agents(self):
        """Dynamically import and instantiate agents based on configuration.

        Agents marked as required (default: False) will cause a fatal error if
        they fail to load.  All other agents are treated as optional — failures
        are logged and the agent is skipped so the rest of the pipeline can
        still serve requests.
        """
        for agent_name, agent_config in self._config.items():
            if not agent_config.get("enabled", True):
                logger.info(f"Skipping disabled agent: {agent_name}")
                continue

            required = agent_config.get("required", False)

            try:
                self._load_agent(agent_name, agent_config)
                logger.info(f"Successfully loaded agent: {agent_name}")
            except Exception as e:
                if required:
                    logger.error(f"Failed to load required agent '{agent_name}': {e}")
                    raise RuntimeError(
                        f"Failed to load required agent '{agent_name}': {e}"
                    ) from e
                else:
                    logger.warning(
                        f"Failed to load optional agent '{agent_name}', skipping: {e}"
                    )

    def _load_agent(self, agent_name: str, agent_config: dict[str, Any]):
        """Load a single agent from configuration."""
        class_name = agent_config.get("className")
        module_path = agent_config.get("modulePath")

        if not class_name or not module_path:
            raise ValueError(
                f"Agent '{agent_name}' missing className or modulePath in configuration"
            )

        try:
            # Import the module
            module = importlib.import_module(module_path)

            # Get the agent class
            agent_class = getattr(module, class_name)

            # Instantiate the agent
            agent_instance = agent_class()

            # Store the agent instance
            self._agents[agent_name] = agent_instance

        except ImportError as e:
            raise ImportError(
                f"Could not import module '{module_path}' for agent '{agent_name}': {e}"
            )
        except AttributeError as e:
            raise AttributeError(
                f"Class '{class_name}' not found in module '{module_path}' for agent '{agent_name}': {e}"
            )
        except Exception as e:
            raise RuntimeError(f"Failed to instantiate agent '{agent_name}': {e}")

    def get_agent(self, name: str) -> Optional[Any]:
        """Get agent instance by name."""
        return self._agents.get(name)

    def get_available_actions(self) -> list[str]:
        """Get list of all available (enabled) agent names."""
        return list(self._agents.keys())

    def get_description(self, name: str) -> str:
        """Get description for an agent."""
        agent = self._agents.get(name)
        if agent and hasattr(agent, "get_description"):
            return agent.get_description()
        return f"Unknown agent: {name}"

    def is_valid_action(self, action: str) -> bool:
        """Check if action is valid and enabled."""
        return action in self._agents

    def get_config(self) -> dict[str, dict[str, Any]]:
        """Get the full agent configuration."""
        return self._config.copy()

    def get_agent_count(self) -> int:
        """Get the number of loaded agents."""
        return len(self._agents)


def load_planner_config(config_path: str | None = None) -> dict[str, Any]:
    """Load planner-specific configuration from agent config file or S3."""
    path = config_path or AGENT_CONFIG_PATH
    try:
        full_config = load_json_config(path)

        planner_config = full_config.get("planner", {})
        if not planner_config:
            raise ValueError("No planner configuration found in agent-config.json")

        return planner_config

    except Exception as e:
        logger.error(f"Failed to load planner configuration: {e}")
        raise RuntimeError(f"Planner configuration loading failed: {e}") from e
