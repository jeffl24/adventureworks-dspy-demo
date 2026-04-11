import logging
import sys
from typing import Any
import json

# ANSI color codes for terminal output
class Colors:
    HEADER = "\033[95m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    ENDC = "\033[0m"
    BOLD = "\033[1m"
    UNDERLINE = "\033[4m"


class AgentLogger:
    def __init__(self, name: str = "SQLAgent", level: int = logging.DEBUG):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(level)

        # Remove existing handlers to avoid duplicates
        self.logger.handlers = []

        # Create console handler with formatting
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(level)

        # Simple format - we'll do custom formatting in our methods
        formatter = logging.Formatter("%(message)s")
        handler.setFormatter(formatter)
        self.logger.addHandler(handler)

    def step_start(self, step_name: str, step_number: int = None):
        """Log the start of a workflow step."""
        step_prefix = f"Step {step_number}: " if step_number else ""
        self.logger.info(f"\n{Colors.BOLD}{Colors.BLUE}{'='*70}{Colors.ENDC}")
        self.logger.info(
            f"{Colors.BOLD}{Colors.BLUE}🚀 {step_prefix}{step_name}{Colors.ENDC}"
        )
        self.logger.info(f"{Colors.BLUE}{'='*70}{Colors.ENDC}")

    def step_end(self, step_name: str):
        """Log the end of a workflow step."""
        self.logger.info(f"{Colors.GREEN}✅ {step_name} completed{Colors.ENDC}")

    def input(self, label: str, data: Any):
        """Log input data for a step."""
        self.logger.info(f"{Colors.CYAN}📥 INPUT - {label}:{Colors.ENDC}")
        self._log_data(data)

    def output(self, label: str, data: Any):
        """Log output data from a step."""
        self.logger.info(f"{Colors.GREEN}📤 OUTPUT - {label}:{Colors.ENDC}")
        self._log_data(data)

    def info(self, message: str):
        """Log an info message."""
        self.logger.info(f"{Colors.CYAN}ℹ️  {message}{Colors.ENDC}")

    def warning(self, message: str):
        """Log a warning message."""
        self.logger.warning(f"{Colors.YELLOW}⚠️  {message}{Colors.ENDC}")

    def error(self, message: str):
        """Log an error message."""
        self.logger.error(f"{Colors.RED}❌ {message}{Colors.ENDC}")

    def sql(self, query: str):
        """Log a SQL query."""
        self.logger.info(f"{Colors.YELLOW}🔍 SQL Query:{Colors.ENDC}")
        self.logger.info(f"{Colors.YELLOW}{query}{Colors.ENDC}")

    def llm_call(self, purpose: str):
        """Log an LLM call."""
        self.logger.info(f"{Colors.HEADER}🤖 LLM Call: {purpose}{Colors.ENDC}")

    def db_call(self, purpose: str):
        """Log a database call."""
        self.logger.info(f"{Colors.CYAN}🗄️  DB Call: {purpose}{Colors.ENDC}")

    def _log_data(self, data: Any, indent: int = 2):
        """Pretty print data."""
        if data is None:
            self.logger.info("   None")
        elif isinstance(data, (dict, list)):
            try:
                # Truncate very long data
                data_str = json.dumps(data, indent=indent, default=str)
                if len(data_str) > 2000:
                    # data_str = data_str[:2000] + "\n   ... (truncated)"
                    data_str = data_str
                for line in data_str.split("\n"):
                    self.logger.info(f"   {line}")
            except:
                self.logger.info(f"   {str(data)[:500]}")
        elif isinstance(data, str):
            if len(data) > 500:
                # self.logger.info(f"   {data[:500]}... (truncated)")
                self.logger.info(f"   {data}")
            else:
                self.logger.info(f"   {data}")
        else:
            self.logger.info(f"   {str(data)[:500]}")


# Global logger instance
agent_logger = AgentLogger()
