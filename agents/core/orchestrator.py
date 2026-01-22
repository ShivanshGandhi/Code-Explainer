"""
Orchestrator - Pure Control Plane for Multi-Agent Execution.

This component is a CONTROL PLANE, not an intelligence component.
It decides HOW execution happens, never WHAT the answer is.

RESPONSIBILITIES:
- Accept normalized user requests
- Enforce automation-first execution
- Invoke router for intent classification
- Conditionally invoke planner for multi-agent workflows
- Execute agents in strict order
- Aggregate structured outputs
- Log all decisions

CONSTRAINTS:
- NO direct LLM calls
- NO prompt templates
- NO interpretation of agent outputs
- NO deciding which agent to use (router decides)
- NO agents calling other agents
"""
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from enum import Enum
import uuid
import logging

# Configure module logger
logger = logging.getLogger("orchestrator")


class ExecutionType(Enum):
    """Type of execution path taken."""
    AUTOMATION = "automation"
    SINGLE_AGENT = "single_agent"
    MULTI_AGENT = "multi_agent"


class ExecutionStatus(Enum):
    """Status of execution."""
    SUCCESS = "success"
    ERROR = "error"


@dataclass
class RouterOutput:
    """Structured output from router (expected contract)."""
    intent: str
    confidence: float
    automation_possible: bool
    agents_required: List[str]


@dataclass
class PlannerOutput:
    """Structured output from planner (expected contract)."""
    steps: List[Dict[str, str]]  # [{"agent": "agent_name"}, ...]


@dataclass
class ExecutionState:
    """Internal state tracking for execution."""
    execution_id: str
    agent_order: List[str] = field(default_factory=list)
    intermediate_results: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


@dataclass
class OrchestratorResponse:
    """Structured response from orchestrator."""
    status: str
    execution_type: str
    agents_used: List[str]
    response: Any
    error: Optional[str] = None
    execution_id: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "execution_type": self.execution_type,
            "agents_used": self.agents_used,
            "response": self.response,
            "error": self.error,
            "execution_id": self.execution_id
        }


class Orchestrator:
    """
    Pure control plane orchestrator.
    
    Execution Order (MANDATORY):
    1. AUTOMATION CHECK - If deterministic answer possible, return immediately
    2. ROUTING - Get structured intent from router
    3. SINGLE AGENT SHORT-CIRCUIT - If one agent, execute directly
    4. PLANNING - If multiple agents, get execution order
    5. EXECUTION - Execute agents in strict order
    6. AGGREGATION - Combine outputs deterministically
    """
    
    def __init__(
        self,
        automation_handler: Any,
        router: Any,
        planner: Any,
        agent_registry: Any
    ):
        """
        Initialize orchestrator with required components.
        
        Args:
            automation_handler: Component for automation checks and execution
            router: Component that classifies intent and returns RouterOutput
            planner: Component that creates execution order (PlannerOutput)
            agent_registry: Registry to retrieve agent instances by name
        """
        self.automation = automation_handler
        self.router = router
        self.planner = planner
        self.registry = agent_registry
        
        self._log("Orchestrator initialized")
    
    def execute(self, query: str, context: Optional[Dict[str, Any]] = None) -> OrchestratorResponse:
        """
        Execute the orchestration pipeline.
        
        Args:
            query: User query string
            context: Optional additional context (code, file_path, language, etc.)
        
        Returns:
            OrchestratorResponse with structured result
        """
        # Initialize execution state
        state = ExecutionState(execution_id=str(uuid.uuid4()))
        context = context or {}
        
        self._log(f"[{state.execution_id}] Starting execution for query: {query[:50]}...")
        
        try:
            # ============================================================
            # STEP 1: AUTOMATION CHECK (MANDATORY FIRST)
            # ============================================================
            self._log(f"[{state.execution_id}] Step 1: Automation check")
            
            automation_result = self._check_automation(query, context)
            if automation_result is not None:
                self._log(f"[{state.execution_id}] Automation hit - returning immediately")
                return OrchestratorResponse(
                    status=ExecutionStatus.SUCCESS.value,
                    execution_type=ExecutionType.AUTOMATION.value,
                    agents_used=[],
                    response=automation_result,
                    execution_id=state.execution_id
                )
            
            # ============================================================
            # STEP 2: ROUTING
            # ============================================================
            self._log(f"[{state.execution_id}] Step 2: Routing")
            
            router_output = self._invoke_router(query, context)
            
            if router_output is None:
                return self._error_response("Router failed to classify intent", state)
            
            self._log(f"[{state.execution_id}] Router output: intent={router_output.intent}, "
                     f"agents={router_output.agents_required}, confidence={router_output.confidence}")
            
            # Check if router indicates automation is possible (late automation)
            if router_output.automation_possible:
                automation_result = self._check_automation(query, context, force=True)
                if automation_result is not None:
                    return OrchestratorResponse(
                        status=ExecutionStatus.SUCCESS.value,
                        execution_type=ExecutionType.AUTOMATION.value,
                        agents_used=[],
                        response=automation_result,
                        execution_id=state.execution_id
                    )
            
            agents_required = router_output.agents_required
            
            if not agents_required:
                return self._error_response("No agents identified for query", state)
            
            # ============================================================
            # STEP 3: SINGLE AGENT SHORT-CIRCUIT
            # ============================================================
            if len(agents_required) == 1:
                self._log(f"[{state.execution_id}] Step 3: Single agent short-circuit")
                
                agent_name = agents_required[0]
                state.agent_order = [agent_name]
                
                result = self._execute_agent(agent_name, query, context, state)
                
                return OrchestratorResponse(
                    status=ExecutionStatus.SUCCESS.value if result else ExecutionStatus.ERROR.value,
                    execution_type=ExecutionType.SINGLE_AGENT.value,
                    agents_used=[agent_name],
                    response=result,
                    error=state.errors[-1] if state.errors else None,
                    execution_id=state.execution_id
                )
            
            # ============================================================
            # STEP 4: PLANNING (CONDITIONAL - only if multiple agents)
            # ============================================================
            self._log(f"[{state.execution_id}] Step 4: Planning (multi-agent)")
            
            planner_output = self._invoke_planner(agents_required, query, context)
            
            if planner_output is None or not planner_output.steps:
                return self._error_response("Planner failed to create execution order", state)
            
            state.agent_order = [step["agent"] for step in planner_output.steps]
            self._log(f"[{state.execution_id}] Planned execution order: {state.agent_order}")
            
            # ============================================================
            # STEP 5: EXECUTION (strict order)
            # ============================================================
            self._log(f"[{state.execution_id}] Step 5: Executing {len(state.agent_order)} agents")
            
            for i, agent_name in enumerate(state.agent_order):
                self._log(f"[{state.execution_id}] Executing agent {i+1}/{len(state.agent_order)}: {agent_name}")
                
                # Pass previous results as context for subsequent agents
                execution_context = {
                    **context,
                    "previous_results": state.intermediate_results
                }
                
                result = self._execute_agent(agent_name, query, execution_context, state)
                
                if result is not None:
                    state.intermediate_results.append({
                        "agent": agent_name,
                        "result": result
                    })
            
            # ============================================================
            # STEP 6: AGGREGATION (deterministic)
            # ============================================================
            self._log(f"[{state.execution_id}] Step 6: Aggregating results")
            
            aggregated = self._aggregate_results(state)
            
            return OrchestratorResponse(
                status=ExecutionStatus.SUCCESS.value if not state.errors else ExecutionStatus.ERROR.value,
                execution_type=ExecutionType.MULTI_AGENT.value,
                agents_used=state.agent_order,
                response=aggregated,
                error="; ".join(state.errors) if state.errors else None,
                execution_id=state.execution_id
            )
            
        except Exception as e:
            self._log(f"[{state.execution_id}] Fatal error: {str(e)}", level="error")
            return self._error_response(str(e), state)
    
    # ========================================================================
    # PRIVATE METHODS - No intelligence, pure control flow
    # ========================================================================
    
    def _check_automation(
        self,
        query: str,
        context: Dict[str, Any],
        force: bool = False
    ) -> Optional[Any]:
        """
        Check if query can be handled by automation.
        Returns result if automation handled, None otherwise.
        """
        if self.automation is None:
            return None
        
        try:
            return self.automation.try_handle(query, context, force=force)
        except Exception as e:
            self._log(f"Automation check failed: {str(e)}", level="warning")
            return None
    
    def _invoke_router(self, query: str, context: Dict[str, Any]) -> Optional[RouterOutput]:
        """
        Invoke router and parse structured output.
        """
        if self.router is None:
            return None
        
        try:
            result = self.router.route(query, context)
            
            # Expect router to return dict matching RouterOutput structure
            if isinstance(result, dict):
                return RouterOutput(
                    intent=result.get("intent", "unknown"),
                    confidence=result.get("confidence", 0.0),
                    automation_possible=result.get("automation_possible", False),
                    agents_required=result.get("agents_required", [])
                )
            
            return result if isinstance(result, RouterOutput) else None
            
        except Exception as e:
            self._log(f"Router invocation failed: {str(e)}", level="error")
            return None
    
    def _invoke_planner(
        self,
        agents: List[str],
        query: str,
        context: Dict[str, Any]
    ) -> Optional[PlannerOutput]:
        """
        Invoke planner to get execution order.
        """
        if self.planner is None:
            # No planner - use agents in order given
            return PlannerOutput(steps=[{"agent": a} for a in agents])
        
        try:
            result = self.planner.plan(agents, query, context)
            
            if isinstance(result, dict):
                return PlannerOutput(steps=result.get("steps", []))
            
            return result if isinstance(result, PlannerOutput) else None
            
        except Exception as e:
            self._log(f"Planner invocation failed: {str(e)}", level="error")
            return None
    
    def _execute_agent(
        self,
        agent_name: str,
        query: str,
        context: Dict[str, Any],
        state: ExecutionState
    ) -> Optional[Any]:
        """
        Execute a single agent and capture result.
        """
        agent = self.registry.get(agent_name)
        
        if agent is None:
            error_msg = f"Agent '{agent_name}' not found in registry"
            self._log(error_msg, level="error")
            state.errors.append(error_msg)
            return None
        
        try:
            # Pass structured input only
            result = agent.execute({
                "query": query,
                **context
            })
            
            # Extract data if wrapped in response object
            if hasattr(result, 'data'):
                return result.data
            if isinstance(result, dict):
                return result
            
            return result
            
        except Exception as e:
            error_msg = f"Agent '{agent_name}' execution failed: {str(e)}"
            self._log(error_msg, level="error")
            state.errors.append(error_msg)
            return None
    
    def _aggregate_results(self, state: ExecutionState) -> Any:
        """
        Deterministically aggregate results from all agents.
        NO interpretation, NO reasoning, just combining.
        """
        results = state.intermediate_results
        
        if not results:
            return None
        
        if len(results) == 1:
            return results[0].get("result")
        
        # For multiple results, return as structured list
        # Do NOT interpret or synthesize meaning
        return {
            "combined_results": [
                {
                    "agent": r.get("agent"),
                    "output": r.get("result")
                }
                for r in results
            ],
            "agent_count": len(results)
        }
    
    def _error_response(self, message: str, state: ExecutionState) -> OrchestratorResponse:
        """Create error response."""
        return OrchestratorResponse(
            status=ExecutionStatus.ERROR.value,
            execution_type="none",
            agents_used=state.agent_order,
            response=None,
            error=message,
            execution_id=state.execution_id
        )
    
    def _log(self, message: str, level: str = "info") -> None:
        """Log orchestrator decisions and execution steps."""
        log_func = getattr(logger, level, logger.info)
        log_func(f"[Orchestrator] {message}")
