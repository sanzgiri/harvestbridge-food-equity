"""ADK CLI (`adk web` / `adk run`) entry point exporting `root_agent`."""

from harvestbridge.agents import build_agent_hierarchy

root_agent = build_agent_hierarchy()
