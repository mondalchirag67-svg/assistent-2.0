# ====== FIX PYTHON PATH ======
import os
import re
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from head.TexttoSpeech import speak

_DEFAULT_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "that", "the", "to", "was", "were", "will", "with",
}


def _get_nlp_helpers():
    """Loads NLTK tokenizer/stopwords lazily without blocking on network downloads."""
    ps = None
    stop_words = _DEFAULT_STOPWORDS
    tokenize_fn = lambda s: re.findall(r"\b\w+\b", s.lower())
    try:
        import nltk
        from nltk.stem import PorterStemmer

        ps = PorterStemmer()
        try:
            nltk.data.find("tokenizers/punkt")
            from nltk.tokenize import word_tokenize
            tokenize_fn = lambda s: word_tokenize(s.lower())
        except Exception:
            pass
        try:
            nltk.data.find("corpora/stopwords")
            from nltk.corpus import stopwords
            stop_words = set(stopwords.words("english"))
        except Exception:
            pass
    except Exception:
        pass
    return ps, stop_words, tokenize_fn


# ====== LOAD DATASET SAFELY ======
def load_dataset(file_path):
    dataset = []
    with open(file_path, 'r', encoding='utf-8') as file:
        for line in file:
            if ':' in line:
                q, a = line.strip().split(':', 1)  # split ONLY once
                dataset.append({
                    'question': q.strip(),
                    'answer': a.strip()
                })
    return dataset


# ====== TEXT PREPROCESSING ======
def preprocess_text(text):
    ps, stop_words, tokenize_fn = _get_nlp_helpers()
    tokens = tokenize_fn(text)
    if ps is not None:
        tokens = [ps.stem(token) for token in tokens if token.isalnum() and token not in stop_words]
    else:
        tokens = [token for token in tokens if token.isalnum() and token not in stop_words]
    return ' '.join(tokens)


# ====== TRAIN TF-IDF ======
def train_tfidf_vectorizer(dataset):
    corpus = [preprocess_text(qa['question']) for qa in dataset]
    vectorizer = TfidfVectorizer()
    X = vectorizer.fit_transform(corpus)
    return vectorizer, X


# ====== GET ANSWER ======
def get_answer(question, vectorizer, X, dataset):
    question = preprocess_text(question)
    question_vec = vectorizer.transform([question])
    similarities = cosine_similarity(question_vec, X)
    best_match_index = similarities.argmax()
    return dataset[best_match_index]['answer']


# ====== MAIN LOGIC ======
def mind(text):
    dataset_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "Data", "Brain_data", "qna_data.txt",
    )

    dataset = load_dataset(dataset_path)
    vectorizer, X = train_tfidf_vectorizer(dataset)

    answer = get_answer(text, vectorizer, X, dataset)
    speak(answer)


if __name__ == "__main__":
    while True:
        user_input = input("You: ")
        mind(user_input)