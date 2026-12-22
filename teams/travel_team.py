
from autogen_agentchat.teams import RoundRobinGroupChat

from agents.planner import research_agent, planner_agent
from config.settings import MAX_TURNS


def create_research_team():
    return RoundRobinGroupChat(
        participants=[research_agent],
        max_turns=MAX_TURNS
    )


def create_planning_team():
    return RoundRobinGroupChat(
        participants=[planner_agent],
        max_turns=MAX_TURNS
    )
