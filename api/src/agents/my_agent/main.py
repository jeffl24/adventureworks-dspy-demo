import sys
import os

# Add parent directory to path for module resolution
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from my_agent.WorkflowManager import WorkflowManager
from my_agent.logger import agent_logger as log

# # For deployment on langgraph cloud
# graph = WorkflowManager().returnGraph()

if __name__ == "__main__":
    # Get question from command line or use default
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])
    else:
        question = "Please provide the daily average readings and the minimum value for each day of the feed flow during September 2025."

    log.info("=" * 70)
    log.info("🎯 SQL AGENT STARTING")
    log.info("=" * 70)
    log.input("Question", question)

    workflow = WorkflowManager()
    result = workflow.run_sql_agent(question)

    log.info("\n" + "=" * 70)
    log.info("🏁 FINAL RESULTS")
    log.info("=" * 70)
    log.output("Answer", result["answer"])
    log.output("Visualization", result["visualization"])
    log.output("Visualization Reason", result["visualization_reason"])
    log.output("Formatted Data", result["formatted_data_for_visualization"])
