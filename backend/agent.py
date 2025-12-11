
import os
from langchain_openai import ChatOpenAI
from langchain.tools import StructuredTool
from langchain.agents import create_openai_tools_agent, AgentExecutor
from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
from pydantic import BaseModel, Field
from tools import get_scan_results, create_ticket, get_cve_info
from dotenv import load_dotenv
load_dotenv()

llm = ChatOpenAI(
    model="gpt-4o-mini",
    temperature=0,
    api_key=os.getenv("OPENAI_API_KEY")
)

# Define explicit schemas for tools so the LLM knows the exact parameters
class CreateTicketInput(BaseModel):
    severity: str = Field(description="Severity level: 'low', 'medium', 'high', or 'critical'")
    desc: str = Field(description="Detailed description of the security issue")

class GetScanResultsInput(BaseModel):
    project_id: str = Field(description="Project ID (e.g., 'project_123')")

class GetCVEInfoInput(BaseModel):
    cve_id: str = Field(description="CVE ID (e.g., 'CVE-2024-12345')")

# Use StructuredTool for proper multi-argument tool handling
tools = [
    StructuredTool.from_function(
        func=get_scan_results,
        name="get_scan_results",
        description="Retrieve SAST/DAST scan results for a project.",
        args_schema=GetScanResultsInput
    ),
    StructuredTool.from_function(
        func=get_cve_info,
        name="get_cve_info",
        description="Fetch CVE details and patch information from the CVE database.",
        args_schema=GetCVEInfoInput
    ),
    StructuredTool.from_function(
        func=create_ticket,
        name="create_ticket",
        description="Create a security ticket with severity and description. Use this when a security issue needs to be tracked.",
        args_schema=CreateTicketInput
    )
]

system_prompt = """You are a DevSecOps AI Assistant.
Use tools when helpful. Think step-by-step."""

prompt = ChatPromptTemplate.from_messages([
    ("system", system_prompt),
    MessagesPlaceholder("messages"),
    MessagesPlaceholder("agent_scratchpad")  
])

agent = create_openai_tools_agent(
    llm=llm,
    tools=tools,
    prompt=prompt
)

security_agent = AgentExecutor(
    agent=agent,
    tools=tools,
    verbose=True
)
