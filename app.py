import html
import sys
from pathlib import Path

import streamlit as st
from markdown_it import MarkdownIt

_md = MarkdownIt()

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT))

from src.database import (
    add_message,
    create_conversation,
    get_messages,
    init_db,
    list_conversations,
    update_conversation_title,
)
from src.rag import answer_question_with_sources, retrieve_sources, stream_answer


st.set_page_config(
    page_title="3GPP Knowledge",
    page_icon="",
    layout="wide",
    initial_sidebar_state="expanded",
)

init_db()

st.markdown(
    """
    <style>
    :root {
        --ink: #1a1d23;
        --ink-secondary: #4a4f5a;
        --muted: #6b7280;
        --line: #e5e7eb;
        --surface: #f8f9fb;
        --accent: #2563eb;
        --accent-light: #eff4ff;
        --accent-hover: #1d4ed8;
        --user-bubble: #1a1d23;
        --user-text: #ffffff;
        --bg: #ffffff;
    }

    [data-testid="stAppViewContainer"] {
        background: var(--bg);
    }

    /* ---- Sidebar ---- */

    [data-testid="stSidebar"] {
        background: var(--surface);
        border-right: 1px solid var(--line);
    }

    [data-testid="stSidebar"] > div:first-child {
        padding-top: 1.35rem;
    }

    [data-testid="stSidebarUserContent"] {
        padding: 0 0.55rem;
    }

    [data-testid="stHeader"] {
        background: transparent;
    }

    .sidebar-title {
        color: var(--ink);
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        margin: 0.1rem 0.25rem 0.75rem 0.25rem;
    }

    [data-testid="stSidebar"] [data-testid="stButton"] button {
        width: 100%;
        min-height: 40px;
        justify-content: flex-start;
        border: 1px solid transparent;
        border-radius: 8px;
        background: transparent;
        color: var(--ink-secondary);
        font-size: 0.84rem;
        text-align: left;
        box-shadow: none;
        padding: 0.45rem 0.7rem;
        transition: background 0.15s ease, border-color 0.15s ease;
    }

    [data-testid="stSidebar"] [data-testid="stButton"] button:hover {
        border: 1px solid var(--line);
        background: var(--bg);
        color: var(--ink);
    }

    [data-testid="stSidebar"] [data-testid="stButton"] button:focus-visible {
        outline: 2px solid var(--ink);
        outline-offset: 1px;
    }

    .new-chat [data-testid="stButton"] button {
        border: 1px solid var(--line) !important;
        background: var(--bg) !important;
        color: var(--ink) !important;
        font-weight: 600;
        margin-bottom: 0.75rem;
    }

    .new-chat [data-testid="stButton"] button:hover {
        border-color: var(--accent) !important;
        color: var(--accent) !important;
    }

    /* ---- Main content ---- */

    .block-container {
        max-width: 820px;
        padding-top: 2rem;
        padding-bottom: 8rem;
    }

    /* ---- Hide default Streamlit chat chrome ---- */

    [data-testid="stChatMessage"] {
        border: 0 !important;
        background: transparent !important;
        padding: 0 !important;
        gap: 0 !important;
    }

    [data-testid="stChatMessage"] [data-testid="stChatMessageAvatarContainer"] {
        display: none !important;
    }

    [data-testid="stChatMessageContent"] {
        background: transparent !important;
        border: none !important;
        padding: 0 !important;
    }

    /* ---- Chat bubbles (custom HTML) ---- */

    .msg-row {
        display: flex;
        margin-bottom: 1.25rem;
    }

    .msg-row.user {
        justify-content: flex-end;
    }

    .msg-row.assistant {
        justify-content: flex-start;
    }

    .msg-bubble {
        max-width: 75%;
        line-height: 1.6;
        font-size: 0.92rem;
        word-wrap: break-word;
        overflow-wrap: break-word;
    }

    .msg-row.user .msg-bubble {
        background: var(--user-bubble);
        color: var(--user-text);
        border-radius: 18px 18px 4px 18px;
        padding: 0.75rem 1.1rem;
    }

    .msg-row.assistant .msg-bubble {
        background: transparent;
        color: var(--ink);
        padding: 0.5rem 0;
    }

    .msg-row.assistant .msg-bubble p {
        margin: 0 0 0.5rem 0;
    }

    .msg-row.assistant .msg-bubble p:last-child {
        margin-bottom: 0;
    }

    /* ---- Source cards ---- */

    .source-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.5rem;
        margin-top: 0.75rem;
    }

    .source {
        background: var(--surface);
        border: 1px solid var(--line);
        border-radius: 10px;
        padding: 0;
        min-height: 0;
        transition: border-color 0.15s ease;
    }

    .source:hover {
        border-color: #c7ccd4;
    }

    .source details {
        padding: 0;
        margin: 0;
    }

    .source summary {
        list-style: none;
        cursor: pointer;
        padding: 0.65rem 0.8rem;
        display: flex;
        flex-direction: column;
        gap: 0.15rem;
    }

    .source summary::-webkit-details-marker {
        display: none;
    }

    .source-id {
        color: var(--accent);
        font-size: 0.7rem;
        font-weight: 600;
        letter-spacing: 0.01em;
    }

    .source-title {
        color: var(--ink);
        font-size: 0.8rem;
        font-weight: 600;
        line-height: 1.35;
    }

    .source-preview {
        color: var(--muted);
        font-size: 0.74rem;
        line-height: 1.45;
        margin-top: 0.1rem;
    }

    .source-full {
        display: none;
    }

    /* ---- Source modal overlay ---- */

    .source details[open] {
        position: fixed;
        inset: 0;
        z-index: 9999;
        background: rgba(0, 0, 0, 0.45);
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 2rem;
    }

    .source details[open] summary {
        background: var(--bg);
        border-radius: 12px 12px 0 0;
        max-width: 640px;
        width: 100%;
        padding: 1rem 1.25rem;
        border-bottom: 1px solid var(--line);
        position: relative;
        flex-shrink: 0;
    }

    .source details[open] summary::after {
        content: '\2715';
        position: absolute;
        top: 1rem;
        right: 1.25rem;
        font-size: 1.1rem;
        color: var(--muted);
    }

    .source details[open] summary .source-preview {
        display: none;
    }

    .source details[open] .source-full {
        display: block;
        background: var(--bg);
        border-radius: 0 0 12px 12px;
        max-width: 640px;
        width: 100%;
        max-height: 60vh;
        overflow-y: auto;
        padding: 1.25rem;
        color: var(--ink-secondary);
        font-size: 0.85rem;
        line-height: 1.6;
        white-space: pre-wrap;
        word-wrap: break-word;
    }

    /* ---- Chat input ---- */

    [data-testid="stChatInput"] {
        max-width: 820px;
        margin: 0 auto;
    }

    [data-testid="stChatInput"] textarea {
        border: 1px solid var(--line) !important;
        border-radius: 14px !important;
        background: var(--bg) !important;
        box-shadow: 0 4px 24px rgba(0, 0, 0, 0.06) !important;
        font-size: 0.92rem !important;
        padding: 0.8rem 3rem 0.8rem 1rem !important;
        scrollbar-width: none !important;
    }

    [data-testid="stChatInput"] textarea::-webkit-scrollbar {
        display: none !important;
    }

    [data-testid="stChatInput"] > div > div {
        position: relative !important;
    }

    [data-testid="stChatInput"] > div > div > div:has([data-testid="stChatInputSubmitButton"]) {
        position: absolute !important;
        right: 0.5rem !important;
        top: 50% !important;
        transform: translateY(-50%) !important;
        z-index: 1 !important;
        width: auto !important;
        pointer-events: none !important;
    }

    [data-testid="stChatInputSubmitButton"] {
        pointer-events: auto !important;
    }

    [data-testid="stChatInput"] textarea:focus {
        border-color: var(--ink) !important;
        box-shadow: 0 0 0 3px rgba(26, 29, 35, 0.12),
                    0 4px 24px rgba(0, 0, 0, 0.06) !important;
    }

    [data-testid="stChatInput"]:focus-within,
    [data-testid="stChatInput"] > div:focus-within {
        outline: none !important;
        border-color: var(--ink) !important;
        box-shadow: none !important;
    }

    [data-testid="stChatInput"] textarea::placeholder {
        color: var(--muted) !important;
    }

    /* ---- Empty state ---- */

    .empty-state {
        max-width: 560px;
        margin: 16vh auto 0 auto;
        text-align: center;
    }

    .empty-state h1 {
        color: var(--ink);
        font-size: 1.75rem;
        font-weight: 700;
        line-height: 1.2;
        letter-spacing: -0.025em;
        margin: 0 0 0.6rem 0;
    }

    .empty-state p {
        color: var(--muted);
        font-size: 0.92rem;
        line-height: 1.6;
        max-width: 440px;
        margin: 0 auto;
    }

    .empty-state .scope {
        display: flex;
        gap: 0.5rem;
        justify-content: center;
        margin-top: 1.25rem;
        flex-wrap: wrap;
    }

    .empty-state .scope-tag {
        display: inline-block;
        padding: 0.35rem 0.75rem;
        background: var(--surface);
        border: 1px solid var(--line);
        color: var(--ink-secondary);
        font-size: 0.78rem;
        font-weight: 500;
        border-radius: 6px;
    }

    .example-queries {
        margin-top: 1.75rem;
        display: flex;
        flex-direction: column;
        gap: 0.5rem;
        align-items: center;
    }

    .example-queries .label {
        color: var(--muted);
        font-size: 0.78rem;
        font-weight: 500;
        margin-bottom: 0.15rem;
    }

    .example-queries .chips {
        display: flex;
        gap: 0.4rem;
        flex-wrap: wrap;
        justify-content: center;
        max-width: 480px;
    }

    /* ---- Example query buttons ---- */

    .empty-state + div [data-testid="stButton"] button,
    .empty-state ~ div [data-testid="stButton"] button {
        border: 1px solid var(--line) !important;
        background: var(--bg) !important;
        color: var(--ink-secondary) !important;
        font-size: 0.82rem !important;
        font-weight: 500 !important;
        border-radius: 8px !important;
        padding: 0.5rem 0.75rem !important;
        min-height: 0 !important;
        box-shadow: none !important;
        transition: border-color 0.15s ease, color 0.15s ease !important;
    }

    .empty-state + div [data-testid="stButton"] button:hover,
    .empty-state ~ div [data-testid="stButton"] button:hover {
        border-color: var(--accent) !important;
        color: var(--accent) !important;
        background: var(--accent-light) !important;
    }

    /* ---- Spinner ---- */

    [data-testid="stSpinner"] {
        color: var(--muted) !important;
    }

    /* ---- Markdown in messages ---- */

    .msg-row.assistant .msg-bubble h1,
    .msg-row.assistant .msg-bubble h2,
    .msg-row.assistant .msg-bubble h3 {
        color: var(--ink);
        margin: 0.75rem 0 0.35rem 0;
        line-height: 1.3;
        font-weight: 700;
    }

    .msg-row.assistant .msg-bubble h1 { font-size: 1.1rem; }
    .msg-row.assistant .msg-bubble h2 { font-size: 1rem; }
    .msg-row.assistant .msg-bubble h3 { font-size: 0.95rem; font-weight: 600; }

    .msg-row.assistant .msg-bubble code {
        background: var(--surface);
        border: 1px solid var(--line);
        padding: 0.1rem 0.3rem;
        border-radius: 4px;
        font-size: 0.84em;
        font-family: 'SFMono-Regular', Consolas, monospace;
    }

    .msg-row.assistant .msg-bubble pre {
        background: var(--surface);
        border: 1px solid var(--line);
        border-radius: 8px;
        padding: 0.75rem 1rem;
        overflow-x: auto;
        margin: 0.5rem 0;
    }

    .msg-row.assistant .msg-bubble pre code {
        background: none;
        border: none;
        padding: 0;
    }

    .msg-row.assistant .msg-bubble ul,
    .msg-row.assistant .msg-bubble ol {
        padding-left: 1.5rem;
        margin: 0.5rem 0;
    }

    .msg-row.assistant .msg-bubble li {
        margin-bottom: 0.2rem;
    }

    .msg-row.assistant .msg-bubble strong {
        font-weight: 600;
        color: var(--ink);
    }

    .msg-row.assistant .msg-bubble blockquote {
        border-left: 3px solid var(--line);
        padding-left: 0.75rem;
        color: var(--ink-secondary);
        margin: 0.5rem 0;
    }

    /* ---- Responsive ---- */

    /* ---- Animations ---- */

    @keyframes fadeSlideUp {
        from { opacity: 0; transform: translateY(12px); }
        to   { opacity: 1; transform: translateY(0); }
    }

    .msg-row.animate {
        animation: fadeSlideUp 0.35s ease-out both;
    }

    .source-grid.animate {
        animation: fadeSlideUp 0.4s ease-out both;
    }

    /* ---- Thinking indicator ---- */

    @keyframes pulse {
        0%, 100% { opacity: 0.3; }
        50%      { opacity: 1; }
    }

    .thinking {
        display: flex;
        gap: 0.35rem;
        padding: 0.75rem 0;
        align-items: center;
    }

    .thinking .dot {
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background: var(--muted);
        animation: pulse 1.4s ease-in-out infinite;
    }

    .thinking .dot:nth-child(2) { animation-delay: 0.2s; }
    .thinking .dot:nth-child(3) { animation-delay: 0.4s; }

    /* ---- Responsive ---- */

    @media (max-width: 720px) {
        .block-container {
            padding: 1rem 0.75rem 7rem 0.75rem;
        }

        .empty-state {
            margin-top: 10vh;
        }

        .empty-state h1 {
            font-size: 1.4rem;
        }

        .source-grid {
            grid-template-columns: 1fr;
        }

        .msg-bubble {
            max-width: 88% !important;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def source_cards(sources: list[dict], animate: bool = False) -> str:
    cards = []
    for source in sources:
        metadata = source.get("metadata", {})
        full_text = source.get("text", "")
        preview = full_text.replace("\n", " ")
        if len(preview) > 140:
            preview = preview[:137].rstrip() + "..."
        spec = html.escape(str(metadata.get("spec", "")))
        section = html.escape(str(metadata.get("section", "")))
        title = html.escape(str(metadata.get("title", "")))
        cards.append(
            '<div class="source">'
            '<details>'
            '<summary>'
            f'<span class="source-id">{spec} &mdash; {section}</span>'
            f'<span class="source-title">{title}</span>'
            f'<span class="source-preview">{html.escape(preview)}</span>'
            '</summary>'
            f'<div class="source-full">{html.escape(full_text)}</div>'
            '</details>'
            '</div>'
        )
    anim = " animate" if animate else ""
    return f'<div class="source-grid{anim}">' + "".join(cards) + "</div>"


def render_message(
    role: str,
    content: str,
    sources: list[dict] | None = None,
    animate: bool = False,
) -> None:
    anim = " animate" if animate else ""
    if role == "user":
        escaped = html.escape(content).replace("\n", "<br>")
        st.markdown(
            f'<div class="msg-row user{anim}">'
            f'<div class="msg-bubble">{escaped}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    else:
        formatted = _md.render(content)
        cards = source_cards(sources) if sources else ""
        st.markdown(
            f'<div class="msg-row assistant{anim}">'
            f'<div class="msg-bubble">{formatted}{cards}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )


def conversation_title(question: str) -> str:
    title = " ".join(question.split())
    return title[:48] + ("..." if len(title) > 48 else "")


if "active_conversation_id" not in st.session_state:
    st.session_state.active_conversation_id = None

conversations = list_conversations()

with st.sidebar:
    st.markdown('<div class="sidebar-title">Conversations</div>', unsafe_allow_html=True)
    st.markdown('<div class="new-chat">', unsafe_allow_html=True)
    if st.button("+ New conversation", use_container_width=True):
        st.session_state.active_conversation_id = None
        st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    if not conversations:
        st.caption("No saved conversations")
    else:
        for conversation in conversations:
            selected = (
                st.session_state.active_conversation_id == conversation["id"]
            )
            label = conversation["title"]
            if st.button(
                label,
                key=f"conversation-{conversation['id']}",
                use_container_width=True,
                type="primary" if selected else "secondary",
            ):
                st.session_state.active_conversation_id = conversation["id"]
                st.rerun()


active_id = st.session_state.active_conversation_id

EXAMPLE_QUERIES = [
    "What is the role of the AMF?",
    "How does PDU session establishment work?",
    "What is network slicing?",
    "Explain the 5G authentication procedure",
]

if active_id is None:
    st.markdown(
        '<div class="empty-state">'
        '<h1>Ask across the 5G specifications</h1>'
        '<p>Answers are grounded in the retrieved source sections '
        'and cite the specification and clause number.</p>'
        '<div class="scope">'
        '<span class="scope-tag">TS 23.501 &mdash; System Architecture</span>'
        '<span class="scope-tag">TS 24.501 &mdash; NAS Protocol</span>'
        '</div>'
        '<div class="example-queries">'
        '<span class="label">Try one of these</span>'
        '<div class="chips">'
        '</div></div>'
        '</div>',
        unsafe_allow_html=True,
    )
    cols = st.columns(2)
    for i, example in enumerate(EXAMPLE_QUERIES):
        with cols[i % 2]:
            if st.button(example, key=f"example-{i}", use_container_width=True):
                active_id = create_conversation(conversation_title(example))
                st.session_state.active_conversation_id = active_id
                add_message(active_id, "user", example)
                with st.spinner("Searching specifications..."):
                    try:
                        answer, documents = answer_question_with_sources(
                            example, limit=5, history=[],
                        )
                        sources = [
                            {"metadata": d.metadata, "text": d.page_content}
                            for d in documents
                        ]
                        add_message(active_id, "assistant", answer, sources)
                        update_conversation_title(
                            active_id, conversation_title(example),
                        )
                    except Exception:
                        add_message(
                            active_id, "assistant",
                            "Something went wrong while searching the "
                            "specifications. Please try rephrasing your question.",
                        )
                st.rerun()
else:
    messages = get_messages(active_id)
    if not messages:
        st.markdown(
            '<div class="empty-state">'
            '<h1>Start this conversation</h1>'
            '<p>Ask a technical question about the 5G core network '
            'or the NAS protocol.</p>'
            '</div>',
            unsafe_allow_html=True,
        )
    else:
        for message in messages:
            render_message(
                message["role"],
                message["content"],
                message.get("sources"),
            )


prompt = st.chat_input("Ask about the 3GPP specifications")

if prompt:
    prompt = prompt.strip()
    if prompt:
        if active_id is None:
            active_id = create_conversation(conversation_title(prompt))
            st.session_state.active_conversation_id = active_id
            history = []
        else:
            history = [
                {"role": message["role"], "content": message["content"]}
                for message in get_messages(active_id)
            ]

        add_message(active_id, "user", prompt)
        render_message("user", prompt, animate=True)

        thinking = st.empty()
        thinking.markdown(
            '<div class="thinking">'
            '<div class="dot"></div>'
            '<div class="dot"></div>'
            '<div class="dot"></div>'
            '</div>',
            unsafe_allow_html=True,
        )

        try:
            documents = retrieve_sources(prompt, limit=5)
            sources = [
                {"metadata": d.metadata, "text": d.page_content}
                for d in documents
            ]

            thinking.empty()
            response_area = st.empty()
            full_response = ""

            for chunk in stream_answer(prompt, documents, history=history):
                full_response += chunk
                formatted = _md.render(full_response)
                response_area.markdown(
                    f'<div class="msg-row assistant">'
                    f'<div class="msg-bubble">{formatted}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            cards = source_cards(sources, animate=True)
            response_area.markdown(
                f'<div class="msg-row assistant">'
                f'<div class="msg-bubble">{_md.render(full_response)}{cards}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            add_message(active_id, "assistant", full_response, sources)
            if len(history) == 0:
                update_conversation_title(
                    active_id,
                    conversation_title(prompt),
                )

        except Exception:
            thinking.empty()
            add_message(
                active_id,
                "assistant",
                "Something went wrong while searching the specifications. "
                "Please try rephrasing your question.",
            )

        st.rerun()
