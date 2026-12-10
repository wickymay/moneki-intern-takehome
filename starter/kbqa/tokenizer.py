"""分词。"""

from __future__ import annotations

import re
import unicodedata

#: 分词规则变了，索引缓存必须失效。
TOKENIZER_VERSION = "tokenizer-3"

_HAN_RUN = re.compile(r"([\u3400-\u4dbf\u4e00-\u9fff]+)")
_WORD = re.compile(r"[^\W_]+")

#: 中文里几乎不携带信息的字。只用在“查询覆盖率”上，索引照常保留全部词。
STOP_CHARS = frozenset("的了吗呢是在有和与及或就都也还把被给对从向于个些这那哪什么怎样如何多少几请帮我你他它可以能要想会一下少吧啊呀们么样过得着为所")
STOP_WORDS = frozenset("the a an of to in is are and or for on at it this that how what".split())


def normalise(text: str) -> str:
    """全角转半角、统一大小写，比较与分词都走这一层。"""
    return unicodedata.normalize("NFKC", text or "").lower()


def tokenize(text: str) -> list[str]:
    """按连续汉字段生成单字和相邻二元组，字母与数字保留成词。"""
    terms: list[str] = []
    for position, part in enumerate(_HAN_RUN.split(normalise(text))):
        if position % 2:
            terms.extend(part)
            terms.extend(part[i : i + 2] for i in range(len(part) - 1))
        else:
            terms.extend(_WORD.findall(part))
    return terms


def content_tokens(text: str) -> list[str]:
    """去掉虚词之后的查询词，用来算“这个问题被文档覆盖了多少”。"""
    kept = []
    for token in tokenize(text):
        if token in STOP_WORDS:
            continue
        if all(char in STOP_CHARS for char in token):
            continue
        kept.append(token)
    return kept
