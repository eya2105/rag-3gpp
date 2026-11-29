import re
from collections import defaultdict

import numpy as np
from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from rank_bm25 import BM25Okapi

from config import EMBEDDING_MODEL, FAISS_DIR
from src.llm import get_groq_model


# ---------------------------------------------------------------------------
# Embeddings & FAISS
# ---------------------------------------------------------------------------

def get_embeddings() -> HuggingFaceEmbeddings:
    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        encode_kwargs={"normalize_embeddings": True},
    )


def chunks_to_documents(chunks) -> list[Document]:
    return [
        Document(
            page_content=chunk.text,
            metadata={
                "id": chunk.id,
                "spec": chunk.spec,
                "release": chunk.release,
                "version": chunk.version,
                "section": chunk.section,
                "title": chunk.title,
                "breadcrumb": chunk.breadcrumb,
            },
        )
        for chunk in chunks
    ]


def build_faiss_index(chunks) -> FAISS:
    documents = chunks_to_documents(chunks)
    index = FAISS.from_documents(documents, get_embeddings())
    FAISS_DIR.mkdir(parents=True, exist_ok=True)
    index.save_local(str(FAISS_DIR))
    return index


def load_faiss_index() -> FAISS:
    if not (FAISS_DIR / "index.faiss").exists():
        raise FileNotFoundError(
            f"FAISS index not found at {FAISS_DIR}. "
            "Run scripts/build_index.py first."
        )
    return FAISS.load_local(
        str(FAISS_DIR),
        get_embeddings(),
        allow_dangerous_deserialization=True,
    )


# ---------------------------------------------------------------------------
# BM25 keyword index
# ---------------------------------------------------------------------------

_bm25_cache: dict[str, tuple[BM25Okapi, list[Document]]] = {}


def _tokenize(text: str) -> list[str]:
    return text.lower().split()


def _build_bm25(documents: list[Document]) -> BM25Okapi:
    corpus = [_tokenize(doc.page_content) for doc in documents]
    return BM25Okapi(corpus)


def _get_bm25(faiss_index: FAISS) -> tuple[BM25Okapi, list[Document]]:
    cache_key = str(FAISS_DIR)
    if cache_key not in _bm25_cache:
        store = faiss_index.docstore
        all_docs = list(store._dict.values())
        _bm25_cache[cache_key] = (_build_bm25(all_docs), all_docs)
    return _bm25_cache[cache_key]


def bm25_search(
    query: str,
    faiss_index: FAISS,
    k: int = 20,
) -> list[tuple[Document, float]]:
    bm25, all_docs = _get_bm25(faiss_index)
    scores = bm25.get_scores(_tokenize(query))
    top_indices = np.argsort(scores)[::-1][:k]
    return [(all_docs[i], float(scores[i])) for i in top_indices]


# ---------------------------------------------------------------------------
# Query routing — detect which specification(s) the query targets
# ---------------------------------------------------------------------------

_SPEC_PATTERNS = {
    "TS 23.501": re.compile(
        r"(?:TS\s*)?23[\.\s]?501|system\s*architecture|AMF|SMF|UPF|PCF|NEF|NRF|NSSF|"
        r"PDU\s*session|network\s*function|service.based.architecture|"
        r"network\s*slicing|registration\s*area|PLMN",
        re.IGNORECASE,
    ),
    "TS 24.501": re.compile(
        r"(?:TS\s*)?24[\.\s]?501|NAS|non.access.stratum|"
        r"mobility\s*management|session\s*management|"
        r"5GMM|5GSM|registration\s*procedure|authentication|"
        r"security\s*mode|deregistration|service\s*request|PDU.*establish",
        re.IGNORECASE,
    ),
}


def route_query(query: str) -> list[str] | None:
    matched = [
        spec for spec, pattern in _SPEC_PATTERNS.items()
        if pattern.search(query)
    ]
    if len(matched) == 1:
        return matched
    return None


# ---------------------------------------------------------------------------
# Hybrid retrieval: vector + BM25 with Reciprocal Rank Fusion
# ---------------------------------------------------------------------------

def _reciprocal_rank_fusion(
    ranked_lists: list[list[Document]],
    k: int = 60,
) -> list[Document]:
    scores: dict[str, float] = defaultdict(float)
    doc_map: dict[str, Document] = {}
    for ranked in ranked_lists:
        for rank, doc in enumerate(ranked):
            doc_id = doc.metadata["id"]
            scores[doc_id] += 1.0 / (k + rank + 1)
            doc_map[doc_id] = doc
    sorted_ids = sorted(scores, key=scores.get, reverse=True)
    return [doc_map[did] for did in sorted_ids]


def hybrid_search(
    query: str,
    faiss_index: FAISS,
    k: int = 5,
    vector_k: int = 20,
    bm25_k: int = 20,
) -> list[Document]:
    vector_docs = faiss_index.similarity_search(query, k=vector_k)

    bm25_results = bm25_search(query, faiss_index, k=bm25_k)
    bm25_docs = [doc for doc, _ in bm25_results]

    fused = _reciprocal_rank_fusion([vector_docs, bm25_docs])

    specs = route_query(query)
    if specs:
        routed = [d for d in fused if d.metadata["spec"] in specs]
        if len(routed) >= k:
            fused = routed

    return fused[:k]


# ---------------------------------------------------------------------------
# Reranking — cross-encoder reranking using the LLM
# ---------------------------------------------------------------------------

def rerank(
    query: str,
    documents: list[Document],
    top_k: int = 5,
    model: str | None = None,
) -> list[Document]:
    if len(documents) <= top_k:
        return documents

    numbered = "\n".join(
        f"[{i}] {doc.metadata['spec']} {doc.metadata['section']} — "
        f"{doc.page_content[:200]}"
        for i, doc in enumerate(documents)
    )

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "You are a reranking assistant. Given a query and numbered passages, "
            "return ONLY the indices of the {top_k} most relevant passages, "
            "ordered by relevance, as comma-separated numbers. "
            "Example: 2,0,4,1,3",
        ),
        (
            "human",
            "Query: {query}\n\nPassages:\n{passages}",
        ),
    ])
    chain = prompt | get_groq_model(model) | StrOutputParser()
    response = chain.invoke({
        "query": query,
        "passages": numbered,
        "top_k": top_k,
    })

    try:
        indices = [int(x.strip()) for x in response.strip().split(",")]
        indices = [i for i in indices if 0 <= i < len(documents)][:top_k]
        if indices:
            return [documents[i] for i in indices]
    except (ValueError, IndexError):
        pass

    return documents[:top_k]


# ---------------------------------------------------------------------------
# Generation prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "You are a 3GPP specifications expert assistant. "
    "You MUST answer in English only. "
    "Use ONLY the provided 3GPP context to answer the question. "
    "Cite your sources using the format [specification — section] "
    "(for example: [TS 23.501 — 6.2.1]). "
    "If the provided context does not contain enough information to answer "
    "the question, respond exactly: "
    "\"I could not find this information in the provided 3GPP documents.\""
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def answer_question(
    question: str,
    limit: int = 5,
    model: str | None = None,
) -> str:
    answer, _ = answer_question_with_sources(question, limit, model)
    return answer


def answer_question_with_sources(
    question: str,
    limit: int = 5,
    model: str | None = None,
    history: list[dict[str, str]] | None = None,
) -> tuple[str, list[Document]]:
    index = load_faiss_index()

    candidates = hybrid_search(question, index, k=limit * 2)

    documents = rerank(question, candidates, top_k=limit, model=model)

    context = "\n\n".join(
        f"[{document.metadata['spec']} — {document.metadata['section']}] "
        f"{document.metadata['title']}:\n"
        f"{document.page_content}"
        for document in documents
    )

    history_text = ""
    if history:
        history_text = "\n".join(
            f"{message['role'].capitalize()}: {message['content']}"
            for message in history[-6:]
        )

    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        (
            "human",
            "Conversation history:\n{history}\n\n"
            "Context:\n{context}\n\nQuestion:\n{question}",
        ),
    ])
    chain = prompt | get_groq_model(model) | StrOutputParser()
    answer = chain.invoke({
        "history": history_text or "No previous messages.",
        "context": context,
        "question": question,
    })
    return answer, documents


def retrieve_sources(
    question: str,
    limit: int = 5,
    model: str | None = None,
) -> list[Document]:
    index = load_faiss_index()
    candidates = hybrid_search(question, index, k=limit * 2)
    return rerank(question, candidates, top_k=limit, model=model)


def stream_answer(
    question: str,
    documents: list[Document],
    model: str | None = None,
    history: list[dict[str, str]] | None = None,
):
    context = "\n\n".join(
        f"[{document.metadata['spec']} — {document.metadata['section']}] "
        f"{document.metadata['title']}:\n"
        f"{document.page_content}"
        for document in documents
    )

    history_text = ""
    if history:
        history_text = "\n".join(
            f"{message['role'].capitalize()}: {message['content']}"
            for message in history[-6:]
        )

    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        (
            "human",
            "Conversation history:\n{history}\n\n"
            "Context:\n{context}\n\nQuestion:\n{question}",
        ),
    ])
    chain = prompt | get_groq_model(model) | StrOutputParser()
    yield from chain.stream({
        "history": history_text or "No previous messages.",
        "context": context,
        "question": question,
    })
