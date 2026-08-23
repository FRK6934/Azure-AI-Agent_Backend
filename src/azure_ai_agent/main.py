from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from contextlib import asynccontextmanager
from supabase import create_client, Client
import os
from azure_ai_agent.agent import create_agent

class ChatRequest(BaseModel):
    message: str

app_state: dict = {}

supabase: Client = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_PUBLISHABLE_KEY")
)

security = HTTPBearer()

app = FastAPI(
    title="Azure_AI_Agent_API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://azureaiagent.vercel.app",
        "http://localhost:5173",
        "http://localhost:3000",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)
    
@app.get("/")
def health():
    return {"status": "ok"}

@app.post("/chat")
async def chat(
    request: ChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    try:
        token = credentials.credentials
    
        user_response = supabase.auth.get_user(token)

        if not user_response.user:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired token"
            )

        user = user_response.user

        # Create agent for this authenticated user
        agent, expense_plugin = await create_agent(user.id)

        response = await agent.get_response(
            messages=request.message
        )

        await expense_plugin.close()

        return {
            "response": str(response),
            "user_id": user.id
        }

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )
