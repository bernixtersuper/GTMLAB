# Everything runs on AWS, with Claude through Amazon Bedrock, in us-east-1

Organizers chose AWS as the only infrastructure provider. All services run in **us-east-1**:

- **Agent service:** ECS Fargate, 1 task (2 during the event), public subnet with no NAT gateway, behind an ALB with SSE.
- **Database:** RDS for PostgreSQL `db.t4g.micro`, single-AZ, with point-in-time recovery and a snapshot before the event.
- **Next.js:** Amplify Hosting.
- **Secrets:** Secrets Manager.

Claude is called through Bedrock's Messages-API endpoint (`bedrock-mantle`) with the official `anthropic` SDK's `AnthropicBedrockMantle` client inside LangGraph nodes. That gives the full Messages API: effort, structured outputs, prompt caching and mid-conversation system messages. The Converse API is not used.

We picked us-east-1 because Claude isn't offered in-region in São Paulo (sa-east-1), and splitting regions adds latency for no gain. About 130 ms of extra round-trip time from Buenos Aires is negligible next to model latency.

## Considered Options

- **Vercel + Anthropic API (the roadmap's original plan):** replaced by the AWS-only decision.
- **sa-east-1 for compute, us-east-1 for Bedrock:** lower latency for the UI, but two regions to run.
- **Aurora Serverless v2:** a 0.5 ACU minimum costs about 3× `db.t4g.micro` for this load.
- **Multi-AZ RDS:** doubles database cost. The plain-form fallback (FR-19) plus point-in-time recovery cover a single-AZ failure for a one-night event.
- **AgentCore Runtime / Lambda:** cheaper when idle, but Fargate is the simplest way to run a long-lived SSE + LangGraph + Postgres-checkpointer service without platform-specific adapters. Revisit if Fargate cost becomes a problem.

## Consequences

- Amplify's server-side compute can't reach the private RDS, so **Next.js never touches the database**. Every read and write goes through the Python service's API (agent routes + no-LLM platform routes).
- Bedrock has no server-side refusal fallback. We check `stop_reason == "refusal"` and reply with a fixed Spanish message.
- Model access must be enabled in the AWS account before T-01.
- The infrastructure is torn down after the 30-day retention window (OQ-08), keeping only a final snapshot.
