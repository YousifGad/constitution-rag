import json
from constitution_rag.utils.utils import read_jsonl_records
from constitution_rag.ingest.normalize import normalize_arabic
from constitution_rag.ingest.lexical import BM25ArticleRetriever
from constitution_rag.ingest.dense import DenseArticleRetriever
from constitution_rag.ingest.hybrid import HybridArticleRetriever

def recall_at_k(retrieved_ids: list[str], gold_ids: list[str], k: int) -> float:
    if k <= 0 or not gold_ids:
        return 0.0
    top_ids = set(retrieved_ids[:k])
    gold_set = set(gold_ids)
    return len(top_ids & gold_set) / len(gold_set)

def reciprocal_rank(retrieved_ids: list[str], gold_ids: list[str]) -> float:
    gold_set = set(gold_ids)
    if not gold_set:
        return 0.0
    for rank_0, aid in enumerate(retrieved_ids):
        if aid in gold_set:
            return 1.0 / (rank_0 + 1)
    return 0.0

def version_correctness(
    results: list[dict],
    expected_version: str | None,
    k: int | None = None
) -> float | None:
    if not expected_version:
        return None
    sliced = list(results[:k] if k is not None else results)
    if not sliced:
        return 1.0
    matching = sum(1 for item in sliced if item.get("version") == expected_version)
    return matching / len(sliced)

def evaluate_retriever(
    gold_rows: list[dict],
    retriever_fn,
    max_k: int = 10
) -> dict[str]:
    r1_scores = []
    r5_scores = []
    r10_scores = []
    mrr_scores = []
    ver_scores = []
    per_question = []

    for row in gold_rows:
        qid = row["id"]
        question = normalize_arabic(row["question"])
        q_type = row.get("type", "")
        expected_version = row.get("expected_version")
        gold_ids = list(row.get("gold_article_ids", []))

        # For version-specific questions, pass expected_version; otherwise use default
        query_version = expected_version if expected_version else "2014-amended-2019"
        results = retriever_fn(question, query_version, max_k)
        retrieved_ids = [r["article_id"] for r in results if r.get("article_id")]

        v_corr = version_correctness(results, expected_version, k=max_k)
        if v_corr:
            ver_scores.append(v_corr)

        has_gold = len(gold_ids) > 0
        q_record = {
            "id": qid,
            "type": q_type,
            "expected_version": expected_version,
            "gold_article_ids": gold_ids,
            "retrieved_article_ids": retrieved_ids,
            "version_correctness": v_corr,
        }

        if has_gold:
            r1 = recall_at_k(retrieved_ids, gold_ids, 1)
            r5 = recall_at_k(retrieved_ids, gold_ids, 5)
            r10 = recall_at_k(retrieved_ids, gold_ids, 10)
            rr = reciprocal_rank(retrieved_ids, gold_ids)

            r1_scores.append(r1)
            r5_scores.append(r5)
            r10_scores.append(r10)
            mrr_scores.append(rr)

            q_record.update(
                {
                    "recall@1": r1,
                    "recall@5": r5,
                    "recall@10": r10,
                    "mrr": rr,
                    "hit@5": r5 > 0.0
                }
            )
        else:
            q_record.update({"recall@1": None, "recall@5": None, "recall@10": None, "mrr": None})

        per_question.append(q_record)

    def _mean(values: list[float]) -> float:
        return sum(values) / len(values) if values else 0.0

    summary = {
        "num_questions": len(gold_rows),
        "num_answerable": len(r5_scores),
        "recall@1": _mean(r1_scores),
        "recall@5": _mean(r5_scores),
        "recall@10": _mean(r10_scores),
        "mrr": _mean(mrr_scores),
        "version_correctness": _mean(ver_scores),
    }
    return {"summary": summary, "per_question": per_question}

def run_benchmark(
    gold_path: str,
    bm25_fn,
    dense_fn,
    hybrid_fn,
    report_path: str = "data/eval/retrieval_eval.json" 
) -> None:
    gold_rows = read_jsonl_records(gold_path)

    systems = {
        "BM25": bm25_fn,
        "Dense (BGE-M3)": dense_fn,
        "Hybrid (RRF)": hybrid_fn,
    }

    all_reports = {}
    print(f"{'System':<18} {'R@1':>7} {'R@5':>7} {'R@10':>7} {'MRR':>7} {'VerCorr':>8}")
    print("-" * 60)

    for name, fn in systems.items():
        rep = evaluate_retriever(gold_rows, fn, max_k=10)
        all_reports[name] = rep
        s = rep["summary"]
        print(
            f"{name:<18} "
            f"{s['recall@1']:>7.3f} "
            f"{s['recall@5']:>7.3f} "
            f"{s['recall@10']:>7.3f} "
            f"{s['mrr']:>7.3f} "
            f"{s['version_correctness']:>8.3f}"
        )

    with open(report_path, mode="w", encoding="utf-8") as f:
        f.writelines(json.dumps(all_reports, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    chunks = read_jsonl_records("data/processed/chunks.jsonl")
    
    bm25 = BM25ArticleRetriever(chunks)
    dense = DenseArticleRetriever(chunks)
    hybrid = HybridArticleRetriever(bm25.search, dense.search)
    
    run_benchmark(
        gold_path="data/eval/gold.jsonl",
        bm25_fn=bm25.search,
        dense_fn=dense.search,
        hybrid_fn=hybrid.search
    )