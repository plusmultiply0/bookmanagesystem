from dotenv import load_dotenv

from embeddings.books import load_books
from embeddings.config import BACKEND_DIR
from retrieval.bm25_index import BM25Index


def main():
    load_dotenv(BACKEND_DIR / ".env")
    books = load_books()
    index = BM25Index.build(books)
    index.save()
    print(f"BM25 {len(index.hashes)}/{len(books)} 本，版本 {index.version[:12]}")


if __name__ == "__main__":
    main()
