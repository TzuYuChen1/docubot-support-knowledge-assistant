# DocuBot

DocuBot is an internal knowledge and documentation-operations assistant for SaaS support teams. Agents use it to verify policies and procedures before replying to customers; it complements rather than replaces help desks such as Zendesk, Intercom, or Freshdesk.

DocuBot is a local Streamlit prototype for citation-grounded SaaS documentation support. It retrieves relevant passages, refuses questions with insufficient evidence, validates citations, and preserves source metadata.

## Setup

```bash
cd docubot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Add an OpenAI API key to `.env`, then run:

```bash
streamlit run app.py
```

The first indexing run downloads the configured sentence-transformers model. Uploaded documents and the generated index remain local.

## Current vertical slice

- Markdown and PDF ingestion with source metadata
- Paragraph-aware token-estimate chunking
- Local sentence-transformers embeddings and FAISS retrieval
- Strong, Limited, and Insufficient evidence policies
- Pre-generation refusal for insufficient evidence
- Prompt-local citation labels with post-generation validation
- Streamlit internal agent assistant, upload, indexing, and source inspection
- Persistent chat interaction and feedback logging in SQLite
- Real-usage documentation gap dashboard
- Configurable escalation routes and structured escalation requests
- Mock Zendesk ticket creation with local ticket IDs, status, and team assignment
- Local CSV/Excel support-case analytics for frequent issues, handling time, satisfaction, and escalation rate
- Support-case topics linked to existing or potential documentation gaps
- Non-destructive document add, replace, and delete controls
- Agent-time ROI calculator based on monthly documentation-lookup tickets, minutes saved, labor cost, and product price

## Local data

Runtime data is created under `data/` and excluded from version control:

- `data/index/`: local embeddings and chunk metadata
- `data/docubot.db`: interactions, feedback, and mock Zendesk tickets
- `data/escalation_routes.json`: editable support routing configuration

Deleting or rebuilding the document index does not delete the interaction database.

## Tests

Core tests do not require model downloads or API access:

```bash
python3 -m unittest discover -s tests -v
```

## Demo and acceptance run

The Admin tab has a **Load bundled demo corpus** button for the curated Payments, Checkout, and Webhooks material. To run the 20-question acceptance set without making OpenAI calls:

The **Support analytics** tab accepts CSV or Excel exports without requiring a question column. It can group cases by category or tags, calculate handling time, satisfaction, and escalation rate, and optionally use summary/description text for documentation-gap linking. Use `demo_support_operations.csv` for a no-question-column demo.

```bash
.venv/bin/python scripts/run_acceptance.py
```

See `acceptance/README.md` for the baseline metrics and known limitations.
