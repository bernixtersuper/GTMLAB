# Everything runs in sa-east-1; Claude through InvokeModel with global inference profiles

Supersedes the region and endpoint parts of ADR-0006. On 2026-12-01 the team asked not to use us-east-1 (it holds the account's other project) and to pick a region that benefits users in Argentina. **sa-east-1 (São Paulo)** is about 30–40 ms from Buenos Aires versus about 130 ms for us-east-1.

Bedrock's mantle endpoint in sa-east-1 serves no Claude models (checked 2026-12-01 with `GET /v1/models`), and even in us-east-1 it doesn't list Haiku 5.5 or Sonnet 5.5 for this account. In sa-east-1, Claude is offered only through **global cross-region inference profiles** on `bedrock-runtime`. So the service uses the `anthropic` SDK's `AsyncAnthropicBedrock` client (InvokeModel / InvokeModelWithResponseStream) with model IDs `global.anthropic.claude-haiku-5-5` and `global.anthropic.claude-sonnet-5-5`. A live call from sa-east-1 to `global.anthropic.claude-haiku-4-5` answered in 1.6 s.

Global profiles bill the base on-demand rate, so the spend meter uses base prices (Haiku 0.10 / 0.50, Sonnet 2 / 10 per MTok).

## Considered Options

- **us-east-1 for everything (ADR-0006):** cheapest (~USD 30 to teardown versus ~USD 47) and mantle is available, but the team ruled it out.
- **sa-east-1 compute, us-east-1 mantle for Bedrock:** keeps mantle, but mantle doesn't serve the 5.5 models to this account either, and it adds a second region to reason about.
- **Geographic profile instead of global:** none covers South America for these models.

## Consequences

- Requests may be processed in any commercial AWS region. Team text and decisions leave Brazil; acceptable for an ideathon with no personal data beyond team names.
- The task role needs the three-part global-profile policy (profile, in-region model, region-less model with `aws:RequestedRegion = unspecified`).
- The account must submit Anthropic's use case form and have access to Haiku 5.5 and Sonnet 5.5. On 2026-12-01 InvokeModel returned "not available for this account" for both, and "use case details have not been submitted". Until then the service runs on the fake model.
- Features T-01 verified on mantle (effort, structured outputs, mid-conversation system messages) must be re-verified on InvokeModel with the first real call.
