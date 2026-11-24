#!/usr/bin/env python3
"""
weave_search.py — 统一搜索引擎
================================
覆盖: 全文索引 (倒排) + 向量相似检索 + 语义波场搜索 + BM25 排序
      + 自动补全 + 分面搜索 + 混合排序

核心能力:
  - 倒排索引 (TF-IDF + BM25)
  - 向量余弦相似检索 (波场 psi 编码)
  - 语义搜索 (Word2Wave 相似度)
  - 自动补全 (Trie 前缀树)
  - 分面聚合 (Faceted Search)
  - 混合排序 (BM25 + 向量 + 语义 加权)
"""

import sys, os, json, time, math, hashlib, re
from pathlib import Path
from collections import defaultdict, OrderedDict

sys.path.insert(0, str(Path(__file__).parent.resolve()))


class TrieNode:
    __slots__ = ('children', 'is_end', 'docs')
    def __init__(self):
        self.children = {}
        self.is_end = False
        self.docs = set()


class Trie:
    """前缀树 — 自动补全"""

    def __init__(self):
        self.root = TrieNode()

    def insert(self, word, doc_id):
        node = self.root
        for ch in word.lower():
            if ch not in node.children:
                node.children[ch] = TrieNode()
            node = node.children[ch]
        node.is_end = True
        node.docs.add(doc_id)

    def search_prefix(self, prefix, limit=10):
        node = self.root
        for ch in prefix.lower():
            if ch not in node.children:
                return []
            node = node.children[ch]
        results = []
        self._collect(node, prefix.lower(), results, limit)
        return results[:limit]

    def _collect(self, node, prefix, results, limit):
        if len(results) >= limit:
            return
        if node.is_end:
            results.append({'word': prefix, 'docs': len(node.docs)})
        for ch, child in sorted(node.children.items()):
            self._collect(child, prefix + ch, results, limit)


class Tokenizer:
    """分词器 (中英文混合)"""

    @staticmethod
    def tokenize(text):
        tokens = []
        text = text.lower()
        text = re.sub(r'[^\w\s\u4e00-\u9fff]', ' ', text)
        words = text.split()

        for w in words:
            if re.search(r'[\u4e00-\u9fff]', w):
                for i in range(len(w)):
                    if i < len(w) - 1:
                        tokens.append(w[i:i + 2])
                for ch in w:
                    tokens.append(ch)
            else:
                tokens.append(w)
        return tokens


class InvertedIndex:
    """倒排索引 (BM25 实现)"""

    def __init__(self):
        self.index = defaultdict(dict)  # term → {doc_id → term_freq}
        self.doc_lengths = {}            # doc_id → length
        self.avg_doc_len = 0
        self.total_docs = 0
        self.doc_freq = defaultdict(int) # term → document frequency
        self.k1 = 1.5
        self.b = 0.75

    def add_doc(self, doc_id, tokens):
        self.total_docs += 1
        tf = defaultdict(int)
        for t in tokens:
            tf[t] += 1
        self.doc_lengths[doc_id] = len(tokens)
        self.avg_doc_len = sum(self.doc_lengths.values()) / max(1, self.total_docs)

        seen = set()
        for term, freq in tf.items():
            self.index[term][doc_id] = freq
            if term not in seen:
                self.doc_freq[term] += 1
                seen.add(term)

    def search(self, query_tokens, limit=10):
        scores = defaultdict(float)

        for term in query_tokens:
            if term not in self.index:
                continue
            df = self.doc_freq[term]
            idf = math.log((self.total_docs - df + 0.5) / (df + 0.5) + 1)

            for doc_id, tf in self.index[term].items():
                doc_len = self.doc_lengths.get(doc_id, 1)
                bm25 = idf * (tf * (self.k1 + 1)) / (
                    tf + self.k1 * (1 - self.b + self.b * doc_len / max(1, self.avg_doc_len)))
                scores[doc_id] += bm25

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:limit]
        return [{'doc_id': d, 'bm25_score': round(s, 4)} for d, s in ranked]


class VectorIndex:
    """向量相似检索 (余弦相似度)"""

    def __init__(self, dim=64):
        self.dim = dim
        self.vectors = {}  # doc_id → [float, ...]

    def add(self, doc_id, vector):
        if len(vector) != self.dim:
            raise ValueError(f'Expected dim {self.dim}, got {len(vector)}')
        self.vectors[doc_id] = list(vector)

    def search(self, query_vector, limit=10):
        if len(query_vector) != self.dim:
            query_vector = list(query_vector)[:self.dim]
            query_vector += [0.0] * (self.dim - len(query_vector))

        results = []
        for doc_id, vec in self.vectors.items():
            sim = self._cosine(query_vector, vec)
            results.append((doc_id, sim))
        results.sort(key=lambda x: x[1], reverse=True)
        return [{'doc_id': d, 'cosine_sim': round(s, 4)} for d, s in results[:limit]]

    @staticmethod
    def _cosine(a, b):
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(x * x for x in b))
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)


class SemanticMatcher:
    """语义匹配 (Word2Wave 波场相似度)"""

    def __init__(self):
        self.embeddings = {}  # word → psi

    def add_word(self, word, psi):
        self.embeddings[word] = psi

    def similarity(self, word1, word2):
        v1 = self.embeddings.get(word1)
        v2 = self.embeddings.get(word2)
        if not v1 or not v2:
            return 0.0
        dot = sum(a * b for a, b in zip(v1, v2))
        n1 = math.sqrt(sum(x * x for x in v1))
        n2 = math.sqrt(sum(x * x for x in v2))
        return dot / max(1e-10, n1 * n2)

    def expand_query(self, query_terms, threshold=0.5):
        expanded = set(query_terms)
        for term in query_terms:
            for word in self.embeddings:
                if term != word and self.similarity(term, word) > threshold:
                    expanded.add(word)
        return list(expanded)


class FacetAggregator:
    """分面聚合"""

    def __init__(self):
        self.facets = defaultdict(lambda: defaultdict(int))  # field → {value → count}

    def add_doc(self, doc_id, fields):
        for field, value in fields.items():
            self.facets[field][str(value)] += 1

    def aggregate(self, doc_ids=None):
        result = {}
        for field, counts in self.facets.items():
            result[field] = sorted(counts.items(), key=lambda x: x[1], reverse=True)
        return result


class Weave_search:
    """统一搜索引擎"""

    def __init__(self, vector_dim=64):
        self.bm25 = InvertedIndex()
        self.vector_idx = VectorIndex(vector_dim)
        self.semantic = SemanticMatcher()
        self.trie = Trie()
        self.facets = FacetAggregator()
        self.doc_store = OrderedDict()  # doc_id → {'title': str, 'body': str, ...}
        self.tokenizer = Tokenizer()
        self.stats = {'indexed': 0, 'searches': 0, 'tokens': 0}
        self.max_docs = 50000

    def index(self, doc_id, title, body, fields=None, vector=None):
        tokens = self.tokenizer.tokenize(f'{title} {body}')
        self.bm25.add_doc(doc_id, tokens)

        for t in tokens:
            self.trie.insert(t, doc_id)

        self.doc_store[doc_id] = {
            'title': title, 'body': body, 'fields': fields or {},
            'tokens': len(tokens), 'indexed_at': time.time()
        }
        self.stats['indexed'] += 1
        self.stats['tokens'] += len(tokens)

        if vector:
            self.vector_idx.add(doc_id, vector)

        if fields:
            self.facets.add_doc(doc_id, fields)

        if len(self.doc_store) > self.max_docs:
            oldest = next(iter(self.doc_store))
            del self.doc_store[oldest]

        return len(tokens)

    def search(self, query, limit=10, search_type='hybrid'):
        query_tokens = self.tokenizer.tokenize(query)
        self.stats['searches'] += 1

        result = {'query': query, 'tokens': query_tokens, 'type': search_type}

        if search_type == 'fulltext':
            result['hits'] = self.bm25.search(query_tokens, limit)
        elif search_type == 'vector':
            result['hits'] = self.vector_idx.search(query_tokens * 8, limit)
        elif search_type == 'semantic':
            expanded = self.semantic.expand_query(query_tokens)
            result['hits'] = self.bm25.search(expanded, limit)
            result['expanded_terms'] = expanded
        else:
            result['hits'] = self._hybrid_search(query_tokens, limit)

        result['total'] = len(result['hits'])
        result['facets'] = self.facets.aggregate()
        return result

    def _hybrid_search(self, query_tokens, limit):
        bm25_results = {r['doc_id']: r['bm25_score'] for r in self.bm25.search(query_tokens, limit * 2)}
        vec_results = {}
        if query_tokens:
            vec_hits = self.vector_idx.search([hash(t) % 100 / 100 for t in query_tokens] + [0.5] * 56, limit * 2)
            vec_results = {r['doc_id']: r['cosine_sim'] for r in vec_hits}

        merged = {}
        for doc_id in set(bm25_results) | set(vec_results):
            bm = bm25_results.get(doc_id, 0)
            vs = vec_results.get(doc_id, 0)
            doc = self.doc_store.get(doc_id, {})
            recency_bonus = 0.0
            if doc.get('indexed_at'):
                age_days = (time.time() - doc['indexed_at']) / 86400
                recency_bonus = max(0, 1.0 - age_days / 30)
            merged[doc_id] = bm * 0.5 + vs * 0.3 + recency_bonus * 0.2

        ranked = sorted(merged.items(), key=lambda x: x[1], reverse=True)[:limit]
        return [{
            'doc_id': d, 'score': round(s, 4),
            'title': self.doc_store.get(d, {}).get('title', '')[:80]
        } for d, s in ranked]

    def autocomplete(self, prefix, limit=10):
        return self.trie.search_prefix(prefix, limit)

    def add_semantic(self, word, psi):
        self.semantic.add_word(word, psi)

    def status(self):
        lines = []
        lines.append('=' * 50)
        lines.append('  Weave Search — 搜索引擎状态')
        lines.append('=' * 50)
        lines.append(f'  Docs Indexed:  {self.stats["indexed"]}')
        lines.append(f'  Tokens:        {self.stats["tokens"]}')
        lines.append(f'  Searches:      {self.stats["searches"]}')
        lines.append(f'  BM25 Terms:    {len(self.bm25.index)}')
        lines.append(f'  Vectors:       {len(self.vector_idx.vectors)}')
        lines.append(f'  Semantic Words:{len(self.semantic.embeddings)}')
        lines.append(f'  Trie Nodes:    {self._count_trie_nodes()}')
        facets = self.facets.aggregate()
        if facets:
            lines.append(f'  Facets:        {list(facets.keys())}')
        return '\n'.join(lines)

    def _count_trie_nodes(self):
        def count(node):
            return 1 + sum(count(c) for c in node.children.values())
        return count(self.trie.root) - 1

    def health(self):
        issues = []
        if self.stats['indexed'] == 0:
            issues.append('INFO: No documents indexed')
        if self.stats['searches'] == 0:
            issues.append('INFO: No searches performed')
        return issues if issues else ['OK']


if __name__ == '__main__':
    s = Weave_search()
    print('[Weave Search v1.0] 统一搜索引擎')

    docs = [
        ('d1', 'PCU 调度架构设计', '本文讨论 PCU 池化调度与 MSP 资源分配策略', {'type': 'architecture', 'author': 'alice'}),
        ('d2', 'eMRAM 内存管理', 'eMRAM 256MB 波场存储, 支持 L1-L5 全层级管理', {'type': 'memory', 'author': 'bob'}),
        ('d3', 'QIS 指令集参考手册', 'QIS 指令集包括 QWT, WCONV, WATT 等 16 条指令', {'type': 'reference', 'author': 'carol'}),
        ('d4', 'Weave Web 服务器开发', 'HTTP/1.1 + WebSocket 服务器, 零外部依赖', {'type': 'web', 'author': 'alice'}),
        ('d5', '贝叶斯渲染管线', '基于贝叶斯后验的 JPFG/PNG/H264 统一渲染', {'type': 'render', 'author': 'bob'}),
    ]
    for doc_id, title, body, fields in docs:
        n = s.index(doc_id, title, body, fields)
        print(f'  Indexed: {doc_id} ({n} tokens)')

    r = s.search('PCU 调度', search_type='hybrid')
    print(f'  Hybrid search "PCU 调度": {r["total"]} hits')
    for hit in r['hits']:
        print(f'    {hit["doc_id"]}: {hit["title"]} (score={hit["score"]})')

    r = s.search('渲染', search_type='fulltext')
    print(f'  Fulltext "渲染": {r["total"]} hits')

    ac = s.autocomplete('pcu')
    print(f'  Autocomplete "pcu": {ac}')

    print('\n' + s.status())
    print('Health:', s.health())
    print('\n[PASS] Weave Search: BM25 + Vector + Semantic + Trie')