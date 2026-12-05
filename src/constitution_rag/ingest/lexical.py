from rank_bm25 import BM25Okapi
from constitution_rag.ingest.normalize import normalize_arabic

class BM25ArticleRetriever:
    def __init__(self, articles: list[dict]) -> None:
        # version -> list of docs
        self._docs_by_version = {}
        # version -> search index
        self._index_by_version = {}
        
        # version -> list of articles 
        articles_by_version = {}
        for article in articles:
            articles_by_version.setdefault(article["version"], []).append(article)

        for version, docs in articles_by_version.items():
            tokenized_docs = [doc["text_ar_search"].split() for doc in docs]
            self._docs_by_version[version] = docs
            self._index_by_version[version] = BM25Okapi(tokenized_docs)

    def search(self, query: str, version: str = "2014-amended-2019", k: int = 3) -> list[dict]:
        docs = self._docs_by_version[version]
        index = self._index_by_version[version]

        if not docs or not index or k <= 0:
            return []

        query_tokens = normalize_arabic(query).split(" ")
        if not query_tokens:
            return []

        scores = index.get_scores(query_tokens)
        ranked_indices = sorted(range(len(docs)), key=lambda idx: float(scores[idx]), reverse=True)[:k]

        results = []
        for idx in ranked_indices:
            doc = docs[idx]
            results.append({
                "article_id": doc["article_id"],
                "version": doc["version"],
                "number": doc["number"],
                "score": float(scores[idx]),
                "text_ar": doc["text_ar"]
            })
        return results