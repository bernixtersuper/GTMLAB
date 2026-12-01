# Diagrams

Mermaid diagrams, rendered by GitHub. Each one states the single thing it shows. Edit the source here; there are no exported images to keep in sync.

| # | Diagram | Shows |
| --- | --- | --- |
| 01 | [System on AWS](01-system-aws.md) | Request paths, the LLM path vs the no-LLM fallback path, and the only component that reaches RDS |
| 02 | [Coach turn sequence](02-coach-turn-sequence.md) | How a decision gets logged only after the team confirms it |
| 03 | [Data model](03-data-model.md) | How decisions and rulings link to evidence; the timeline is a view |
| 04 | [Checkpoint lifecycle](04-checkpoint-lifecycle.md) | Advisory assessment vs binding ruling, plus the event-night schedule |

Check locally before committing: `npx -y @mermaid-js/mermaid-cli@11.4.2 -i <file>.md -o /tmp/out.md -e png`. It fails on syntax errors. If Puppeteer can't find Chrome, pass `-p` with a JSON file holding `{"executablePath": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"}`. Known gotcha: a `:` inside a gantt task name breaks the parser.
