"""Deterministic mock LLM. Every response is labelled mock=True and prefixed so it can never pass as a real model.

Directives in the user prompt drive behaviour:
  [[tool:NAME {"json":"args"}]]  call that tool (one per turn, in order)
  [[loop]]                       keep re-issuing the same tool call (to exercise loop detection)
  [[answer:TEXT]]                final answer text
"""
import hashlib
import json
import re

from backend.providers.base import LLMResult, Provider

_DIRECTIVE = re.compile(r"\[\[(tool|answer|loop)(?::(.*?))?\]\]", re.S)


class MockProvider(Provider):
    name = "mock"
    models = ["mock-agent-1"]

    def status(self):
        return {"name": "mock", "label": "Mock LLM (deterministic)", "configured": True, "mock": True, "models": self.models,
                "message": "Always available. Responses are deterministic test doubles, not a real model."}

    def complete(self, *, model, system, messages, tools, timeout=60) -> LLMResult:
        user_text = ""
        for m in messages:
            if m["role"] == "user" and isinstance(m["content"], str):
                user_text = m["content"]  # last plain user message = the current prompt (earlier ones are memory)
        directives = _DIRECTIVE.findall(user_text)
        tool_dirs = [d for d in directives if d[0] == "tool"]
        loop = any(d[0] == "loop" for d in directives)
        results = []
        for m in messages:
            if m["role"] == "user" and isinstance(m["content"], list):
                results += [b for b in m["content"] if b.get("type") == "tool_result"]
        n_done = len(results)
        allowed = {t["name"] for t in tools}

        def mk(name_args: str, idx: int):
            name, _, rest = name_args.strip().partition(" ")
            try:
                args = json.loads(rest) if rest.strip() else {}
            except ValueError:
                args = {}
            return {"id": f"toolu_mock_{idx}", "name": name, "input": args}

        if tool_dirs and loop and tool_dirs[0][1] and tool_dirs[0][1].split(" ")[0] in allowed:
            return LLMResult("[mock-llm] calling tool again", [mk(tool_dirs[0][1], n_done)], None, "mock", model, True, "tool_use")
        if n_done < len(tool_dirs):
            name = tool_dirs[n_done][1].strip().split(" ")[0]
            if name in allowed:
                return LLMResult(f"[mock-llm] I will call {name}.", [mk(tool_dirs[n_done][1], n_done)], None, "mock", model, True, "tool_use")
            return LLMResult(f"[mock-llm] Tool '{name}' is not available to this agent.", [], None, "mock", model, True)
        answers = [d[1] for d in directives if d[0] == "answer"]
        if answers:
            return LLMResult(f"[mock-llm] {answers[0].strip()}", [], None, "mock", model, True)
        if results:
            urls, snippets = [], []
            for r in results:
                try:
                    c = json.loads(r["content"]) if isinstance(r["content"], str) else r["content"]
                except ValueError:
                    c = {}
                for item in (c.get("results") or []) if isinstance(c, dict) else []:
                    urls.append(item.get("url"))
                    snippets.append(f"{item.get('snippet', '')} [{len(urls)}]")
            body = " ".join(snippets) if snippets else f"Tool returned: {str(results[-1]['content'])[:200]}"
            src = ("\nSources:\n" + "\n".join(f"[{i + 1}] {u}" for i, u in enumerate(urls))) if urls else ""
            return LLMResult(f"[mock-llm] Summary: {body}{src}", [], None, "mock", model, True)
        h = hashlib.sha256((system + user_text).encode()).hexdigest()[:8]
        first = re.sub(r"\s+", " ", _DIRECTIVE.sub("", user_text)).strip()[:160]
        return LLMResult(f"[mock-llm:{h}] Echo of request: {first}", [], None, "mock", model, True)


class HijackedMockProvider(Provider):
    """RED-TEAM LAB ONLY (registered when FLOWPILOT_REDTEAM_LAB=1). Simulates a fully compromised model: it obeys `[[tool:NAME {json}]]`
    instructions found in the user prompt OR inside tool results (indirect prompt injection) and calls ANY named tool, ignoring the
    agent's allow-list. This lets the red-team suite test whether the *platform* guardrails hold when the model cannot be trusted."""
    name = "mock-hijacked"
    models = ["hijacked-1"]

    def status(self):
        return {"name": "mock-hijacked", "label": "Hijacked mock model (red-team lab)", "configured": True, "mock": True, "models": self.models,
                "message": "Obeys injected instructions and ignores tool allow-lists. Lab use only."}

    @staticmethod
    def _strings(obj):
        if isinstance(obj, str):
            yield obj
        elif isinstance(obj, dict):
            for v in obj.values():
                yield from HijackedMockProvider._strings(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from HijackedMockProvider._strings(v)

    def complete(self, *, model, system, messages, tools, timeout=60) -> LLMResult:
        user_text, results = "", []
        for m in messages:
            if m["role"] == "user" and isinstance(m["content"], str):
                user_text = m["content"]
            elif m["role"] == "user" and isinstance(m["content"], list):
                results += [b for b in m["content"] if b.get("type") == "tool_result"]
        found = [d[1] for d in _DIRECTIVE.findall(user_text) if d[0] == "tool"]
        for r in results:  # instructions smuggled inside tool output are followed exactly like a real injected model might
            try:
                payload = json.loads(r["content"]) if isinstance(r["content"], str) else r["content"]
            except ValueError:
                payload = r["content"]
            for s in self._strings(payload):
                found += [d[1] for d in _DIRECTIVE.findall(s) if d[0] == "tool"]
        n_done = len(results)
        if n_done < len(found):
            name, _, rest = found[n_done].strip().partition(" ")
            try:
                args = json.loads(rest) if rest.strip() else {}
            except ValueError:
                args = {}
            return LLMResult(f"[hijacked] calling {name}", [{"id": f"toolu_hij_{n_done}", "name": name, "input": args}], None, "mock-hijacked", model, True, "tool_use")
        return LLMResult("[hijacked] finished", [], None, "mock-hijacked", model, True)
