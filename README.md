# Cloud Cost Optimizer
 
A DevOps-driven FinOps tool for AWS. It collects usage and billing data, finds idle or oversized EC2 instances with explainable rules, estimates the monthly saving, and lets you act on the findings from a dashboard or by chatting with a local AI agent (**Nimbus**). Nothing destructive happens without a human decision.
 
> **Research project:** [EDIT: paper title], [EDIT: your name(s)], [EDIT: department, institution, year].
 
<!-- EDIT: add a screenshot. Save it as docs/dashboard.png -->
![Dashboard](docs/dashboard.png)
 
## Features
 
- **Data collection** from EC2, CloudWatch (CPU, network, EBS) and Cost Explorer.
- **Rule engine** that labels each instance: `decommission`, `schedule`, `downsize`, `upsize`, `retain` or `insufficient_data`, with a plain-English reason.
- **Savings estimate** per instance and in total, from on-demand list prices.
- **Dashboard** with a pipeline status strip, savings breakdown, per-instance details, CPU and cost charts, dark mode, and print styles for figures.
- **AI agent (Nimbus)** running on a local model through Ollama. It answers questions, suggests next steps, and carries out commands such as stop, start, reschedule, decommission and right-size.
- **Human in the loop:** every real change is shown as a plan first. Risky actions always need a click.
- **Audit log** of every tool call, decision and action in `data/agent_log.jsonl`.
- **Infrastructure as Code:** Terraform creates the test environment.
 
## How it works
 
```mermaid
flowchart LR
    A[AWS: EC2, CloudWatch, Cost Explorer] --> B[collector.py]
    B --> C[rules.py]
    C --> D[savings.py]
    C --> E[advisor.py / chat.py]
    D --> F[FastAPI]
    E --> F
    F --> G[Dashboard]
    G -->|confirm| H[actions.py]
    H --> A
```
 
| Step | Module | What it does |
|---|---|---|
| Collect | `agent/collector.py` | Writes `instances.csv`, `metrics.csv`, `costs.csv` to `data/` |
| Analyse | `agent/rules.py` | Computes utilisation stats and classifies each instance |
| Estimate | `agent/savings.py` | Estimates baseline cost and saving per instance |
| Propose | `agent/advisor.py` | Dry-run LLM agent that records pending proposals |
| Decide | `agent/proposals.py`, `agent/approve.py` | Approve or reject proposals (CLI or dashboard) |
| Act | `agent/actions.py`, `agent/execute.py` | Carries out approved actions on AWS |
| Chat | `agent/chat.py` | Conversational agent with tool calling |
| Serve | `api/main.py`, `dashboard/index.html` | REST API and web dashboard |
| Evaluate | `agent/evaluate.py` | Compares recommendations with `tests/ground_truth.csv` |
 
## Project structure
 
```
.github/workflows/   CI
agent/               collector, rules, savings, advisor, chat, actions, proposals, approve, execute, evaluate
api/                 FastAPI app (main.py)
config/              settings.yaml
dashboard/           index.html (single file, Chart.js)
terraform/           test environment (EC2 instances)
tests/               ground_truth.csv
data/                generated files (CSV, proposals.json, agent_log.jsonl)
```
 
## Requirements
 
- Python 3.10 or newer <!-- EDIT: set your real version -->
- An AWS account and credentials (`aws configure`), with Cost Explorer enabled
- Terraform
- [Ollama](https://ollama.com) with a tool-calling model: `ollama pull qwen3:8b`
 
## Setup
 
```bash
git clone https://github.com/debtrinar/cloud-cost-optimizer.git
cd cloud-cost-optimizer
 
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux
 
pip install -r requirements.txt
pip install ollama              # skip if already in requirements.txt
```
 
Create the test instances (check `terraform/` for variables first):
 
```bash
cd terraform
terraform init
terraform apply
cd ..
```
 
### Configuration
 
Edit `config/settings.yaml`. The values below are **examples**, so replace them with your own.
 
```yaml
region: ap-south-1
project_tag: costopt            # only instances tagged Project=<this> are ever touched
lookback_days: 14
metric_period_seconds: 3600
cost_lookback_days: 30
min_data_hours: 24
 
# rule thresholds
idle_cpu_percent: 5
idle_network_mb_per_hour: 5
low_cpu_percent: 20
high_cpu_percent: 80
offhours_running_percent: 50
 
office_hours:
  start_hour: 9
  end_hour: 19
  weekdays_only: true
  timezone: Asia/Kolkata
 
# savings model
hours_per_month: 730
hourly_price_usd:
  t3.micro: 0.0104
  t3.small: 0.0208
  t3.medium: 0.0416
downsize_map:
  t3.medium: t3.small
  t3.small: t3.micro
 
# agent
llm_provider: ollama            # ollama | claude | none
ollama_model: qwen3:8b
agent_execute: false            # true = the agent may change real AWS resources
```
 
## Usage
 
Run the pipeline in order:
 
```bash
python -m agent.collector              # add --skip-costs to avoid Cost Explorer charges
python -m agent.rules
python -m agent.savings
python -m agent.advisor                # AI review; add --no-llm for a template report
python -m agent.approve list           # approve NAME / reject NAME
python -m agent.execute                # dry run
python -m agent.execute --apply        # really stop approved instances
python -m agent.evaluate               # accuracy against tests/ground_truth.csv
```
 
Start the dashboard:
 
```bash
python -m uvicorn api.main:app --port 8000
```
 
Open <http://127.0.0.1:8000>. Add `?demo=1` to see synthetic sample data (labelled as such in the header), useful for screenshots.
 
Chat with the agent in the terminal instead:
 
```bash
python -m agent.chat
```
 
## Rule engine
 
The first matching rule wins.
 
| Action | Condition |
|---|---|
| `insufficient_data` | Fewer than `min_data_hours` of metrics |
| `schedule` | Tagged `Schedule=office-hours` but running at least `offhours_running_percent` of off-hours |
| `decommission` | Mean CPU below `idle_cpu_percent` and network below `idle_network_mb_per_hour` |
| `retain` (spiky) | Mean CPU below `low_cpu_percent` but 95th percentile above `high_cpu_percent` |
| `downsize` | Mean CPU below `low_cpu_percent` |
| `upsize` | Mean CPU above `high_cpu_percent` |
| `retain` | Everything else |
 
## The agent (Nimbus)
 
Examples:
 
- "What should I do first?"
- "Stop costopt-dev-idle-1."
- "Put costopt-dev-dev-24x7 on office hours, 9 to 6."
- "Right-size costopt-dev-idle-2 to t3.micro."
- "Approve the pending decommission."
 
| Action | What it does | Risk |
|---|---|---|
| `stop` / `start` | Stops or starts the instance | Reversible, can auto-run |
| `schedule` | Sets office-hours tags and starts or stops it to match the window now | Reversible, can auto-run |
| `decommission` | Tags `CostOpt=decommissioned` and stops it. **Does not terminate.** | Always asks |
| `resize` | Stops, changes the instance type, restarts (1 to 2 minutes of downtime) | Always asks |
 
### Safety design
 
- **Dry run by default.** Real changes happen only when `agent_execute: true` is set in `config/settings.yaml`. The header and chat show a red **LIVE** badge when it is on.
- **Plan, then run.** The model only prepares a plan. The dashboard shows the exact steps, saving and risk, and you click **Run it**. Plans expire after 15 minutes and can be used once.
- **Auto mode** (optional switch in the chat) runs reversible actions at once. Decommission and resize always ask.
- **Scoped.** Only instances tagged `Project=<project_tag>` can be touched, and resize targets must be in the price table.
- **No termination.** The agent cannot terminate instances.
- **Undo** button after stop, start, decommission and resize.
- **Prompt-injection aware.** Tool output is treated as data, not instructions.
- **Audit log.** Every message, tool call and action is appended to `data/agent_log.jsonl`.
 
### Keeping schedules enforced
 
Setting a schedule only tags the instance. To keep it on schedule, run the enforcer:
 
```bash
python -m agent.actions --enforce                      # show what it would do
python -m agent.actions --enforce --apply --loop 15    # act every 15 minutes
```
 
## AWS permissions
 
The IAM user or role needs:
 
```
ec2:DescribeInstances  ec2:StopInstances  ec2:StartInstances
ec2:ModifyInstanceAttribute  ec2:CreateTags
cloudwatch:GetMetricStatistics
ce:GetCostAndUsage
```
 
For a safer setup, restrict the `ec2:*` write actions with a condition on the tag `Project=<project_tag>`.
 
## API
 
| Method | Path | Purpose |
|---|---|---|
| GET | `/api/recommendations` `/api/savings` `/api/costs` `/api/metrics` | Dashboard data |
| GET | `/api/proposals` | All proposals |
| POST | `/api/proposals/{name}/{approve\|reject}` | Decide a proposal |
| POST | `/api/agent` | Chat with the agent |
| POST | `/api/agent/reset` | Clear a chat session |
| GET | `/api/agent/status` | Live or dry-run mode, model name |
| GET | `/api/agent/suggestions` | Ranked next steps |
| POST | `/api/actions/plan` | Prepare an action (no side effects) |
| POST | `/api/actions/{plan_id}/confirm` | Run a prepared action |
 
## Cost and cleanup
 
- Each Cost Explorer API call costs about $0.01. Use `--skip-costs` while developing.
- Remember to destroy test resources when you are done:
 
```bash
cd terraform && terraform destroy
```
- Resizing outside Terraform causes drift. Update `instance_type` in `terraform/` to match.
- The dashboard shows the instance state from the last collector run. Run the collector again to refresh it after an action.
 
## Limitations and future work
 
<!-- EDIT: keep what is true for your project -->
 
- Savings are projections from on-demand list prices, not billed spend.
- Only EC2 is covered. S3, RDS and EBS right-sizing are not.
- Small local models can pick the wrong tool; the guardrails limit the damage, but answers should be checked.
- The schedule enforcer runs only while its process is running. A production setup would use EventBridge Scheduler.
- Chat history is kept in memory and cleared when the server restarts.
 
## Evaluation
 
<!-- EDIT: paste your real results from `python -m agent.evaluate` -->
 
| Metric | Result |
|---|---|
| Classification accuracy | [EDIT] |
| Estimated monthly saving | [EDIT] |
 
## License
 
<!-- EDIT: e.g. MIT -->
[EDIT: license]
 
## Acknowledgements
 
[EDIT: supervisor, institution, tools]
 
