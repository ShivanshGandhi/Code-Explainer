"""
Planner Agent - LLM-based Execution Order Determination.

Uses Gemini Pro to determine optimal agent execution order.
Falls back to static priority rules if LLM fails.

INPUT (from Router):
{
    "query": string,
    "intent": string,
    "confidence": float,
    "automation_possible": bool,
    "agents_required": [string]
}

OUTPUT (to Orchestrator):
{
    "execution_order": [string],
    "intent": string,
    "reasoning": string (optional)
}
"""
from typing import Any, Dict, List, Optional
import os
import sys
import json
import hashlib
import time
import logging

# Handle both module import and direct execution
try:
    from ..utils.logger import AgentLogger
except ImportError:
    # Direct execution - use basic logger
    class AgentLogger:
        def __init__(self, name: str):
            self.name = name
            self._logger = logging.getLogger(name)
            if not self._logger.handlers:
                handler = logging.StreamHandler()
                handler.setFormatter(logging.Formatter('%(name)s | %(levelname)s | %(message)s'))
                self._logger.addHandler(handler)
                self._logger.setLevel(logging.INFO)
        
        def info(self, msg): self._logger.info(msg)
        def warning(self, msg): self._logger.warning(msg)
        def error(self, msg): self._logger.error(msg)


VALID_CAPABILITIES = [
    "metrics", "architecture", "graph", "code_search",
    "explanation", "summarization", "analysis"
]

AGENT_DESCRIPTIONS = {
    "metrics": "Analyzes code complexity, statistics, coverage, performance metrics",
    "architecture": "Maps system design, patterns, layers, component structure",
    "graph": "Builds dependency graphs, call graphs, import relationships",
    "code_search": "Finds functions, classes, files, locates specific code",
    "explanation": "Explains how code works, what it does, why it exists",
    "summarization": "Provides high-level overview, summary, TLDR",
    "analysis": "Reviews code for bugs, issues, quality problems"
}

AGENT_PRIORITY = {
    "code_search": 1,
    "metrics": 2,
    "graph": 3,
    "architecture": 4,
    "analysis": 5,
    "summarization": 6,
    "explanation": 7
}

DEFAULT_OUTPUT = {
    "execution_order": [],
    "intent": "unknown",
    "reasoning": "fallback"
}


class PlannerAgent:
    """
    LLM-based planner that determines agent execution order.
    
    Uses Gemini Pro for intelligent ordering.
    Falls back to static priority rules if LLM fails.
    """
    
    _client = None
    _initialized = False
    _cache = {}
    _cache_order = []
    _cache_max = 500
    
    def __init__(self, load_model: bool = True):
        self.name = "Planner"
        self.logger = AgentLogger("Planner")
        
        if load_model and not PlannerAgent._initialized:
            self._initialize()
    
    def _initialize(self):
        """Initialize Gemini client."""
        try:
            from google import genai
            
            api_key = os.getenv("GEMINI_API_KEY")
            if not api_key:
                self.logger.warning("No Gemini API key found, using static fallback")
                return
            
            PlannerAgent._client = genai.Client(api_key=api_key)
            PlannerAgent._initialized = True
            
            self.logger.info("Gemini client initialized (v2 SDK, model: gemini-2.0-flash)")
            
        except ImportError:
            self.logger.error("Missing google-genai package. Run: pip install google-genai")
            PlannerAgent._initialized = False
        except Exception as e:
            self.logger.error(f"Failed to initialize Gemini: {e}")
            PlannerAgent._initialized = False

    def plan(self, router_output: Dict[str, Any], query: str) -> Dict[str, Any]:
        """
        Main planning method.
        
        Args:
            router_output: Output from RouterAgent containing:
                - intent: string
                - confidence: float
                - automation_possible: bool
                - agents_required: [string]
            query: Original user query
        
        Returns:
            {
                "execution_order": [string],
                "intent": string,
                "reasoning": string
            }
        """
        start = time.perf_counter()
        
        agents = router_output.get("agents_required", [])
        intent = router_output.get("intent", "unknown")
        
        if not agents:
            self.logger.info(f"No agents to plan for intent: {intent}")
            return {
                "execution_order": [],
                "intent": intent,
                "reasoning": "no_agents_required"
            }
        
        if len(agents) == 1:
            self.logger.info(f"Single agent: {agents[0]}, skipping planning")
            return {
                "execution_order": agents,
                "intent": intent,
                "reasoning": "single_agent"
            }
        
        cache_key = self._get_cache_key(query, agents)
        cached = self._cache_get(cache_key)
        if cached:
            self.logger.info(f"Cache hit for planning: {intent}")
            return cached
        
        result = None
        
        if PlannerAgent._initialized:
            result = self._llm_plan(query, agents, intent)
        
        if not result:
            result = self._static_plan(agents, intent)
        
        self._cache_put(cache_key, result)
        
        elapsed = (time.perf_counter() - start) * 1000
        self.logger.info(f"Planning complete: {result['execution_order']} ({elapsed:.1f}ms)")
        
        return result

    def _llm_plan(self, query: str, agents: List[str], intent: str) -> Optional[Dict[str, Any]]:
        """Use Gemini to determine execution order."""
        if not PlannerAgent._client:
            return None
        
        try:
            agent_info = "\n".join([
                f"- {agent}: {AGENT_DESCRIPTIONS.get(agent, 'Unknown capability')}"
                for agent in agents
            ])
            
            prompt = f"""You are an execution planner for a code analysis system.

USER QUERY: {query}

INTENT: {intent}

AVAILABLE AGENTS:
{agent_info}

TASK: Determine the optimal execution order for these agents.

Consider:
1. Data dependencies (which agent needs another's output?)
2. Query priority (what does the user want most?)
3. Efficiency (cheaper/faster agents first if they might suffice)

Return JSON:
{{
    "execution_order": ["agent1", "agent2", ...],
    "reasoning": "brief explanation"
}}

Only include agents from the available list. Order matters."""

            response = PlannerAgent._client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config={
                    "temperature": 0.1,
                    "response_mime_type": "application/json"
                }
            )
            
            if not response.text:
                return None
            
            data = json.loads(response.text)
            
            execution_order = data.get("execution_order", [])
            valid_order = [a for a in execution_order if a in agents]
            
            if not valid_order:
                return None
            
            missing = set(agents) - set(valid_order)
            for m in missing:
                valid_order.append(m)
            
            return {
                "execution_order": valid_order,
                "intent": intent,
                "reasoning": data.get("reasoning", "llm_planned")
            }
            
        except Exception as e:
            self.logger.error(f"LLM planning failed: {e}")
            return None
    
    def _static_plan(self, agents: List[str], intent: str) -> Dict[str, Any]:
        """Fallback: static priority-based ordering."""
        def get_priority(agent: str) -> int:
            return AGENT_PRIORITY.get(agent, 100)
        
        ordered = sorted(agents, key=get_priority)
        
        return {
            "execution_order": ordered,
            "intent": intent,
            "reasoning": "static_priority"
        }
    
    def _get_cache_key(self, query: str, agents: List[str]) -> str:
        """Generate cache key from query + sorted agents."""
        normalized = query.lower().strip()
        sorted_agents = ",".join(sorted(agents))
        combined = f"{normalized}|{sorted_agents}"
        return hashlib.md5(combined.encode()).hexdigest()
    
    def _cache_get(self, key: str) -> Optional[Dict]:
        """LRU cache lookup."""
        if key in PlannerAgent._cache:
            PlannerAgent._cache_order.remove(key)
            PlannerAgent._cache_order.append(key)
            return PlannerAgent._cache[key].copy()
        return None
    
    def _cache_put(self, key: str, value: Dict):
        """LRU cache insert."""
        if key in PlannerAgent._cache:
            PlannerAgent._cache_order.remove(key)
        elif len(PlannerAgent._cache) >= PlannerAgent._cache_max:
            oldest = PlannerAgent._cache_order.pop(0)
            del PlannerAgent._cache[oldest]
        
        PlannerAgent._cache[key] = value.copy()
        PlannerAgent._cache_order.append(key)
    
    def execute(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """Compatibility method for orchestrator."""
        query = inputs.get("query", "")
        router_output = {
            "intent": inputs.get("intent", "unknown"),
            "confidence": inputs.get("confidence", 0.0),
            "automation_possible": inputs.get("automation_possible", False),
            "agents_required": inputs.get("agents_required", [])
        }
        
        result = self.plan(router_output, query)
        
        return {
            "status": "success",
            "data": result,
            "agent": self.name
        }



