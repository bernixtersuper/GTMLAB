# System on AWS

Spec: [001 design §1, §4.4, §8](../specs/001-gtm-lab-agent/design.md) · ADRs [0002](../adr/0002-python-langgraph-and-single-postgres.md), [0006](../adr/0006-aws-and-bedrock.md), [0007](../adr/0007-cheap-models-and-usd-100-cap.md)

**What it shows:** the browser never talks to the database or to Bedrock. Every request goes through the Python service, which is the only thing inside the VPC that can reach RDS. The agent routes (LangGraph, LLM) and the platform routes (no LLM) are two router groups in that one service. So when Bedrock fails, or the kill switch is on, forms, launches, manual decisions and rulings keep working.

![GTM Lab system on AWS](img/01-system-aws.png)

Source: [`src/01-system-aws.html`](src/01-system-aws.html)

The LLM gateway (orange) is the only component that spends Bedrock money; it meters every call and owns the kill switch. Left out to stay within the diagram's node budget: Secrets Manager (DB credentials at boot), AWS Budgets alarms (50/80/100 USD), and the gateway's `llm_call` rows in RDS. See design §7–8.
