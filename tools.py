
from langchain_tavily import TavilySearch
from autogen_ext.tools.langchain import LangChainToolAdapter
from config.settings import TAVILY_API_KEY


def create_travel_specific_search_tool():

    tavily_tool = TavilySearch(
        tavily_api_key=TAVILY_API_KEY,
        max_results=2,
        include_answer=False,
        include_raw_content=False,
        include_images=False,
        search_depth="basic"
    )

    return LangChainToolAdapter(tavily_tool)
