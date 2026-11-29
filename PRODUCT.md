# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

RT5 students and faculty at INSAT (University of Carthage) evaluating this as a
course deliverable for Futurs Réseaux Mobiles (Dr Mériem Afif, 2026/2027).
Also designed for any telecom engineer or researcher working with 3GPP Release 18
specifications.

## Product Purpose

Answer technical questions about 3GPP 5G specifications using Retrieval-Augmented
Generation. The system ingests TS 23.501 (5G system architecture, V18.12.0) and
TS 24.501 (NAS protocol, V18.14.0), retrieves relevant sections via hybrid search,
and generates grounded English answers with spec-and-section citations.

## Positioning

A focused 3GPP RAG chatbot that combines structural chunking, hybrid retrieval
(vector + BM25 with reciprocal rank fusion), LLM-based reranking, and query
routing by specification — with every answer traceable to its source section.

## Operating Context

Users type technical questions in a Streamlit chat interface. The system retrieves
context from a FAISS vector index and a BM25 keyword index, fuses and reranks the
results, and generates an answer grounded in the retrieved sections. Conversation
history persists in SQLite. Deployment is via Docker Compose.

## Capabilities and Constraints

- Corpus: TS 23.501 V18.12.0 and TS 24.501 V18.14.0 (Release 18), structurally
  chunked from .docx with metadata (spec, release, section, title, breadcrumb).
- Indexation: sentence-transformers/all-MiniLM-L6-v2 embeddings, FAISS vector store.
- Retrieval: hybrid search (FAISS + BM25 + RRF), LLM-based reranking, query
  routing by specification.
- Generation: LangChain orchestration, Groq API (Qwen 27B), English-only responses,
  citations as [spec — section], explicit refusal for out-of-corpus questions.
- Evaluation: 30-question test set (20 simple, 7 cross-spec, 3 out-of-corpus) with
  retrieval metrics (Recall@k, MRR) and generation metrics (citation accuracy,
  correct refusal rate, English rate), plus comparison experiments.
- Interface: Streamlit with sidebar conversation list, source cards showing
  spec + section, and responsive layout.
- Deployment: Docker + Docker Compose with persisted data, storage, and model cache.
- Keep the interface minimal and use a white visual system.
- Do not claim external product branding.

## Evidence on Hand

- ~6,100 indexed chunks from 3GPP TS 23.501 and TS 24.501.
- A validated structural chunking and ingestion pipeline.
- 30-question evaluation test set with reference answers.
- Comparison results: vector-only vs hybrid vs hybrid + reranking.

## Product Principles

- Ground every answer in retrieved context; refuse when context is insufficient.
- Make source provenance visible with spec-and-section citations.
- Keep controls secondary to the question and answer.
- Measure and compare retrieval and generation quality.

## Accessibility & Inclusion

No product-specific accessibility requirement established beyond standard web
practices. The interface should remain readable and navigable at common viewport
sizes.
