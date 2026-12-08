# Ground-truth labels: who made them

| File | Made by | How |
|------|---------|-----|
| `labels_A.csv` | **Member A (human)** | Judged all 360 generated queries independently; the AI tool only transcribed the judgments into this format (docs/ai-usage.md). |
| `labels_B.csv` | **Member B (human)** | Judged all 360 generated queries independently; the AI tool only transcribed the judgments into this format (docs/ai-usage.md). |
| `final.csv` | **Members A and B together (humans)** | Agreed rows are taken from A and B; the disputed rows were decided by both members in an adjudication meeting, each with a written reason (`note` starts with "adjudicated by A+B"). |

No label in these files was chosen by an AI. The AI-written helpers (`scripts/label_helper.py`,
`scripts/adjudicate.py`, `scripts/make_label_tool.py`) only build blank sheets, check formats
and compute agreement (Cohen's kappa). Rules used by the labellers: `docs/labelling.md`.
