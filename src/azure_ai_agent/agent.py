import os 
from dotenv import load_dotenv
from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion
from semantic_kernel.agents import ChatCompletionAgent
from semantic_kernel.connectors.mcp import MCPStdioPlugin
from semantic_kernel.connectors.mcp import MCPStreamableHttpPlugin

load_dotenv()

async def create_agent(user_id:str):
    # Kernel Object
    kernel = Kernel() 

    # AI Service
    ai_service = AzureChatCompletion(
    deployment_name="gpt-4o",
    endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("API_KEY"),
    api_version="2024-12-01-preview"
    )

    # Binding AI Service with the kernel object

    kernel.add_service(ai_service)

    # "Create an MCP client/plugin that knows how to start and communicate with this MCP server."
    # expense_plugin = MCPStdioPlugin(
    #     name="Expense",
    #     description="Expense management tools",
    #     command="uv",
    #     args=[
    #         "run",
    #         "--project",
    #         r"D:\mcp-server\Expense_MCP_Server",
    #         "python",
    #         r"D:\mcp-server\Expense_MCP_Server\src\expense_mcp_server\main.py"
    #     ]
    # )

    expense_plugin = MCPStreamableHttpPlugin(
        name="Expense",
        description="Expense management tools",
        url="https://expense-tracker-mcp-server-ox4g.onrender.com/mcp",
        request_timeout=30,
        load_prompts=False,
         headers={
        "X-User-ID": user_id
    }
    )

    # Connecting with the MCP Server
    await expense_plugin.connect()

    # Adding Plugin with semantic kernel
    kernel.add_plugin(
    expense_plugin,
    plugin_name="Expense"
    )

    # Chat Completion Agent --> Capability of chat completion + follows the instructions + has access to the tools 
    agent = ChatCompletionAgent(
            kernel=kernel,
            name="ExpenseAssistant",
           instructions="""
            You are an expense management assistant.

            You can help users understand and manage their expenses.

            Use the available expense tools whenever the user asks
            about actual transaction data.

            Do not invent transaction information.

            IMPORTANT:
            - Do not assume or invent dates.
            - If the user does not specify a date range, call the transaction
            tool without start_date or end_date.
            - Use the current date only when the user explicitly refers to
            relative dates such as "today", "this week", or "last month".
            """
        )

    return agent,expense_plugin
