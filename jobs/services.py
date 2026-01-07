
import json

from .models import Snapshot, LLMResult
from .tasks import scrap_jobindex

from langchain.agents import create_agent
from langchain.tools import tool

@tool('search_jobindex', description='Search jobindex.dk for job listings using parameters (keyword) based on user input. This function returns all found job listings.')
def search_jobindex(
    llm_result_id: int,
    keyword: str
) -> str:

    scrap_jobindex.delay(llm_result_id, keyword)
    return "successfully added jobindex scrapper to the queue"

@tool('set_results_title', description='Set the title of the LLM result object in the database for asynchronous processing. Choose a fitting title.')
def set_results_title(llm_result_id: int, title: str) -> str:
    llm_result = LLMResult.objects.get(id=llm_result_id)
    llm_result.title = title
    llm_result.save()

    return "Success"

def search_jobs_with_agent(llm_result_id: int ,prompt: str) -> str:
    agent = create_agent(
        model='gpt-4.1-mini',
        tools=[search_jobindex, set_results_title]
    )

    response = agent.invoke({
        'messages': [
            {'role': 'system', 'content': 'You are a helpful assistant for finding job listings via Indeed based on user prompts.'},
            {'role': 'user', 'content': f"The id of the LLM result is: {llm_result_id}. Always use the tool for setting the title for the given result ID first. Always pass the result ID when calling tools. User request: {prompt}"}
        ]
    })

    return response['messages'][-1].content
