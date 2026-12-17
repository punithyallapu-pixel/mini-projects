# Sales Data Q&A Chatbot (AI-05)

## Problem and dataset
A manager asks questions about sales in plain English. Data: synthetic, 250 rows, made by `generate_data.py`.

## AI workflow and prompts
Question -> LLM makes a JSON plan (`prompts/planner_prompt.txt`) -> app validates it -> pandas computes -> LLM explains the small result (`prompts/explainer_prompt.txt`).

## Model
openai/gpt-oss-20b (Groq)

## Run
`pip install -r requirements.txt`, copy `.env.example` to `.env`, add your key, then `streamlit run app.py`.

## Test results
See `test-log.md`. Summary: TO FILL

## Improvement and re-test
Change tried: TO FILL. Before: TO FILL. After: TO FILL.

## Responsible AI checks
- No eval/exec; plans are checked against a whitelist.
- The full CSV is never sent to the LLM.
- Synthetic data only.
- Manual spreadsheet cross-check of 5 answers: TO FILL

## Live app
TO FILL
