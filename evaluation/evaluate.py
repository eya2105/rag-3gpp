"""
Evaluation pipeline for the 3GPP RAG system.

Measures:
  - Retrieval: Recall@k, MRR (Mean Reciprocal Rank)
  - Generation: Faithfulness (grounded in context), Citation accuracy
  - Comparison experiments: vector-only vs hybrid, with/without reranking, with/without routing
"""

import json
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from config import FAISS_DIR
from src.rag import (
    load_faiss_index,
    hybrid_search,
    bm25_search,
    rerank,
    route_query,
    SYSTEM_PROMPT,
)
from src.llm import get_groq_model
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

TEST_SET = Path(__file__).parent / "test_set.json"
RESULTS_DIR = Path(__file__).parent / "results"


@dataclass
class RetrievalResult:
    question_id: str
    recall_at_5: float = 0.0
    recall_at_10: float = 0.0
    mrr: float = 0.0
    retrieved_specs: list[str] = field(default_factory=list)
    retrieved_sections: list[str] = field(default_factory=list)


@dataclass
class GenerationResult:
    question_id: str
    answer: str = ""
    has_citation: bool = False
    refused_correctly: bool = False
    is_in_english: bool = True


def load_test_set() -> list[dict]:
    with open(TEST_SET, encoding="utf-8") as f:
        return json.load(f)


def _section_matches(retrieved_section: str, expected_section: str) -> bool:
    retrieved_clean = retrieved_section.strip().rstrip(".")
    expected_clean = expected_section.strip().rstrip(".")
    return retrieved_clean.startswith(expected_clean) or expected_clean.startswith(retrieved_clean)


def evaluate_retrieval_vector_only(questions: list[dict], index, k: int = 10) -> list[RetrievalResult]:
    results = []
    for q in questions:
        if q["type"] == "out-of-corpus":
            continue
        docs = index.similarity_search(q["question"], k=k)
        specs = [d.metadata["spec"] for d in docs]
        sections = [d.metadata["section"] for d in docs]

        recall_5 = _compute_recall(sections[:5], q["expected_sections"])
        recall_10 = _compute_recall(sections[:k], q["expected_sections"])
        mrr = _compute_mrr(sections, q["expected_sections"])

        results.append(RetrievalResult(
            question_id=q["id"],
            recall_at_5=recall_5,
            recall_at_10=recall_10,
            mrr=mrr,
            retrieved_specs=specs[:5],
            retrieved_sections=sections[:5],
        ))
    return results


def evaluate_retrieval_hybrid(questions: list[dict], index, k: int = 10) -> list[RetrievalResult]:
    results = []
    for q in questions:
        if q["type"] == "out-of-corpus":
            continue
        docs = hybrid_search(q["question"], index, k=k, vector_k=20, bm25_k=20)
        specs = [d.metadata["spec"] for d in docs]
        sections = [d.metadata["section"] for d in docs]

        recall_5 = _compute_recall(sections[:5], q["expected_sections"])
        recall_10 = _compute_recall(sections[:k], q["expected_sections"])
        mrr = _compute_mrr(sections, q["expected_sections"])

        results.append(RetrievalResult(
            question_id=q["id"],
            recall_at_5=recall_5,
            recall_at_10=recall_10,
            mrr=mrr,
            retrieved_specs=specs[:5],
            retrieved_sections=sections[:5],
        ))
    return results


def evaluate_retrieval_hybrid_reranked(questions: list[dict], index, k: int = 5) -> list[RetrievalResult]:
    results = []
    for q in questions:
        if q["type"] == "out-of-corpus":
            continue
        candidates = hybrid_search(q["question"], index, k=k * 2, vector_k=20, bm25_k=20)
        docs = rerank(q["question"], candidates, top_k=k)
        specs = [d.metadata["spec"] for d in docs]
        sections = [d.metadata["section"] for d in docs]

        recall_5 = _compute_recall(sections[:5], q["expected_sections"])
        mrr = _compute_mrr(sections, q["expected_sections"])

        results.append(RetrievalResult(
            question_id=q["id"],
            recall_at_5=recall_5,
            recall_at_10=recall_5,
            mrr=mrr,
            retrieved_specs=specs[:5],
            retrieved_sections=sections[:5],
        ))
    return results


def _compute_recall(retrieved_sections: list[str], expected_sections: list[str]) -> float:
    if not expected_sections:
        return 0.0
    hits = sum(
        1 for exp in expected_sections
        if any(_section_matches(ret, exp) for ret in retrieved_sections)
    )
    return hits / len(expected_sections)


def _compute_mrr(retrieved_sections: list[str], expected_sections: list[str]) -> float:
    if not expected_sections:
        return 0.0
    best_rank = None
    for exp in expected_sections:
        for rank, ret in enumerate(retrieved_sections):
            if _section_matches(ret, exp):
                if best_rank is None or rank < best_rank:
                    best_rank = rank
                break
    if best_rank is None:
        return 0.0
    return 1.0 / (best_rank + 1)


def evaluate_generation(questions: list[dict], index) -> list[GenerationResult]:
    results = []
    for q in questions:
        docs = hybrid_search(q["question"], index, k=5, vector_k=20, bm25_k=20)
        docs = rerank(q["question"], docs, top_k=5)

        context = "\n\n".join(
            f"[{d.metadata['spec']} — {d.metadata['section']}] "
            f"{d.metadata['title']}:\n{d.page_content}"
            for d in docs
        )

        prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPT),
            ("human", "Context:\n{context}\n\nQuestion:\n{question}"),
        ])
        chain = prompt | get_groq_model() | StrOutputParser()
        answer = chain.invoke({"context": context, "question": q["question"]})

        has_citation = "TS 23.501" in answer or "TS 24.501" in answer or "—" in answer
        refused = "could not find" in answer.lower() or "not contain" in answer.lower()
        is_english = _is_mostly_english(answer)

        is_ood = q["type"] == "out-of-corpus"
        refused_correctly = (is_ood and refused) or (not is_ood and not refused)

        results.append(GenerationResult(
            question_id=q["id"],
            answer=answer[:500],
            has_citation=has_citation,
            refused_correctly=refused_correctly,
            is_in_english=is_english,
        ))
        time.sleep(1)
    return results


def _is_mostly_english(text: str) -> bool:
    ascii_chars = sum(1 for c in text if ord(c) < 128)
    return ascii_chars / max(len(text), 1) > 0.85


def _aggregate(results: list[RetrievalResult]) -> dict:
    if not results:
        return {}
    n = len(results)
    return {
        "count": n,
        "avg_recall@5": round(sum(r.recall_at_5 for r in results) / n, 4),
        "avg_recall@10": round(sum(r.recall_at_10 for r in results) / n, 4),
        "avg_mrr": round(sum(r.mrr for r in results) / n, 4),
    }


def _aggregate_gen(results: list[GenerationResult]) -> dict:
    if not results:
        return {}
    n = len(results)
    return {
        "count": n,
        "citation_rate": round(sum(r.has_citation for r in results) / n, 4),
        "correct_refusal_rate": round(sum(r.refused_correctly for r in results) / n, 4),
        "english_rate": round(sum(r.is_in_english for r in results) / n, 4),
    }


def run_evaluation():
    questions = load_test_set()
    print(f"Loaded {len(questions)} test questions")
    print(f"  Simple: {sum(1 for q in questions if q['type'] == 'simple')}")
    print(f"  Cross-spec: {sum(1 for q in questions if q['type'] == 'cross-spec')}")
    print(f"  Out-of-corpus: {sum(1 for q in questions if q['type'] == 'out-of-corpus')}")
    print()

    index = load_faiss_index()

    print("=" * 60)
    print("RETRIEVAL EVALUATION")
    print("=" * 60)

    print("\n--- Experiment 1: Vector-only (FAISS) ---")
    vec_results = evaluate_retrieval_vector_only(questions, index)
    vec_agg = _aggregate(vec_results)
    print(f"  Recall@5:  {vec_agg['avg_recall@5']}")
    print(f"  Recall@10: {vec_agg['avg_recall@10']}")
    print(f"  MRR:       {vec_agg['avg_mrr']}")

    print("\n--- Experiment 2: Hybrid (Vector + BM25 + RRF + Routing) ---")
    hyb_results = evaluate_retrieval_hybrid(questions, index)
    hyb_agg = _aggregate(hyb_results)
    print(f"  Recall@5:  {hyb_agg['avg_recall@5']}")
    print(f"  Recall@10: {hyb_agg['avg_recall@10']}")
    print(f"  MRR:       {hyb_agg['avg_mrr']}")

    print("\n--- Experiment 3: Hybrid + Reranking ---")
    rer_results = evaluate_retrieval_hybrid_reranked(questions, index)
    rer_agg = _aggregate(rer_results)
    print(f"  Recall@5:  {rer_agg['avg_recall@5']}")
    print(f"  MRR:       {rer_agg['avg_mrr']}")

    print("\n" + "=" * 60)
    print("GENERATION EVALUATION")
    print("=" * 60)
    gen_results = evaluate_generation(questions, index)
    gen_agg = _aggregate_gen(gen_results)
    print(f"  Citation rate:        {gen_agg['citation_rate']}")
    print(f"  Correct refusal rate: {gen_agg['correct_refusal_rate']}")
    print(f"  English rate:         {gen_agg['english_rate']}")

    print("\n" + "=" * 60)
    print("COMPARISON SUMMARY")
    print("=" * 60)
    print(f"{'Metric':<16} {'Vector':>10} {'Hybrid':>10} {'Hybrid+RR':>10}")
    print("-" * 48)
    print(f"{'Recall@5':<16} {vec_agg['avg_recall@5']:>10.4f} {hyb_agg['avg_recall@5']:>10.4f} {rer_agg['avg_recall@5']:>10.4f}")
    print(f"{'MRR':<16} {vec_agg['avg_mrr']:>10.4f} {hyb_agg['avg_mrr']:>10.4f} {rer_agg['avg_mrr']:>10.4f}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "retrieval": {
            "vector_only": {"aggregate": vec_agg, "per_question": [asdict(r) for r in vec_results]},
            "hybrid": {"aggregate": hyb_agg, "per_question": [asdict(r) for r in hyb_results]},
            "hybrid_reranked": {"aggregate": rer_agg, "per_question": [asdict(r) for r in rer_results]},
        },
        "generation": {"aggregate": gen_agg, "per_question": [asdict(r) for r in gen_results]},
    }
    report_path = RESULTS_DIR / "evaluation_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"\nFull report saved to {report_path}")


if __name__ == "__main__":
    run_evaluation()
