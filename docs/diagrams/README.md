# Diagrams

Made with the [diagram-design](https://github.com/cathrynlavery/diagram-design) skill (vendored in `.claude/skills/diagram-design`, MIT), using its default skin. Each diagram states the one thing it shows, in the page that embeds it.

| # | Diagram | Type | Shows |
| --- | --- | --- | --- |
| 01 | [System on AWS](01-system-aws.md) | Architecture | Request paths, LLM vs no-LLM routes, the only component that reaches RDS |
| 02 | [Coach turn](02-coach-turn-sequence.md) | Sequence | A decision is logged only after the team confirms it |
| 03 | [Data model](03-data-model.md) | ER | How decisions and rulings link to evidence |
| 04 | [Checkpoint lifecycle](04-checkpoint-lifecycle.md) | State machine | Advisory assessment vs binding ruling |
| 05 | [Event night](04-checkpoint-lifecycle.md) | Gantt | Checkpoint deadlines and live rulings until 05:45 |

## Layout

- `src/NN-name.html`: the source. One self-contained HTML file with inline SVG. Open it in a browser.
- `img/NN-name.png`: the 2× export that GitHub shows. Commit it with every source change, in the same commit.

## Changing a diagram

1. Ask the agent to edit `src/NN-name.html` using the `diagram-design` skill (or edit the SVG by hand). Keep the skill's budgets: at most 9 nodes and 12 arrows, 1–2 orange (focal) elements, orthogonal connectors.
2. Check it. Both commands must report 0 findings:

   ```sh
   S=.claude/skills/diagram-design/scripts
   python3 $S/self_check.py docs/diagrams/src/NN-name.html
   python3 $S/verify_geometry.py docs/diagrams/src/NN-name.html
   ```

3. Export the PNG. This needs Playwright: `pip install playwright && playwright install chromium-headless-shell`, ideally in a virtualenv.

   ```sh
   python3 $S/export_png.py docs/diagrams/src/NN-name.html docs/diagrams/img/NN-name.png 2
   ```

4. Look at the PNG before committing: no clipped text, no label away from its arrow, no arrow crossing a box it doesn't connect to.
