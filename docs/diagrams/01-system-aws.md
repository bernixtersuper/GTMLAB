# System on AWS

Spec: [001 design §1, §4.4, §8](../specs/001-gtm-lab-agent/design.md) · ADRs [0002](../adr/0002-python-langgraph-and-single-postgres.md), [0006](../adr/0006-aws-and-bedrock.md), [0007](../adr/0007-cheap-models-and-usd-100-cap.md)

**What it shows:** the browser never talks to the database or to Bedrock. Every request goes through the Python service, which is the only thing inside the VPC that can reach RDS. The LLM path (solid, through the agent graph) and the no-LLM path (dashed, platform routers) share that service. So when Bedrock fails, or the kill switch is on, forms, launches, manual decisions and rulings keep working.

```mermaid
flowchart LR
  subgraph clients["Browsers (phone or laptop)"]
    team["Team<br/>chat · timeline · checkpoints"]
    jury["Juror / mentor / organizer<br/>timelines · rulings · briefs"]
  end

  subgraph aws["AWS us-east-1"]
    amp["Amplify Hosting<br/>Next.js (UI only, no DB access)"]
    alb["ALB<br/>HTTPS · SSE · idle 300 s"]

    subgraph vpc["VPC (public subnets, no NAT)"]
      subgraph svc["ECS Fargate: agent service (Python, 1–2 tasks)"]
        api["FastAPI<br/>JWT → role, team_id"]
        graphs["LangGraph<br/>coach · jury Q&A · assessor · brief"]
        plat["Platform routers<br/>forms · launch · decisions · rulings<br/>(no LLM)"]
        engine["Engine package<br/>deterministic, in-process"]
        gw["LLM gateway<br/>model per role · effort · cache<br/>spend meter · kill switch"]
      end
      rds[("RDS Postgres<br/>platform + engine + agent<br/>+ LangGraph checkpoints")]
    end

    bedrock["Amazon Bedrock (mantle)<br/>Haiku 5.5 · Sonnet 5.5"]
    sm["Secrets Manager"]
    budget["AWS Budgets<br/>alarm 50 / 80 / 100 USD"]
  end

  team -- "HTTPS" --> amp
  jury -- "HTTPS" --> amp
  amp -- "fetch + SSE, Bearer JWT" --> alb
  alb --> api
  api -- "chat, brief, Q&A" --> graphs
  api -. "fallback path: always on" .-> plat
  graphs -- "tool calls" --> engine
  plat -. "launch, survey" .-> engine
  graphs -- "every LLM call" --> gw
  gw -- "InvokeModel (IAM role,<br/>2 model ARNs only)" --> bedrock
  graphs -- "checkpointer, decisions" --> rds
  plat -. "SQL (RLS by team_id)" .-> rds
  gw -- "llm_call rows (USD)" --> rds
  engine -- "launches, traction" --> rds
  svc -- "DB creds at boot" --> sm

  classDef llm stroke:#d97706,stroke-width:2px
  classDef fallback stroke-dasharray:5 4
  class graphs,gw,bedrock llm
  class plat fallback
```

Orange outline marks the components on the LLM path, the only ones that spend Bedrock money. Dashed marks the no-LLM path.
