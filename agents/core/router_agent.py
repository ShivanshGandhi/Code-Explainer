"""
Router Agent - Production LLM-based Intent Classifier.

Fast, cached, multi-tier routing with logit extraction.
Target latency: <50ms after warmup.
"""
from typing import Any, Dict, List, Tuple, Optional
from functools import lru_cache
import hashlib
import time
import re


VALID_CAPABILITIES = [
    "metrics", "architecture", "graph", "code_search",
    "explanation", "summarization", "analysis"
]

INTENT_MAP = {
    "metrics": "metrics_query",
    "architecture": "architecture_analysis",
    "graph": "dependency_query",
    "code_search": "search",
    "explanation": "code_explanation",
    "summarization": "summarization",
    "analysis": "code_analysis"
}

KEYWORD_RULES = [
    (["architecture", "design", "structure", "system design"], "architecture", 0.85),
    (["metric", "complexity", "coverage", "statistics"], "metrics", 0.83),
    (["explain", "how does", "what does", "why"], "explanation", 0.80),
    (["find", "search", "locate", "where is"], "code_search", 0.80),
    (["graph", "dependencies", "call graph", "imports"], "graph", 0.80),
    (["summarize", "summary", "overview", "tldr"], "summarization", 0.80),
    (["analyze", "review", "bugs", "issues", "audit"], "analysis", 0.78),
]

DEFAULT_RESULT = {
    "intent": "unknown",
    "confidence": 0.0,
    "automation_possible": False,
    "agents_required": []
}


class RouterAgent:
    """
    Production LLM-based router with multi-tier classification.
    
    Tier 1: LRU cache lookup
    Tier 2: Keyword matching
    Tier 3: LLM logit classification
    Tier 4: Default fallback
    """
    
    _model = None
    _tokenizer = None
    _device = None
    _capability_token_ids = None
    _initialized = False
    
    _cache = {}
    _cache_order = []
    _cache_max = 2000
    
    _stats = {
        "total_queries": 0,
        "cache_hits": 0,
        "keyword_matches": 0,
        "llm_classifications": 0,
        "fallbacks": 0,
        "latencies": []
    }
    
    def __init__(self, load_model: bool = True):
        self.name = "Router"
        
        if load_model and not RouterAgent._initialized:
            self._initialize()
    
    def _initialize(self):
        """Full initialization with warmup."""
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            
            if torch.backends.mps.is_available():
                device = "mps"
                dtype = torch.float16
            elif torch.cuda.is_available():
                device = "cuda"
                dtype = torch.float16
            else:
                device = "cpu"
                dtype = torch.float32
            
            model_name = "Qwen/Qwen2.5-1.5B-Instruct"
            
            RouterAgent._tokenizer = AutoTokenizer.from_pretrained(model_name, use_fast=True)
            RouterAgent._model = AutoModelForCausalLM.from_pretrained(
                model_name, torch_dtype=dtype
            ).to(device)
            
            RouterAgent._model.eval()
            for param in RouterAgent._model.parameters():
                param.requires_grad = False
            
            RouterAgent._device = device
            
            token_ids = []
            for cap in VALID_CAPABILITIES:
                ids = RouterAgent._tokenizer.encode(" " + cap, add_special_tokens=False)
                token_ids.append(ids[0] if ids else RouterAgent._tokenizer.unk_token_id)
            RouterAgent._capability_token_ids = torch.tensor(token_ids, device=device)
            
            for _ in range(3):
                self._llm_classify("warmup query")
            
            RouterAgent._initialized = True
            
        except Exception as e:
            RouterAgent._initialized = False
    
    def route(self, query: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Main routing method with multi-tier classification."""
        start = time.perf_counter()
        RouterAgent._stats["total_queries"] += 1
        
        if not query or not query.strip():
            return DEFAULT_RESULT.copy()
        
        query = query[:500].strip()
        query_lower = query.lower()
        query_hash = hashlib.md5(query_lower.encode()).hexdigest()
        
        cached = self._cache_get(query_hash)
        if cached:
            RouterAgent._stats["cache_hits"] += 1
            self._record_latency(start)
            return cached
        
        keyword_result = self._keyword_match(query_lower)
        if keyword_result and keyword_result["confidence"] >= 0.75:
            RouterAgent._stats["keyword_matches"] += 1
            self._cache_put(query_hash, keyword_result)
            self._record_latency(start)
            return keyword_result
        
        if RouterAgent._initialized:
            llm_result = self._llm_classify(query)
            if llm_result:
                RouterAgent._stats["llm_classifications"] += 1
                self._cache_put(query_hash, llm_result)
                self._record_latency(start)
                return llm_result
        
        RouterAgent._stats["fallbacks"] += 1
        fallback = keyword_result if keyword_result else DEFAULT_RESULT.copy()
        self._record_latency(start)
        return fallback
    
    def _cache_get(self, key: str) -> Optional[Dict]:
        """LRU cache lookup."""
        if key in RouterAgent._cache:
            RouterAgent._cache_order.remove(key)
            RouterAgent._cache_order.append(key)
            return RouterAgent._cache[key].copy()
        return None
    
    def _cache_put(self, key: str, value: Dict):
        """LRU cache insert."""
        if key in RouterAgent._cache:
            RouterAgent._cache_order.remove(key)
        elif len(RouterAgent._cache) >= RouterAgent._cache_max:
            oldest = RouterAgent._cache_order.pop(0)
            del RouterAgent._cache[oldest]
        
        RouterAgent._cache[key] = value.copy()
        RouterAgent._cache_order.append(key)
    
    def _keyword_match(self, query: str) -> Optional[Dict[str, Any]]:
        """Tier 2: Keyword-based classification."""
        for keywords, capability, confidence in KEYWORD_RULES:
            for kw in keywords:
                if kw in query:
                    return {
                        "intent": INTENT_MAP.get(capability, capability),
                        "confidence": confidence,
                        "automation_possible": False,
                        "agents_required": [capability]
                    }
        return None
    
    def _llm_classify(self, query: str) -> Optional[Dict[str, Any]]:
        """Tier 3: LLM logit-based classification."""
        import torch
        import torch.nn.functional as F
        
        if not RouterAgent._initialized or RouterAgent._model is None:
            return None
        
        try:
            model = RouterAgent._model
            tokenizer = RouterAgent._tokenizer
            device = RouterAgent._device
            token_ids = RouterAgent._capability_token_ids
            
            prompt = f"Category for: {query}\nAnswer:"
            
            inputs = tokenizer(
                prompt,
                return_tensors="pt",
                truncation=True,
                max_length=64
            ).to(device)
            
            with torch.inference_mode():
                outputs = model(**inputs)
                logits = outputs.logits[:, -1, :]
            
            cap_logits = logits[0, token_ids]
            probs = F.softmax(cap_logits, dim=0)
            
            sorted_indices = torch.argsort(probs, descending=True)
            agents = []
            for idx in sorted_indices:
                prob = probs[idx].item()
                if prob >= 0.7:
                    agents.append(VALID_CAPABILITIES[idx.item()])
                if len(agents) >= 4:
                    break
            
            top_confidence = min(0.95, probs[sorted_indices[0]].item())
            
            if not agents:
                return {
                    "intent": "unknown",
                    "confidence": round(top_confidence, 2),
                    "automation_possible": False,
                    "agents_required": []
                }
            
            return {
                "intent": INTENT_MAP.get(agents[0], agents[0]),
                "confidence": round(top_confidence, 2),
                "automation_possible": False,
                "agents_required": agents
            }
            
        except Exception:
            return None
    
    def _record_latency(self, start: float):
        """Record query latency."""
        latency_ms = (time.perf_counter() - start) * 1000
        RouterAgent._stats["latencies"].append(latency_ms)
        if len(RouterAgent._stats["latencies"]) > 1000:
            RouterAgent._stats["latencies"] = RouterAgent._stats["latencies"][-500:]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get performance statistics."""
        latencies = RouterAgent._stats["latencies"]
        total = RouterAgent._stats["total_queries"]
        
        avg_latency = sum(latencies) / len(latencies) if latencies else 0
        sorted_lat = sorted(latencies)
        p95_latency = sorted_lat[int(len(sorted_lat) * 0.95)] if len(sorted_lat) >= 20 else avg_latency
        cache_rate = RouterAgent._stats["cache_hits"] / total if total else 0
        
        return {
            "total_queries": total,
            "avg_latency_ms": round(avg_latency, 2),
            "p95_latency_ms": round(p95_latency, 2),
            "cache_hit_rate": round(cache_rate, 2),
            "cache_hits": RouterAgent._stats["cache_hits"],
            "keyword_matches": RouterAgent._stats["keyword_matches"],
            "llm_classifications": RouterAgent._stats["llm_classifications"],
            "fallbacks": RouterAgent._stats["fallbacks"]
        }
    
    def execute(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        """Compatibility method."""
        query = inputs.get("query", "")
        result = self.route(query)
        return {"status": "success", "data": result, "agent": self.name}


