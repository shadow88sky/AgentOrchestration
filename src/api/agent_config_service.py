"""Shared agent configuration update service."""

import time
from typing import Any, Dict, List

from fastapi import HTTPException

from src.agent import AgentRegistry


def update_agent_configs_batch(registry: AgentRegistry, updates: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not updates:
        raise HTTPException(status_code=422, detail="At least one update is required")

    agents = []
    seen_agent_ids = set()
    for update in updates:
        agent_id = update["agent_id"]
        if agent_id in seen_agent_ids:
            raise HTTPException(status_code=422, detail=f"Duplicate agent update: {agent_id}")
        seen_agent_ids.add(agent_id)

        agent = registry.get(agent_id)
        if not agent:
            raise HTTPException(status_code=404, detail=f"Agent not found: {agent_id}")
        agents.append(agent)

    for agent, update in zip(agents, updates):
        agent["config"] = update["config"]
        agent["updated_at"] = time.time()

    return {
        "status": "updated",
        "updated": [{"agent_id": agent["id"], "status": "updated"} for agent in agents],
    }
