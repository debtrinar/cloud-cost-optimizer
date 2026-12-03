"""AI agent (dry-run). A language model reviews the rule engine's output using
tools and records proposals. It cannot change anything in AWS.

Run:  python -m agent.advisor            (uses llm_provider from settings.yaml)
      python -m agent.advisor --no-llm   (template report, no model)
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

import pandas as pd

from agent.collector import DATA_DIR, load_settings

ALLOWED_ACTIONS = {"decommission", "downsize", "schedule", "upsize"}

SYSTEM_PROMPT = """You are a cloud cost advisor for an AWS development environment.

You work in DRY-RUN mode: you can read data and record proposals, but you cannot
change anything in AWS.

Rules:
- Base every statement on tool results. Never invent numbers.
- The rule engine decides the action for each instance. You may only propose the
  action it chose, using propose_action. If you disagree with it, say so in your
  report instead.
- Do not propose anything for instances marked retain or insufficient_data.
- Decommissioning is destructive: always state that human approval is required.
- Finish with a short report: one line per instance (name, action, key numbers),
  then cost context, then anything you are unsure about.
"""

TOOLS = [
    {
        "name": "list_recommendations",
        "description": "List every instance with its rule-engine action, mean CPU, "
        "hours of data observed and the reason for the action.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_instance_details",
        "description": "Get all statistics for one instance (mean/p95/max CPU, "
        "network, off-hours running percentage, tags).",
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Instance Name tag"}},
            "required": ["name"],
        },
    },
    {
        "name": "get_cost_summary",
        "description": "Get the total AWS cost and the cost per service over the "
        "collected period.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "propose_action",
        "description": "Record a PENDING proposal for one instance. Nothing is "
        "executed. The action must match the rule engine's action.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "action": {"type": "string", "enum": sorted(ALLOWED_ACTIONS)},
                "reason": {
                    "type": "string",
                    "description": "One or two sentences using real numbers",
                },
            },
            "required": ["name", "action", "reason"],
        },
    },
]


# ---------------------------------------------------------------- tools ----
def _recs():
    return pd.read_csv(DATA_DIR / "recommendations.csv").fillna("")


def tool_list_recommendations(_args):
    df = _recs()
    cols = ["name", "instance_type", "state", "schedule_tag", "hours_observed",
            "mean_cpu", "action", "reason"]
    return json.loads(df[cols].round(2).to_json(orient="records"))


def tool_get_instance_details(args):
    df = _recs()
    row = df[df["name"] == args.get("name")]
    if row.empty:
        return {"error": f"no instance named {args.get('name')}", "known": df["name"].tolist()}
    return json.loads(row.round(2).to_json(orient="records"))[0]


def tool_get_cost_summary(_args):
    path = DATA_DIR / "costs.csv"
    if not path.exists():
        return {"error": "costs.csv not found; run the collector without --skip-costs"}
    try:
        df = pd.read_csv(path)
        by_service = df.groupby("service")["cost_usd"].sum().round(4).sort_values(ascending=False)
        return {
            "days_covered": int(df["date"].nunique()),
            "total_usd": round(float(df["cost_usd"].sum()), 4),
            "by_service_usd": by_service.to_dict(),
        }
    except Exception as e:  # empty or malformed file
        return {"error": f"could not read costs.csv: {e}"}


def tool_propose_action(args):
    """GUARDRAIL: only the rule engine's action may be proposed, and it is only
    recorded as pending. Nothing is executed."""
    df = _recs()
    name = args.get("name")
    row = df[df["name"] == name]
    if row.empty:
        return {"error": f"no instance named {name}", "known": df["name"].tolist()}

    action = args.get("action")
    if action not in ALLOWED_ACTIONS:
        return {"error": f"action must be one of {sorted(ALLOWED_ACTIONS)}"}

    rule_action = row.iloc[0]["action"]
    if action != rule_action:
        return {
            "error": f"the rule engine says '{rule_action}' for this instance. You may "
            "only propose that action. Explain any disagreement in your report."
        }

    path = DATA_DIR / "proposals.json"
    proposals = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    proposals[name] = {
        "action": action,
        "reason": args.get("reason", ""),
        "status": "pending",
        "proposed_at": datetime.now(timezone.utc).isoformat(),
    }
    path.write_text(json.dumps(proposals, indent=2), encoding="utf-8")
    return {"ok": True, "status": "pending", "note": "Dry run: nothing was changed in AWS."}


TOOL_FUNCTIONS = {
    "list_recommendations": tool_list_recommendations,
    "get_instance_details": tool_get_instance_details,
    "get_cost_summary": tool_get_cost_summary,
    "propose_action": tool_propose_action,
}


# ------------------------------------------------------------ audit log ----
def log_event(event):
    """Append one line to the audit log."""
    event["time"] = datetime.now(timezone.utc).isoformat()
    DATA_DIR.mkdir(exist_ok=True)
    with open(DATA_DIR / "agent_log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")


def run_tool(name, args):
    func = TOOL_FUNCTIONS.get(name)
    if func is None:
        output = {"error": f"unknown tool {name}"}
    else:
        try:
            output = func(args)
        except Exception as e:
            output = {"error": str(e)}
    text = json.dumps(output)
    log_event({"type": "tool_call", "tool": name, "input": args, "output": text[:500]})
    return text


# --------------------------------------------------------------- brains ----
OLLAMA_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": t["name"],
            "description": t["description"],
            "parameters": t["input_schema"],
        },
    }
    for t in TOOLS
]


def run_agent_ollama(model, user_prompt, max_turns=12):
    """Agent loop using a free local model through Ollama."""
    import ollama

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    for _ in range(max_turns):
        response = ollama.chat(model=model, messages=messages, tools=OLLAMA_TOOLS)
        messages.append(response.message)

        if not response.message.tool_calls:
            return response.message.content or ""

        for call in response.message.tool_calls:
            output = run_tool(call.function.name, dict(call.function.arguments))
            messages.append(
                {"role": "tool", "tool_name": call.function.name, "content": output}
            )
    return "Stopped: the agent used too many steps."


def run_agent_claude(model, user_prompt, max_turns=12):
    """Same loop using the Claude API (paid; only if llm_provider is claude)."""
    import anthropic

    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": user_prompt}]
    for _ in range(max_turns):
        response = client.messages.create(
            model=model,
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")

        results = []
        for block in response.content:
            if block.type == "tool_use":
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": run_tool(block.name, block.input),
                    }
                )
        messages.append({"role": "user", "content": results})
    return "Stopped: the agent used too many steps."


def template_report():
    """No-LLM mode: build the report straight from the rule engine's output."""
    df = _recs()
    lines = ["Cost advisor report (template mode, no LLM)", ""]
    for _, r in df.iterrows():
        lines.append(f"- {r['name']}: {r['action']} ({r['reason']})")
        if r["action"] in ALLOWED_ACTIONS:
            tool_propose_action(
                {"name": r["name"], "action": r["action"], "reason": r["reason"]}
            )
    lines.append("")
    lines.append("Decommissioning requires human approval. Dry run: nothing was changed in AWS.")
    return "\n".join(lines)


# ------------------------------------------------------------------ main ----
def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Dry-run cost advisor agent")
    parser.add_argument(
        "--prompt",
        default="Review the current state of the dev environment, record a proposal "
        "for every instance that needs an action, then give me the report.",
    )
    parser.add_argument(
        "--no-llm", action="store_true", help="Template report, no model needed"
    )
    args = parser.parse_args()

    if not (DATA_DIR / "recommendations.csv").exists():
        sys.exit("No recommendations.csv. Run the collector and then: python -m agent.rules")

    settings = load_settings()
    provider = "none" if args.no_llm else settings.get("llm_provider", "ollama")

    if provider == "none":
        print("Running advisor in template mode (no LLM)...\n")
        report = template_report()
    elif provider == "ollama":
        model = settings.get("ollama_model", "qwen3:8b")
        print(f"Running advisor agent (dry run) with local model {model}...\n")
        report = run_agent_ollama(model, args.prompt)
    elif provider == "claude":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit("ANTHROPIC_API_KEY is not set. Run: set ANTHROPIC_API_KEY=your-key")
        model = settings.get("agent_model", "claude-sonnet-5-5")
        print(f"Running advisor agent (dry run) with Claude model {model}...\n")
        report = run_agent_claude(model, args.prompt)
    else:
        sys.exit(f"Unknown llm_provider: {provider}")

    log_event({"type": "final_report", "provider": provider, "text": report})
    print(report)
    print(f"\nAudit log: {DATA_DIR / 'agent_log.jsonl'}")
    print(f"Proposals: {DATA_DIR / 'proposals.json'}")


if __name__ == "__main__":
    main()