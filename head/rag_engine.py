

import json
import os
import pickle
import re
import threading
from typing import Dict, List, Optional, Tuple

import requests
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRAIN_DATA_DIR = os.path.join(PROJECT_ROOT, "Data", "Brain_data")
RAG_CACHE_FILE = os.path.join(BRAIN_DATA_DIR, ".rag_trained_model.pkl")

_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "did",
    "for", "from", "has", "have", "he", "how", "i", "in", "is", "it", "its",
    "me", "my", "of", "on", "or", "please", "tell", "that", "the", "this",
    "to", "was", "were", "what", "when", "where", "which", "who", "whom",
    "why", "will", "with", "you", "your", "can", "could", "would", "about",
}


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (text or "").lower())).strip()


def _content_tokens(text: str) -> List[str]:
    return [t for t in _normalize(text).split() if t and t not in _STOP_WORDS]


def _chunk_text(text: str, chunk_words: int = 80, overlap: int = 20) -> List[str]:
    words = (text or "").split()
    if len(words) <= chunk_words:
        return [text.strip()] if text.strip() else []
    chunks: List[str] = []
    step = max(20, chunk_words - overlap)
    for start in range(0, len(words), step):
        part = " ".join(words[start : start + chunk_words]).strip()
        if part:
            chunks.append(part)
        if start + chunk_words >= len(words):
            break
    return chunks


class LocalRagIndex:
    """Thread-safe hot-reloading hybrid RAG retriever over `Data/Brain_data/`."""

    def __init__(self, data_dir: str = BRAIN_DATA_DIR):
        self.data_dir = data_dir
        self._lock = threading.Lock()
        self._signature: Tuple[Tuple[str, float, int], ...] = ()
        self.qna_entries: List[Dict[str, str]] = []
        self.doc_chunks: List[Dict[str, str]] = []
        self._q_word_vec: Optional[TfidfVectorizer] = None
        self._q_word_mat = None
        self._q_char_vec: Optional[TfidfVectorizer] = None
        self._q_char_mat = None
        self._doc_vec: Optional[TfidfVectorizer] = None
        self._doc_mat = None

    def _scan_signature(self) -> Tuple[Tuple[str, float, int], ...]:
        if not os.path.isdir(self.data_dir):
            return ()
        sig = []
        for fname in sorted(os.listdir(self.data_dir)):
            if fname.startswith("."):
                continue
            if fname.lower().endswith((".txt", ".md", ".json")):
                fpath = os.path.join(self.data_dir, fname)
                try:
                    st = os.stat(fpath)
                    sig.append((fname, st.st_mtime, st.st_size))
                except OSError:
                    continue
        return tuple(sig)

    def _cache_path(self) -> str:
        return os.path.join(self.data_dir, ".rag_trained_model.pkl")

    def _ensure_loaded(self) -> None:
        sig = self._scan_signature()
        with self._lock:
            if sig == self._signature and (self.qna_entries or self.doc_chunks):
                return
            if self._try_load_cache_unlocked(sig):
                return
            self._rebuild_unlocked(sig)
            self._save_cache_unlocked()

    def _try_load_cache_unlocked(self, sig: Tuple[Tuple[str, float, int], ...]) -> bool:
        cpath = self._cache_path()
        if not os.path.exists(cpath):
            return False
        try:
            with open(cpath, "rb") as f:
                state = pickle.load(f)
            if state.get("signature") != sig:
                return False
            self.qna_entries = state["qna_entries"]
            self.doc_chunks = state["doc_chunks"]
            self._q_word_vec = state["q_word_vec"]
            self._q_word_mat = state["q_word_mat"]
            self._q_char_vec = state["q_char_vec"]
            self._q_char_mat = state["q_char_mat"]
            self._doc_vec = state["doc_vec"]
            self._doc_mat = state["doc_mat"]
            self._signature = sig
            return True
        except Exception:
            return False

    def _save_cache_unlocked(self) -> None:
        if not os.path.isdir(self.data_dir):
            return
        try:
            with open(self._cache_path(), "wb") as f:
                pickle.dump(
                    {
                        "signature": self._signature,
                        "qna_entries": self.qna_entries,
                        "doc_chunks": self.doc_chunks,
                        "q_word_vec": self._q_word_vec,
                        "q_word_mat": self._q_word_mat,
                        "q_char_vec": self._q_char_vec,
                        "q_char_mat": self._q_char_mat,
                        "doc_vec": self._doc_vec,
                        "doc_mat": self._doc_mat,
                    },
                    f,
                )
        except Exception:
            pass

    def train(self, force: bool = True) -> Dict[str, int]:
        """Trains/rebuilds the hybrid RAG vector index and persists it to disk."""
        sig = self._scan_signature()
        with self._lock:
            if force or sig != self._signature or not (self.qna_entries or self.doc_chunks):
                self._rebuild_unlocked(sig)
                self._save_cache_unlocked()
            vocab_size = len(getattr(self._doc_vec, "vocabulary_", {}) or {})
            return {
                "files": len(self._signature),
                "qna_entries": len(self.qna_entries),
                "doc_chunks": len(self.doc_chunks),
                "vocab_size": vocab_size,
            }

    def _rebuild_unlocked(self, sig: Tuple[Tuple[str, float, int], ...]) -> None:
        qna_entries: List[Dict[str, str]] = []
        doc_chunks: List[Dict[str, str]] = []

        if os.path.isdir(self.data_dir):
            for fname, _, _ in sig:
                fpath = os.path.join(self.data_dir, fname)
                ext = os.path.splitext(fname)[1].lower()
                try:
                    if ext == ".json":
                        with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                            payload = json.load(f)
                        kb_list = payload.get("knowledge_base", []) if isinstance(payload, dict) else []
                        for item in kb_list:
                            if not isinstance(item, dict):
                                continue
                            ans = str(item.get("answer") or "").strip()
                            raw_pats = item.get("keywords") or item.get("patterns") or []
                            pats = [str(p).strip() for p in raw_pats if str(p).strip()]
                            kb_q = str(item.get("question") or "").strip()
                            topic = str(item.get("topic") or item.get("category") or fname).strip()
                            if ans and (pats or kb_q):
                                if kb_q:
                                    qna_entries.append({
                                        "source": fname,
                                        "question": kb_q,
                                        "norm_q": _normalize(kb_q),
                                        "answer": ans,
                                    })
                                doc_chunks.append({
                                    "source": fname,
                                    "kind": "kb_doc",
                                    "title": f"{topic}: {kb_q or pats[0]}",
                                    "text": f"{topic} {kb_q} {' '.join(pats)} — {ans}".strip(),
                                    "answer": ans,
                                })
                    else:
                        with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                            raw_text = f.read()

                        # Parse `question: answer` dictionaries (`qna_data.txt` & custom `.txt` QnA files)
                        unmatched_lines: List[str] = []
                        for line in raw_text.splitlines():
                            s = line.strip()
                            if not s or s.startswith("#"):
                                continue
                            if ":" in s and fname.lower() == "qna_data.txt":
                                q_part, a_part = s.split(":", 1)
                                q_clean, a_clean = q_part.strip(), a_part.strip()
                                if q_clean and a_clean:
                                    qna_entries.append({
                                        "source": fname,
                                        "question": q_clean,
                                        "norm_q": _normalize(q_clean),
                                        "answer": a_clean,
                                    })
                                    doc_chunks.append({
                                        "source": fname,
                                        "kind": "qna",
                                        "title": q_clean,
                                        "text": f"{q_clean} — {a_clean}",
                                        "answer": a_clean,
                                    })
                            else:
                                # Also support custom `.txt` / `.md` RAG documents or `Q: A` lines
                                if ":" in s and len(s.split(":", 1)[0].split()) <= 12:
                                    q_part, a_part = s.split(":", 1)
                                    q_clean, a_clean = q_part.strip(), a_part.strip()
                                    if q_clean and a_clean:
                                        qna_entries.append({
                                            "source": fname,
                                            "question": q_clean,
                                            "norm_q": _normalize(q_clean),
                                            "answer": a_clean,
                                        })
                                        doc_chunks.append({
                                            "source": fname,
                                            "kind": "qna",
                                            "title": q_clean,
                                            "text": f"{q_clean} — {a_clean}",
                                            "answer": a_clean,
                                        })
                                        continue
                                unmatched_lines.append(s)

                        if unmatched_lines:
                            para = " ".join(unmatched_lines)
                            for ch in _chunk_text(para):
                                doc_chunks.append({
                                    "source": fname,
                                    "kind": "doc",
                                    "title": fname,
                                    "text": ch,
                                    "answer": ch,
                                })
                except Exception as e:
                    print(f"[RAG] Read notice for {fname}: {e}")

        self.qna_entries = qna_entries
        self.doc_chunks = doc_chunks
        self._signature = sig

        if qna_entries:
            q_corpus = [e["norm_q"] or e["question"].lower() for e in qna_entries]
            self._q_word_vec = TfidfVectorizer(ngram_range=(1, 2), lowercase=True, sublinear_tf=True)
            self._q_word_mat = self._q_word_vec.fit_transform(q_corpus)
            self._q_char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, sublinear_tf=True)
            self._q_char_mat = self._q_char_vec.fit_transform(q_corpus)
        else:
            self._q_word_vec = None
            self._q_char_vec = None

        if doc_chunks:
            d_corpus = [_normalize(d["text"]) for d in doc_chunks]
            self._doc_vec = TfidfVectorizer(ngram_range=(1, 2), lowercase=True, sublinear_tf=True)
            self._doc_mat = self._doc_vec.fit_transform(d_corpus)
        else:
            self._doc_vec = None

    def retrieve(self, query: str, top_k: int = 3) -> List[Dict[str, object]]:
        """Retrieves ranked local Q&A and document chunks matching `query`."""
        self._ensure_loaded()
        norm_q = _normalize(query)
        if not norm_q:
            return []

        q_tokens = set(_content_tokens(query))
        results: List[Dict[str, object]] = []

        with self._lock:
            if self.qna_entries and self._q_word_vec is not None and self._q_char_vec is not None:
                w_sim = cosine_similarity(self._q_word_vec.transform([norm_q]), self._q_word_mat)[0]
                c_sim = cosine_similarity(self._q_char_vec.transform([norm_q]), self._q_char_mat)[0]

                for idx, entry in enumerate(self.qna_entries):
                    eq_norm = entry["norm_q"]
                    if not eq_norm:
                        continue

                    if norm_q == eq_norm:
                        score = 1.0
                    else:
                        e_tokens = set(_content_tokens(eq_norm))
                        # Token overlap boost on informative words (e.g. 'boss', 'father', 'creator')
                        if q_tokens and e_tokens:
                            inter = len(q_tokens & e_tokens)
                            jaccard = inter / len(q_tokens | e_tokens)
                            contain = inter / max(len(q_tokens), len(e_tokens))
                        else:
                            jaccard = 0.0
                            contain = 0.0
                        score = 0.45 * float(w_sim[idx]) + 0.30 * float(c_sim[idx]) + 0.25 * max(jaccard, contain)
                        # Guard against entity-substitution collisions (e.g. "capital of india" vs "capital of japan" or "prime minister of india")
                        if len(q_tokens) >= 2 and len(e_tokens) >= 2:
                            coverage = len(q_tokens & e_tokens) / max(len(q_tokens), len(e_tokens))
                            if coverage <= 0.55:
                                score = min(score, 0.42)
                        if len(eq_norm) >= 4 and len(norm_q) >= 4:
                            is_boundary_match = bool(
                                re.search(r"(?:^|\s)" + re.escape(eq_norm) + r"(?:\s|$)", norm_q)
                                or re.search(r"(?:^|\s)" + re.escape(norm_q) + r"(?:\s|$)", eq_norm)
                            )
                            len_ratio = min(len(norm_q), len(eq_norm)) / max(len(norm_q), len(eq_norm))
                            if is_boundary_match and len_ratio >= 0.45:
                                score = max(score, 0.72 + 0.24 * len_ratio)

                    if score >= 0.48:
                        results.append({
                            "source": entry["source"],
                            "kind": "qna",
                            "question": entry["question"],
                            "answer": entry["answer"],
                            "text": f"{entry['question']}: {entry['answer']}",
                            "score": round(float(score), 4),
                        })

            if self.doc_chunks and self._doc_vec is not None:
                d_sim = cosine_similarity(self._doc_vec.transform([norm_q]), self._doc_mat)[0]
                ranked_idx = d_sim.argsort()[::-1][: top_k * 2]
                for idx in ranked_idx:
                    sim = float(d_sim[idx])
                    chunk = self.doc_chunks[idx]
                    c_tokens = set(_content_tokens(chunk["text"]))
                    overlap = (len(q_tokens & c_tokens) / max(1, len(q_tokens))) if q_tokens else 0.0
                    combined = 0.72 * sim + 0.28 * overlap
                    if combined >= 0.36:
                        results.append({
                            "source": chunk["source"],
                            "kind": chunk["kind"],
                            "question": chunk["title"],
                            "answer": chunk["answer"],
                            "text": chunk["text"],
                            "score": round(float(combined), 4),
                        })

        results.sort(key=lambda r: float(r["score"]), reverse=True)
        deduped: List[Dict[str, object]] = []
        seen_ans = set()
        for r in results:
            key = str(r["answer"]).strip().lower()
            if key not in seen_ans:
                seen_ans.add(key)
                deduped.append(r)
            if len(deduped) >= top_k:
                break
        return deduped


_RAG_INDEX = LocalRagIndex()


def _try_ollama_rag_synthesis(query: str, chunks: List[Dict[str, object]]) -> Optional[str]:
    """Synthesizes a concise spoken RAG answer grounded strictly in retrieved local context."""
    try:
        base = (os.environ.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip().rstrip("/")
        tags = requests.get(f"{base}/api/tags", timeout=0.6)
        if tags.status_code != 200:
            return None
        models = [m.get("name") for m in tags.json().get("models", []) if m.get("name")]
        if not models:
            return None
        cfg = (os.environ.get("OLLAMA_MODEL") or "").strip()
        model = cfg if cfg in models else models[0]
        context_block = "\n".join(f"- [{c['source']}] {c['text']}" for c in chunks[:3])
        r = requests.post(
            f"{base}/api/chat",
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Answer the user's question concisely in 1-2 sentences using ONLY the retrieved context below. "
                            "Do not invent external facts."
                        ),
                    },
                    {"role": "user", "content": f"Context:\n{context_block}\n\nQuestion: {query}"},
                ],
                "stream": False,
            },
            timeout=6.0,
        )
        if r.status_code == 200:
            ans = (r.json().get("message", {}).get("content") or "").strip()
            if ans:
                return ans
    except Exception:
        pass
    return None


def query_local_rag(
    query: str,
    min_score: float = 0.56,
    use_llm_synthesis: bool = False,
) -> Tuple[Optional[str], float, str]:
    """
    Searches local `Data/Brain_data/` knowledge base first via hybrid RAG retrieval.
    Returns `(answer_text, confidence, source_label)` or `(None, 0.0, "")`.
    """
    hits = _RAG_INDEX.retrieve(query, top_k=3)
    if not hits:
        return None, 0.0, ""

    top = hits[0]
    score = float(top["score"])
    if score < min_score:
        return None, 0.0, ""

    if top["kind"] == "qna" and score >= 0.62:
        return str(top["answer"]), score, f"rag:{top['source']}"

    if use_llm_synthesis and len(hits) > 1:
        synthesized = _try_ollama_rag_synthesis(query, hits)
        if synthesized:
            return synthesized, score, f"rag-llm:{top['source']}"

    return str(top["answer"]), score, f"rag:{top['source']}"


def train_rag_model(force: bool = True, data_dir: Optional[str] = None) -> Dict[str, int]:
    """Trains and persists the local RAG index for both voice queries and Exam Mode."""
    idx = _RAG_INDEX if data_dir is None else LocalRagIndex(data_dir=data_dir)
    return idx.train(force=force)


def query_exam_rag(
    question: str,
    options: Optional[Dict[str, str]] = None,
    top_k: int = 3,
    index: Optional[LocalRagIndex] = None,
) -> Dict[str, object]:
    """
    Retrieves exam-relevant passages from the trained local RAG index.
    Prioritizes chunks matching the question directly so distractor MCQ options
    do not pollute the top answer context.
    """
    idx = index or _RAG_INDEX
    hits_q = idx.retrieve(question or "", top_k=top_k)

    if hits_q and float(hits_q[0]["score"]) >= 0.45:
        merged = hits_q[:2]
    elif options:
        opt_terms = " ".join(str(v) for v in options.values() if v)
        hits_full = idx.retrieve(f"{question} {opt_terms}".strip(), top_k=top_k)
        merged = hits_full[:2]
    else:
        merged = hits_q[:2]

    if not merged:
        return {"matched": False, "answer": "", "context": "", "score": 0.0, "source": ""}

    top = merged[0]
    context_text = " ".join(str(m["answer"]) for m in merged)
    return {
        "matched": float(top["score"]) >= 0.45,
        "answer": str(top["answer"]),
        "context": context_text,
        "score": float(top["score"]),
        "source": str(top["source"]),
    }


if __name__ == "__main__":
    stats = train_rag_model(force=True)
    print(f"[RAG] Trained model successfully: {stats}")

