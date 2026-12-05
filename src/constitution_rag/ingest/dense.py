import json
import faiss
import torch
import numpy as np
from sentence_transformers import SentenceTransformer
from constitution_rag.ingest.normalize import normalize_arabic

class DenseArticleRetriever:
    def __init__(
        self,
        articles: list[dict],
        model_name: str = "BAAI/bge-m3",
        revision: str = "main",
        device: str | None = None
    ) -> None:
        if not device:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = SentenceTransformer(model_name, device=device, revision=revision)
        
        # version -> list of docs
        self._docs_by_version = {}
        # version -> search index
        self._index_by_version = {}
        
        # version -> list of articles 
        articles_by_version = {}
        for article in articles:
            articles_by_version.setdefault(article["version"], []).append(article)

        all_embeddings = []
        for version, docs in articles_by_version.items():
            self._docs_by_version[version] = docs
            version_embeddings, self._index_by_version[version] = self._generate_dense_embeddings(docs)
            all_embeddings.append(version_embeddings)

        embeddings = np.vstack(all_embeddings)
        self._save_embeddings_artifact(embeddings, model_name, revision)

    def search(self, query: str, version: str = "2014-amended-2019", k: int = 3) -> list[dict]:
        docs = self._docs_by_version[version]
        index = self._index_by_version[version]
        query = normalize_arabic(query)

        if not docs or not index or not query or k <= 0:
            return []

        query_embeddings = self.model.encode(
            inputs=[query],
            convert_to_numpy=True,
            normalize_embeddings=True
        )
        scores, ranked_indices = index.search(query_embeddings, k)
        
        results = []
        for rank, idx in enumerate(ranked_indices[0]):
            doc = docs[idx]
            results.append({
                "article_id": doc["article_id"],
                "version": doc["version"],
                "number": doc["number"],
                "score": float(scores[0][rank]),
                "text_ar": doc["text_ar"]
            })
        return results

    def _generate_dense_embeddings(
        self,
        chunks: list[dict],
        batch_size: int = 64,
    ) -> tuple[np.ndarray, faiss.IndexFlatIP]:
        embeddings = self.model.encode(
            inputs=[chunk["text_ar_search"] for chunk in chunks],
            batch_size=batch_size,
            show_progress_bar=True,
            convert_to_numpy=True,
            normalize_embeddings=True
        )
        
        dim = embeddings.shape[1]
        index = faiss.IndexFlatIP(dim)
        index.add(embeddings)
        
        return embeddings, index

    def _save_embeddings_artifact(
        self,
        embeddings: np.ndarray,
        model_name: str,
        revision: str
    ) -> None:
        metadata = {
            "model_name": model_name,
            "revision": revision,
            "num_rows": int(embeddings.shape[0]),
            "embedding_dim": int(embeddings.shape[1]),
            "dtype": str(embeddings.dtype),
            "normalized": True
        }
        with open("data/embeddings/dense_bge_m3_meta.json", mode="w", encoding="utf-8") as f:
            f.write(json.dumps(metadata, ensure_ascii=False, indent=2))