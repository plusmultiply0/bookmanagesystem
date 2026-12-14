import re
from functools import lru_cache
from unicodedata import normalize


STOP = set((
    "一个 一些 什么 怎么 如何 哪些 推荐 几本 有没有 想看 想读 介绍 关于 书籍 图书 读物 "
    "作品 找本 找找 找到 一下 方面 有关 相关 可以 想要 这本 这类 作者 书名 馆藏"
).split())


@lru_cache(maxsize=1)
def tokenizer():
    import jieba

    return jieba.Tokenizer()


def tokenize(text):
    text = normalize("NFKC", text or "").casefold()
    tokens = []
    for word in tokenizer().cut_for_search(text):
        if word in STOP or not re.fullmatch(r"\w+", word):
            continue
        if len(word) > 1 or word.isdigit():
            tokens.append(word)
    return tokens


def document(book):
    tokens = []
    for text, weight in ((book.name, 4), (book.author, 3), (book.type, 2),
                         (book.publish, 1), (book.intro, 1)):
        tokens.extend(tokenize(text) * weight)
    return tokens
