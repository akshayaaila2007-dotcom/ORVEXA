
from autogen_agentchat.teams import RoundRobinGroupChat

from agents.planner import planner_agent
from agents.researcher import research_agent
from config.settings import MAX_TURNS


def create_travel_team():

    return RoundRobinGroupChat(
        participants=[
            planner_agent,
            research_agent
        ],
        max_turns=MAX_TURNS
    )
