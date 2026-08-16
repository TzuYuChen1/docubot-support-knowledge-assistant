from __future__ import annotations

import os
import time
import json
from dataclasses import asdict
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from docubot.chunking import chunk_document
from docubot.analytics import estimate_roi, usage_metrics
from docubot.database import InteractionStore
from docubot.escalation import EscalationRoute, build_escalation_request, load_routes, save_routes
from docubot.generation import OpenAIGenerator
from docubot.ingestion import ingest_bytes
from docubot.rag import answer_question
from docubot.retrieval import LocalVectorIndex
from docubot.presentation import highlight_question_terms
from docubot.support_analytics import analyze_support_cases, read_support_cases


load_dotenv()
INDEX_DIRECTORY = Path("data/index")
ROUTES_PATH = Path("data/escalation_routes.json")
DATABASE_PATH = Path("data/docubot.db")
DEMO_CORPUS_DIRECTORY = Path("demo_corpus")
DEMO_SUPPORT_DATA_PATH = Path("demo_support_operations.csv")

st.set_page_config(page_title="DocuBot", page_icon="📚", layout="wide")
st.markdown(
    """
    <style>
    header[data-testid="stHeader"] {visibility: hidden; height: 0;}
    .block-container {padding-top: 1.6rem; padding-bottom: 2.5rem; max-width: 1180px;}
    .docubot-hero {
        padding: 1.35rem 1.6rem 1.2rem;
        border: 1px solid #dce5ee;
        border-left: 6px solid #e95d5d;
        border-radius: 14px;
        background: linear-gradient(135deg, #ffffff 0%, #f6f9fc 100%);
        margin-bottom: 1rem;
    }
    .docubot-hero h1 {margin: 0; color: #172033; font-size: 2.35rem; line-height: 1.1;}
    .docubot-hero p {margin: .45rem 0 0; color: #566276; font-size: 1.02rem;}
    div[data-testid="stMetric"] {
        border: 1px solid #e1e7ee;
        border-radius: 12px;
        padding: .85rem 1rem;
        background: #ffffff;
    }
    div[data-testid="stAlert"] {border-radius: 10px;}
    button[kind="primary"] {border-radius: 9px;}
    </style>
    <div class="docubot-hero">
      <h1>DocuBot</h1>
      <p>Internal knowledge assistant for support teams, with cited answers and responsible escalation</p>
    </div>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def load_index() -> LocalVectorIndex | None:
    if (INDEX_DIRECTORY / "metadata.json").exists():
        return LocalVectorIndex.load(INDEX_DIRECTORY)
    return None


def source_location(source) -> str:
    chunk = source.chunk
    pieces = [chunk.document_name]
    if chunk.section:
        pieces.append(chunk.section)
    if chunk.page_number:
        pieces.append(f"page {chunk.page_number}")
    return " · ".join(pieces)


def render_assistant_message(message: dict) -> None:
    result = message["result"]
    sources = list(result.sources)
    st.markdown(result.answer)
    st.caption(f"Evidence strength: {result.evidence_strength}")
    if result.warning:
        st.warning(result.warning)
    request = message.get("escalation_request")
    if request:
        st.error(f"Escalation required: {request.team} · {request.contact_email}")
        st.code(request.message)
        with st.expander("Structured escalation request"):
            st.json(asdict(request))
        ticket = message.get("ticket") or interaction_store.get_ticket_for_interaction(
            message["interaction_id"]
        )
        if ticket:
            message["ticket"] = ticket
            st.success(
                f"Ticket {ticket.ticket_id} · {ticket.status} · Assigned to {ticket.team}"
            )
        elif st.button(
            "Create ticket",
            type="primary",
            key=f"create_ticket_{message['interaction_id']}",
            help="Creates a mock Zendesk ticket in the local SQLite database.",
        ):
            ticket = interaction_store.create_ticket(
                interaction_id=message["interaction_id"],
                **asdict(request),
            )
            message["ticket"] = ticket
            st.rerun()
    with st.expander("Retrieved evidence"):
        for source in sources:
            st.markdown(
                f"**[{source.citation_label}] {source_location(source)}** — similarity `{source.score:.3f}`"
            )
            st.markdown(
                highlight_question_terms(source.chunk.text, message["question"]),
                unsafe_allow_html=True,
            )

    interaction_id = message["interaction_id"]
    comment = st.text_input(
        "Optional feedback comment",
        key=f"feedback_comment_{interaction_id}",
        placeholder="What worked or what was missing?",
    )
    helpful_column, unhelpful_column, status_column = st.columns([1, 1, 3])
    with helpful_column:
        if st.button("👍 Helpful", key=f"helpful_{interaction_id}"):
            interaction_store.record_feedback(interaction_id, True, comment)
            message["feedback"] = True
    with unhelpful_column:
        if st.button("👎 Not helpful", key=f"unhelpful_{interaction_id}"):
            interaction_store.record_feedback(interaction_id, False, comment)
            message["feedback"] = False
    with status_column:
        if message.get("feedback") is True:
            st.success("Recorded as helpful.")
        elif message.get("feedback") is False:
            st.warning("Recorded as not helpful and added to gap analysis.")


interaction_store = InteractionStore(DATABASE_PATH)
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []

chat_tab, admin_tab, analytics_tab, support_analytics_tab, roi_tab = st.tabs(
    ["Agent Knowledge Assistant", "Admin / Upload", "Gap analysis", "Support analytics", "ROI calculator"]
)

with admin_tab:
    st.subheader("Build the documentation index")
    if st.button("Load bundled demo corpus"):
        manifest = json.loads((DEMO_CORPUS_DIRECTORY / "manifest.json").read_text(encoding="utf-8"))
        documents = [
            ingest_bytes(
                item["filename"],
                (DEMO_CORPUS_DIRECTORY / item["filename"]).read_bytes(),
                category=item["category"],
                source_url=item["source_url"],
            )
            for item in manifest
        ]
        chunks = [chunk for document in documents for chunk in chunk_document(document)]
        with st.status("Embedding the bundled corpus and building the FAISS index..."):
            index = load_index() or LocalVectorIndex(os.getenv("DOCUBOT_EMBEDDING_MODEL", "all-MiniLM-L6-v2"))
            if index.chunks:
                index.upsert_documents(chunks)
            else:
                index.build(chunks)
            index.save(INDEX_DIRECTORY)
            load_index.clear()
        st.success(f"Loaded {len(documents)} demo documents into {len(chunks)} chunks.")
        st.rerun()

    uploads = st.file_uploader(
        "Upload Markdown, text, or PDF documentation",
        type=["md", "markdown", "txt", "pdf"],
        accept_multiple_files=True,
    )
    upload_metadata = []
    for position, file in enumerate(uploads or []):
        with st.container(border=True):
            st.markdown(f"**{file.name}**")
            category = st.selectbox(
                "Product category",
                ["Payments", "Refunds", "Checkout", "Webhooks", "Unknown"],
                key=f"category_{position}_{file.name}",
            )
            source_url = st.text_input(
                "Canonical source URL (optional)",
                key=f"source_{position}_{file.name}",
            )
            upload_metadata.append((file, category, source_url))
    if st.button("Build index", type="primary", disabled=not uploads):
        documents = [
            ingest_bytes(file.name, file.getvalue(), category=category, source_url=source_url)
            for file, category, source_url in upload_metadata
        ]
        unique_documents = {document.content_hash: document for document in documents}
        chunks = [chunk for document in unique_documents.values() for chunk in chunk_document(document)]
        with st.status("Embedding documentation and building the FAISS index..."):
            index = load_index() or LocalVectorIndex(os.getenv("DOCUBOT_EMBEDDING_MODEL", "all-MiniLM-L6-v2"))
            if index.chunks:
                index.upsert_documents(chunks)
            else:
                index.build(chunks)
            index.save(INDEX_DIRECTORY)
            load_index.clear()
        st.success(f"Added or replaced {len(unique_documents)} documents ({len(chunks)} new chunks).")

    current_index = load_index()
    if current_index:
        st.subheader("Indexed documents")
        documents = {
            chunk.document_id: chunk.document_name for chunk in current_index.chunks
        }
        document_to_delete = st.selectbox(
            "Delete a document",
            options=list(documents),
            format_func=lambda document_id: documents[document_id],
        )
        if st.button("Delete selected document"):
            current_index.delete_document(document_to_delete)
            if current_index.chunks:
                current_index.save(INDEX_DIRECTORY)
            else:
                for path in INDEX_DIRECTORY.glob("*"):
                    path.unlink()
            load_index.clear()
            st.success("Document deleted. Query history is unaffected.")
            st.rerun()

        st.subheader("Indexed chunks")
        st.dataframe(
            [
                {
                    "chunk_id": chunk.chunk_id,
                    "document": chunk.document_name,
                    "section": chunk.section,
                    "page": chunk.page_number,
                    "category": chunk.category,
                    "preview": chunk.text[:180],
                }
                for chunk in current_index.chunks
            ],
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("Escalation routes")
    routes = load_routes(ROUTES_PATH)
    route_rows = st.data_editor(
        [
            {
                "category": route.category,
                "team": route.team,
                "contact_email": route.contact_email,
                "message_template": route.message_template,
            }
            for route in routes
        ],
        num_rows="dynamic",
        use_container_width=True,
        key="escalation_routes",
    )
    if st.button("Save escalation routes"):
        updated_routes = [EscalationRoute(**row) for row in route_rows]
        save_routes(ROUTES_PATH, updated_routes)
        st.success("Escalation routes saved.")

    st.subheader("Mock Zendesk tickets")
    st.caption("These tickets are stored locally in SQLite; no Zendesk account or API is used.")
    tickets = interaction_store.list_tickets()
    if tickets:
        st.dataframe(
            [
                {
                    "ticket_id": ticket.ticket_id,
                    "created_at": ticket.created_at,
                    "status": ticket.status,
                    "team": ticket.team,
                    "category": ticket.category,
                    "question": ticket.question,
                    "contact": ticket.contact_email,
                }
                for ticket in tickets
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No mock tickets yet. Escalate a chat question and click Create ticket.")

with chat_tab:
    index = load_index()
    if not index:
        st.info("Upload internal documentation in the Admin / Upload tab before asking questions.")
    else:
        st.caption(
            "For internal support agents: verify the cited policy or procedure before replying to the customer."
        )
        if st.button("Clear visible chat", help="This does not delete usage analytics."):
            st.session_state.chat_messages = []
            st.rerun()

        for message in st.session_state.chat_messages:
            with st.chat_message("user"):
                st.write(message["question"])
            with st.chat_message("assistant"):
                render_assistant_message(message)

        question = st.chat_input("Ask about an internal policy or support procedure")
        if question:
            api_key = os.getenv("OPENAI_API_KEY", "")
            if not api_key:
                st.error("Set OPENAI_API_KEY in .env to generate answers.")
                st.stop()
            started = time.perf_counter()
            sources = index.search(question, top_k=4)
            generator = OpenAIGenerator(api_key, os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
            result = answer_question(
                question,
                sources,
                generator,
                strong_threshold=float(os.getenv("DOCUBOT_STRONG_THRESHOLD", "0.55")),
                limited_threshold=float(os.getenv("DOCUBOT_LIMITED_THRESHOLD", "0.35")),
                limited_action=os.getenv("DOCUBOT_LIMITED_ACTION", "cautious"),
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000)
            request = None
            if result.escalated:
                request = build_escalation_request(
                    question,
                    result.evidence_strength,
                    sources,
                    load_routes(ROUTES_PATH),
                )
            top_source = sources[0] if sources else None
            interaction_id = interaction_store.log(
                question=question,
                evidence_strength=result.evidence_strength,
                escalated=result.escalated,
                retrieved_document=top_source.chunk.document_name if top_source else None,
                top_chunk_id=top_source.chunk.chunk_id if top_source else None,
                top_score=top_source.score if top_source else None,
                response_latency_ms=elapsed_ms,
                answer=result.answer,
            )
            st.session_state.chat_messages.append(
                {
                    "question": question,
                    "result": result,
                    "interaction_id": interaction_id,
                    "escalation_request": request,
                    "ticket": None,
                    "feedback": None,
                }
            )
            st.rerun()

with analytics_tab:
    st.subheader("Documentation gap analysis")
    st.caption("This page uses real prototype interactions stored locally in SQLite.")
    interactions = interaction_store.list_interactions()
    metrics = usage_metrics(interactions)
    columns = st.columns(5)
    columns[0].metric("Questions", metrics["total"])
    columns[1].metric("Answered", metrics["answered"])
    columns[2].metric("Escalated", metrics["escalated"])
    columns[3].metric("Helpful rate", f"{metrics['helpful_rate']:.0%}")
    columns[4].metric("Median latency", f"{metrics['median_latency_ms']:.0f} ms")

    st.subheader("Priority documentation gaps")
    gap_groups = interaction_store.gap_groups()
    if gap_groups:
        st.dataframe(gap_groups, use_container_width=True, hide_index=True)
    else:
        st.info("No escalated or not-helpful questions have been recorded yet.")

    st.subheader("Recent interactions")
    if interactions:
        st.dataframe(
            [
                {
                    "time": item.created_at,
                    "question": item.question,
                    "evidence": item.evidence_strength,
                    "status": item.status,
                    "document": item.retrieved_document,
                    "score": item.top_score,
                    "latency_ms": item.response_latency_ms,
                    "helpful": item.helpful,
                    "comment": item.feedback_comment,
                }
                for item in interactions
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Ask a question in Agent Knowledge Assistant to create the first usage record.")

with support_analytics_tab:
    st.subheader("Customer support data analysis")
    st.caption(
        "Upload exported support cases to find recurring issues and connect them to documentation gaps. "
        "Files are analyzed locally and are not sent to OpenAI."
    )
    if st.button("Load demo support data", key="load_demo_support_data"):
        st.session_state.demo_support_cases = read_support_cases(
            DEMO_SUPPORT_DATA_PATH.name,
            DEMO_SUPPORT_DATA_PATH.read_bytes(),
        )
    support_upload = st.file_uploader(
        "Upload support cases (CSV or Excel)",
        type=["csv", "xlsx"],
        key="support_cases_upload",
    )
    with st.expander("Accepted columns"):
        st.write(
            "Required: at least one topic field such as category, tags, summary, description, or subject. "
            "Optional: handling_minutes/resolution_time, satisfaction/csat, escalated/transferred. "
            "Handling time can also be calculated from created_at and resolved_at."
        )
    cases = st.session_state.get("demo_support_cases")
    if support_upload:
        try:
            cases = read_support_cases(support_upload.name, support_upload.getvalue())
        except (ValueError, ImportError) as error:
            st.error(str(error))
            cases = None
    if cases is not None:
        try:
            support_result = analyze_support_cases(cases, interaction_store.gap_groups(limit=500))
        except (ValueError, ImportError) as error:
            st.error(str(error))
        else:
            metric_columns = st.columns(4)
            metric_columns[0].metric("Cases", f"{support_result['total_cases']:,}")
            handling_value = support_result["avg_handling_minutes"]
            metric_columns[1].metric(
                "Avg. handling time", f"{handling_value:,.1f} min" if handling_value is not None else "N/A"
            )
            satisfaction_value = support_result["avg_satisfaction"]
            metric_columns[2].metric(
                "Avg. satisfaction", f"{satisfaction_value:,.2f}" if satisfaction_value is not None else "N/A"
            )
            metric_columns[3].metric(
                "Escalation rate", f"{support_result['escalation_rate']:.0%}"
            )
            if support_result["missing_metrics"]:
                st.info(
                    "Not calculated because the file has no "
                    + " or ".join(support_result["missing_metrics"])
                    + " column."
                )

            st.subheader("High-frequency issues and documentation gaps")
            topic_rows = support_result["topics"]
            st.dataframe(topic_rows, use_container_width=True, hide_index=True)
            if topic_rows:
                chart_rows = {
                    row["topic_label"][:60]: row["cases"] for row in topic_rows[:10]
                }
                st.bar_chart(chart_rows, horizontal=True)

            st.subheader("Category performance")
            category_summary = (
                cases.groupby("category", dropna=False)
                .agg(
                    cases=("topic_label", "size"),
                    avg_handling_minutes=("handling_minutes", "mean"),
                    avg_satisfaction=("satisfaction", "mean"),
                    escalation_rate=("escalated", "mean"),
                )
                .reset_index()
            )
            st.dataframe(category_summary, use_container_width=True, hide_index=True)

with roi_tab:
    st.subheader("Estimated agent productivity impact")
    st.warning(
        "This calculator estimates time saved when agents search internal documentation. "
        "Validate the assumptions with a short pilot before making a purchase decision."
    )
    input_one, input_two = st.columns(2)
    with input_one:
        monthly_tickets = st.number_input("Monthly support tickets", min_value=0, value=1000, step=50)
        monthly_lookup_tickets = st.number_input(
            "Monthly tickets requiring internal documentation lookup",
            min_value=0,
            max_value=monthly_tickets,
            value=min(300, monthly_tickets),
            step=25,
            key="roi_monthly_lookup_ticket_count_v2",
        )
        hourly_agent_cost = st.number_input(
            "Fully loaded agent cost per hour ($)", min_value=0.0, value=25.0, step=1.0
        )
    with input_two:
        minutes_before = st.number_input(
            "Current lookup time per applicable ticket (minutes)", min_value=0.0, value=10.0, step=1.0
        )
        minutes_after = st.number_input(
            "Lookup time with DocuBot (minutes)", min_value=0.0, value=3.0, step=1.0
        )
        monthly_price = st.selectbox("DocuBot monthly price ($)", [299.0, 899.0], index=0)
    effective_lookup_tickets = min(monthly_lookup_tickets, monthly_tickets)
    if monthly_lookup_tickets != effective_lookup_tickets:
        st.warning("Lookup tickets were capped at the total monthly ticket count.")
    roi = estimate_roi(
        monthly_tickets,
        effective_lookup_tickets,
        minutes_before,
        minutes_after,
        hourly_agent_cost,
        monthly_price,
    )
    output_columns = st.columns(4)
    output_columns[0].metric("Lookup cases", f"{roi['lookup_cases']:.0f}")
    output_columns[1].metric("Agent hours saved", f"{roi['hours_saved']:,.1f}")
    output_columns[2].metric("Net monthly savings", f"${roi['net_savings']:,.0f}")
    output_columns[3].metric("Estimated ROI", f"{roi['roi_percent']:,.0f}%")
    st.code(
        f"({effective_lookup_tickets:,} lookup tickets × "
        f"{roi['minutes_saved_per_case']:.1f} minutes saved ÷ 60 × ${hourly_agent_cost:,.2f}/hour) "
        f"− ${monthly_price:,.2f} = ${roi['net_savings']:,.2f} net monthly savings"
    )
