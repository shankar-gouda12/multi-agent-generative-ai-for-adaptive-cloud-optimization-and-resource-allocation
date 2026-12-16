"""
Central Generative AI Orchestrator (Coordination Layer — NOT a standalone agent)
1. Receives telemetry analysis from exactly 4 specialist agents:
   - Workload Prediction Agent
   - Anomaly Detection Agent
   - Resource Optimization Agent
   - Cost Optimization Agent
2. Coordinates agents to resolve conflicting goals (Performance/Anomaly SLA vs Cost Optimization).
3. Calls free-tier / open-source LLMs (Groq, Gemini, OpenRouter, Ollama, or OpenAI-compatible)
   with automatic zero-crash deterministic fallback.
4. Attaches transparent metric provenance and exact math formulas to every recommendation.
"""

import json
import httpx
from typing import Dict, Any, List, Optional
from agents.workload_prediction_agent import WorkloadPredictionAgent
from agents.anomaly_detection_agent import AnomalyDetectionAgent
from agents.resource_optimization_agent import ResourceOptimizationAgent
from agents.cost_optimization_agent import CostOptimizationAgent


OPENAI_COMPATIBLE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
}


class GenerativeAIOrchestrator:
    @classmethod
    def _detect_conflicts(
        cls,
        workload: Dict[str, Any],
        anomaly: Dict[str, Any],
        resource: Dict[str, Any],
        cost: Dict[str, Any],
    ) -> List[Dict[str, str]]:
        conflicts: List[Dict[str, str]] = []
        action = resource.get("recommended_action", "MAINTAIN")

        if action in ("SCALE_UP", "INCREASE_RAM"):
            conflicts.append({
                "conflict": "Performance & Anomaly Resolution vs Cost Minimization",
                "agents_involved": "Anomaly Detection Agent + Resource Optimization Agent vs Cost Optimization Agent",
                "resolution": (
                    f"Prioritized SLA & anomaly resolution ({anomaly.get('latest_exec_ms')}ms vs "
                    f"{anomaly.get('sla_target_ms')}ms target; severity={anomaly.get('severity')}) over lower monthly spend."
                ),
            })

        if action in ("SCALE_DOWN", "OPTIMIZE_COST"):
            conflicts.append({
                "conflict": "Cost Savings vs Future Workload Headroom",
                "agents_involved": "Cost Optimization Agent vs Workload Prediction Agent + Anomaly Detection Agent",
                "resolution": (
                    f"Verified predicted CPU ({workload.get('predicted_cpu_next_pct')}%) and anomaly status "
                    f"({anomaly.get('severity')}, {anomaly.get('compliance_pct')}% SLA compliant) remain safe after downsizing."
                ),
            })

        if not conflicts:
            conflicts.append({
                "conflict": "No Major Inter-Agent Conflict",
                "agents_involved": "All 4 Specialist Agents Aligned",
                "resolution": "Workload forecast, anomaly checks, compute capacity, and cloud spend sit in equilibrium.",
            })

        return conflicts

    @classmethod
    def _call_llm_api(
        cls,
        prompt: str,
        llm_config: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        if not llm_config:
            return {"used": False, "provider": "deterministic_coordinator", "text": None, "fallback_reason": "No LLM configured"}

        provider = (llm_config.get("provider") or "none").lower().strip()
        api_key = (llm_config.get("api_key") or "").strip()
        model = (llm_config.get("model_name") or "").strip()
        base_url = (llm_config.get("base_url") or "").strip()

        if provider == "none" or (provider in ("gemini", "groq", "openrouter", "openai") and not api_key):
            return {"used": False, "provider": "deterministic_coordinator", "text": None, "fallback_reason": "Rule coordinator mode"}

        try:
            if provider == "gemini":
                mdl = model or "gemini-2.0-flash"
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={api_key}"
                body = {"contents": [{"parts": [{"text": prompt}]}]}
                resp = httpx.post(url, json=body, timeout=15.0)
                if resp.status_code == 200:
                    data = resp.json()
                    txt = data["candidates"][0]["content"]["parts"][0]["text"]
                    return {"used": True, "provider": f"gemini:{mdl}", "text": txt.strip(), "fallback_reason": None}
                return {"used": False, "provider": "deterministic_fallback", "text": None, "fallback_reason": f"Gemini HTTP {resp.status_code}"}

            elif provider in ("groq", "openrouter", "openai"):
                default_base = OPENAI_COMPATIBLE_URLS.get(provider, "https://api.openai.com/v1")
                endpoint = (base_url or default_base).rstrip("/") + "/chat/completions"
                default_models = {
                    "groq": "openai/gpt-oss-20b",
                    "openrouter": "openrouter/free",
                    "openai": "gpt-4o-mini",
                }
                mdl = model or default_models.get(provider, "gpt-4o-mini")
                headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
                body = {
                    "model": mdl,
                    "messages": [
                        {
                            "role": "system",
                            "content": "You are the Central Cloud AI Coordination Layer synthesizing reports from 4 specialist agents.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.2,
                }
                resp = httpx.post(endpoint, headers=headers, json=body, timeout=15.0)
                if resp.status_code == 200:
                    data = resp.json()
                    txt = data["choices"][0]["message"]["content"]
                    return {"used": True, "provider": f"{provider}:{mdl}", "text": txt.strip(), "fallback_reason": None}
                return {"used": False, "provider": "deterministic_fallback", "text": None, "fallback_reason": f"{provider} HTTP {resp.status_code}"}

            elif provider == "ollama":
                endpoint = (base_url or "http://localhost:11434").rstrip("/") + "/api/generate"
                mdl = model or "llama3.2"
                resp = httpx.post(endpoint, json={"model": mdl, "prompt": prompt, "stream": False}, timeout=20.0)
                if resp.status_code == 200:
                    txt = resp.json().get("response", "")
                    return {"used": True, "provider": f"ollama:{mdl}", "text": txt.strip(), "fallback_reason": None}
                return {"used": False, "provider": "deterministic_fallback", "text": None, "fallback_reason": f"Ollama HTTP {resp.status_code}"}
        except Exception as exc:
            return {"used": False, "provider": "deterministic_fallback", "text": None, "fallback_reason": f"Network/Timeout: {type(exc).__name__}"}

        return {"used": False, "provider": "deterministic_fallback", "text": None, "fallback_reason": "Unsupported provider"}

    @classmethod
    def orchestrate(
        cls,
        node: Dict[str, Any],
        metrics_history: List[Dict[str, Any]],
        llm_config: Optional[Dict[str, Any]] = None,
        custom_input_note: str = "",
    ) -> Dict[str, Any]:
        # Coordinate exactly 4 specialist agents over live monitoring history
        workload_out = WorkloadPredictionAgent.analyze(metrics_history, custom_note=custom_input_note)
        anomaly_out = AnomalyDetectionAgent.analyze(node, metrics_history)
        resource_out = ResourceOptimizationAgent.analyze(node, workload_out, anomaly_out)
        cost_out = CostOptimizationAgent.analyze(node, anomaly_out, resource_out)

        latest_source = metrics_history[-1].get("workload_level", "TELEMETRY") if metrics_history else "NONE"
        provenance = {
            "telemetry_source": f"{node.get('node_type')} / {node.get('provider')} ({latest_source}, {len(metrics_history)} samples)",
            "cost_formula": cost_out.get("formula"),
            "cost_source": cost_out.get("cost_source"),
            "energy_formula": resource_out.get("energy_formula"),
            "forecast_model": f"{workload_out.get('best_model')} (walk-forward chronological 80/20 split)",
            "sla_target": f"exec_ms <= {anomaly_out.get('sla_target_ms')}ms",
        }

        agent_reports = {
            "workload_prediction_agent": workload_out,
            "anomaly_detection_agent": anomaly_out,
            "resource_optimization_agent": resource_out,
            "cost_optimization_agent": cost_out,
            "provenance": provenance,
        }

        conflicts = cls._detect_conflicts(workload_out, anomaly_out, resource_out, cost_out)

        fallback_explanation = (
            f"Decision: {resource_out['recommended_action']} on '{node.get('name')}' "
            f"({resource_out['current_vcpus']} vCPU / {resource_out['current_ram_gb']} GB -> "
            f"{resource_out['target_vcpus']} vCPU / {resource_out['target_ram_gb']} GB). "
            f"Why: {workload_out['summary']} {anomaly_out['summary']} "
            f"{resource_out['summary']} {cost_out['summary']} "
            f"Coordination: {conflicts[0]['resolution']}"
        )

        llm_prompt = (
            "You are the Central Cloud AI Coordination Layer coordinating 4 independent specialist agents.\n"
            f"Target Cloud Resource: {node.get('name')} ({node.get('node_type')}, {node.get('provider')}, {node.get('instance_type')})\n"
            f"4 Specialist Agent Reports JSON:\n{json.dumps(agent_reports, indent=2)}\n"
            f"Resolved Inter-Agent Conflicts:\n{json.dumps(conflicts, indent=2)}\n"
            "Write a concise 3-4 sentence executive explanation stating: (1) current cloud & anomaly condition, "
            "(2) how conflicting priorities across the 4 agents were resolved, and (3) why the final allocation was chosen. "
            "Do NOT invent any numbers outside Agent Reports JSON."
        )

        llm_res = cls._call_llm_api(llm_prompt, llm_config)
        final_explanation = llm_res["text"] if (llm_res["used"] and llm_res["text"]) else fallback_explanation

        return {
            "node_id": node.get("id"),
            "node_name": node.get("name"),
            "workload_summary": {
                "latest_cpu_pct": anomaly_out.get("latest_cpu_pct", 0.0),
                "latest_ram_pct": anomaly_out.get("latest_ram_pct", 0.0),
                "latest_network_mbps": anomaly_out.get("latest_network_mbps", 0.0),
                "latest_exec_ms": anomaly_out.get("latest_exec_ms", 0.0),
                "predicted_cpu_next_pct": workload_out.get("predicted_cpu_next_pct", 0.0),
                "demand_trend": workload_out.get("demand_trend", "STABLE"),
            },
            "agent_reports": agent_reports,
            "conflicts_resolved": conflicts,
            "provenance": provenance,
            "recommended_action": resource_out["recommended_action"],
            "target_vcpus": resource_out["target_vcpus"],
            "target_ram_gb": resource_out["target_ram_gb"],
            "target_hourly_cost_usd": cost_out["target_hourly_usd"],
            "explanation": final_explanation,
            "llm_provider": llm_res["provider"],
            "llm_used": llm_res["used"],
            "fallback_reason": llm_res.get("fallback_reason"),
        }
