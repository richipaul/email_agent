from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, ConfigDict

class AgentStatus(BaseModel):
    name: str
    display_name: str
    role: str
    status: str # idle | running | paused | error
    last_execution: Optional[datetime] = None
    current_task: Optional[str] = None
    total_runs: int = 0
    success_rate: float = 100.0

class AgentLogResponse(BaseModel):
    id: int
    agent_name: str
    action: str
    status: str
    details: Optional[str] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class AgentControlRequest(BaseModel):
    agent_name: str
    action: str # pause | resume | run_once
