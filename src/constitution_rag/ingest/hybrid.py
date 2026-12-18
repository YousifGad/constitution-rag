from constitution_rag.ingest.normalize import normalize_arabic

class HybridArticleRetriever:
    def __init__(self, bm25_search_fn, dense_search_fn, candidate_k: int = 5, rrf_k: int = 60) -> None:
        self.bm25_search_fn = bm25_search_fn
        self.dense_search_fn = dense_search_fn
        self.candidate_k = candidate_k
        self.rrf_k = rrf_k

    def search(self, query: str, version: str = "2014-amended-2019", k: int = 3) -> list[dict]:
        query = normalize_arabic(query)
        if not query or k <= 0:
            return []

        bm25_hits = self.bm25_search_fn(query, version, self.candidate_k)
        dense_hits = self.dense_search_fn(query, version, self.candidate_k)

        fused = self._reciprocal_rank_fusion([bm25_hits, dense_hits])
        return fused[:k]        

    def _reciprocal_rank_fusion(self, ranked_lists: list[list]) -> list[dict]:
        if self.rrf_k <= 0:
            raise ValueError("rrf_k must be positive")

        fused = {}
        scores = {}
        first_seen_order = {}
        order_counter = 0

        for source_idx, results in enumerate(ranked_lists):
            if not results:
                continue
            seen_in_list = set()
            for rank_0, item in enumerate(results):
                key = item["version"] + ":" + item["article_id"]
                if key in seen_in_list:
                    continue
                seen_in_list.add(key)

                rank_1 = rank_0 + 1
                contribution = 1.0 / (self.rrf_k + rank_1)
                scores[key] = scores.get(key, 0.0) + contribution

                if key not in fused:
                    record = dict(item)
                    record["sources"] = [source_idx]
                    record["ranks"] = {source_idx: rank_1}
                    fused[key] = record
                    first_seen_order[key] = order_counter
                    order_counter += 1
                else:
                    fused[key]["sources"].append(source_idx)
                    fused[key]["ranks"][source_idx] = rank_1

        ranked_keys = sorted(
            fused.keys(),
            key=lambda k: (-scores[k], first_seen_order[k]),
        )

        results = []
        for key in ranked_keys:
            item = fused[key]
            item["rrf_score"] = scores[key]
            results.append(item)
        return results