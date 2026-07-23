# -*- coding: utf-8 -*-
"""Graph-based RAG question answering for the existing Neo4j legal-document graph.

This module is intentionally standalone so the existing crawl/import scripts stay
unchanged. It retrieves graph records from Neo4j, formats them as grounded
context, and optionally sends that context to an LLM.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import textwrap
import unicodedata
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence

try:
    import requests
except ImportError:  # pragma: no cover - handled at runtime
    requests = None

try:
    from neo4j import GraphDatabase
except ImportError:  # pragma: no cover - handled at runtime
    GraphDatabase = None


TOKEN_RE = re.compile(r"[0-9A-Za-zÀ-ỹĐđ/_\-.]+", re.UNICODE)

STOPWORDS = {
    "ai",
    "anh",
    "ban",
    "bang",
    "bao",
    "bi",
    "boi",
    "cac",
    "can",
    "cho",
    "co",
    "con",
    "cua",
    "da",
    "dang",
    "de",
    "den",
    "duoc",
    "gi",
    "hay",
    "hoi",
    "khong",
    "la",
    "lai",
    "len",
    "mot",
    "nao",
    "nay",
    "nhung",
    "noi",
    "o",
    "ra",
    "sao",
    "the",
    "thi",
    "theo",
    "trong",
    "tu",
    "va",
    "van",
    "ve",
    "voi",
    "văn",
    "bản",
}


@dataclass
class Neo4jConfig:
    uri: str
    user: str
    password: str
    database: str

    @classmethod
    def from_env(cls) -> "Neo4jConfig":
        return cls(
            uri=os.getenv("NEO4J_URI", "neo4j://127.0.0.1:7687"),
            user=os.getenv("NEO4J_USER", "neo4j"),
            password=os.getenv("NEO4J_PASSWORD", "12345678"),
            database=os.getenv("NEO4J_DATABASE", "dbdue"),
        )


@dataclass
class RetrievedDocument:
    index: int
    score: float
    data: Dict[str, Any]

    @property
    def citation(self) -> str:
        return f"VB{self.index}"

    def source_line(self) -> str:
        so_hieu = self.data.get("so_hieu") or "không rõ số hiệu"
        ten = self.data.get("ten") or "không rõ tên văn bản"
        ngay_ban_hanh = self.data.get("ngay_ban_hanh") or "không rõ ngày"
        return f"[{self.citation}] {so_hieu} | {ten} | ban hành: {ngay_ban_hanh}"


@dataclass
class RetrievalResult:
    documents: List[RetrievedDocument]
    categories: List[Dict[str, Any]]
    graph_summary: Dict[str, int]
    had_direct_match: bool


@dataclass
class QAResult:
    answer: str
    retrieval: RetrievalResult
    context: str


def load_env_file(path: str) -> None:
    """Load KEY=VALUE lines from a local env file without overriding real env vars."""
    if not path or not os.path.exists(path):
        return

    with open(path, "r", encoding="utf-8") as env_file:
        for raw_line in env_file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


def configure_console_encoding() -> None:
    """Make Vietnamese CLI output work on Windows consoles using legacy code pages."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except Exception:
            pass


def strip_accents(value: str) -> str:
    value = value.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    lowered = strip_accents(str(value)).lower()
    return re.sub(r"\s+", " ", lowered).strip()


def tokenize(question: str) -> List[str]:
    tokens: List[str] = []
    for raw_token in TOKEN_RE.findall(question):
        normalized = normalize_text(raw_token)
        pieces = re.split(r"[/_\-.]+", normalized)
        candidates = [normalized] + [piece for piece in pieces if piece]
        for candidate in candidates:
            if len(candidate) < 2:
                continue
            if candidate in STOPWORDS:
                continue
            if candidate not in tokens:
                tokens.append(candidate)
    return tokens


def join_values(values: Iterable[Any]) -> str:
    return " ".join(str(value) for value in values if value not in (None, "", []))


class GraphRetriever:
    def __init__(self, config: Neo4jConfig, pool_limit: int = 2000) -> None:
        if GraphDatabase is None:
            raise RuntimeError("Thiếu thư viện neo4j. Cài bằng: pip install -r requirements-rag.txt")
        self.driver = GraphDatabase.driver(config.uri, auth=(config.user, config.password))
        self.database = config.database
        self.pool_limit = pool_limit

    def close(self) -> None:
        self.driver.close()

    def retrieve(self, question: str, limit: int = 8) -> RetrievalResult:
        terms = tokenize(question)
        documents = self._fetch_documents()
        categories = self._fetch_categories()
        summary = self._fetch_graph_summary()

        ranked_documents = self._rank_documents(documents, terms)
        ranked_categories = self._rank_categories(categories, terms)
        positive_documents = [doc for doc in ranked_documents if doc.score > 0]
        selected = positive_documents[:limit] if positive_documents else ranked_documents[:limit]

        for position, document in enumerate(selected, start=1):
            document.index = position

        return RetrievalResult(
            documents=selected,
            categories=ranked_categories[:12],
            graph_summary=summary,
            had_direct_match=bool(positive_documents),
        )

    def _read(self, cypher: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        with self.driver.session(database=self.database) as session:
            result = session.run(cypher, parameters or {})
            return [record.data() for record in result]

    def _fetch_documents(self) -> List[Dict[str, Any]]:
        cypher = """
        MATCH (v:VanBan)
        OPTIONAL MATCH (v)-[:THUOC_LINH_VUC]->(lv:LinhVuc)
        OPTIONAL MATCH (v)-[:BAN_HANH]->(cq:CoQuan)
        OPTIONAL MATCH (v)-[:THUOC_LOAI_VAN_BAN]->(loai:LoaiVanBan)
        OPTIONAL MATCH (v)-[:THAY_THE]->(old:VanBan)
        OPTIONAL MATCH (newer:VanBan)-[:THAY_THE]->(v)
        RETURN
            v.id AS id,
            v.ten AS ten,
            v.so_hieu AS so_hieu,
            v.ngay_ban_hanh AS ngay_ban_hanh,
            v.ngay_hieu_luc AS ngay_hieu_luc,
            v.tinh_trang AS tinh_trang,
            lv.ten AS linh_vuc,
            cq.ten AS co_quan,
            loai.ten AS loai,
            collect(DISTINCT old{.id, .so_hieu, .ten}) AS thay_the,
            collect(DISTINCT newer{.id, .so_hieu, .ten}) AS bi_thay_the_boi
        ORDER BY v.id DESC
        LIMIT $limit
        """
        return self._read(cypher, {"limit": self.pool_limit})

    def _fetch_categories(self) -> List[Dict[str, Any]]:
        cypher = """
        MATCH (n)
        WHERE n:CoQuan OR n:LinhVuc OR n:LoaiVanBan OR n:DoiTuong
        RETURN labels(n)[0] AS label, n.ten AS ten
        ORDER BY label, ten
        LIMIT 500
        """
        return self._read(cypher)

    def _fetch_graph_summary(self) -> Dict[str, int]:
        cypher = """
        CALL {
            MATCH (v:VanBan) RETURN 'VanBan' AS label, count(v) AS total
            UNION ALL
            MATCH (c:CoQuan) RETURN 'CoQuan' AS label, count(c) AS total
            UNION ALL
            MATCH (l:LinhVuc) RETURN 'LinhVuc' AS label, count(l) AS total
            UNION ALL
            MATCH (t:LoaiVanBan) RETURN 'LoaiVanBan' AS label, count(t) AS total
            UNION ALL
            MATCH (d:DoiTuong) RETURN 'DoiTuong' AS label, count(d) AS total
        }
        RETURN label, total
        """
        rows = self._read(cypher)
        return {row["label"]: row["total"] for row in rows}

    def _rank_documents(self, documents: Sequence[Dict[str, Any]], terms: Sequence[str]) -> List[RetrievedDocument]:
        ranked: List[RetrievedDocument] = []
        for document in documents:
            score = self._score_document(document, terms)
            ranked.append(RetrievedDocument(index=0, score=score, data=document))

        return sorted(
            ranked,
            key=lambda item: (
                item.score,
                normalize_text(item.data.get("id", "")),
            ),
            reverse=True,
        )

    def _score_document(self, document: Dict[str, Any], terms: Sequence[str]) -> float:
        if not terms:
            return 0.0

        title = normalize_text(document.get("ten"))
        number = normalize_text(document.get("so_hieu"))
        category_text = normalize_text(
            join_values([document.get("linh_vuc"), document.get("co_quan"), document.get("loai")])
        )
        status_text = normalize_text(
            join_values([document.get("tinh_trang"), document.get("ngay_ban_hanh"), document.get("ngay_hieu_luc")])
        )
        relation_text = normalize_text(
            join_values(
                [
                    join_values(item.values()) for item in document.get("thay_the", []) if isinstance(item, dict)
                ]
                + [
                    join_values(item.values())
                    for item in document.get("bi_thay_the_boi", [])
                    if isinstance(item, dict)
                ]
            )
        )
        all_text = " ".join([title, number, category_text, status_text, relation_text])

        score = 0.0
        matched_terms = 0
        for term in terms:
            if term in all_text:
                matched_terms += 1
                score += 1.0
            if term in title:
                score += 4.0
            if term in number:
                score += 7.0
            if term in category_text:
                score += 3.0
            if term in status_text:
                score += 1.5
            if term in relation_text:
                score += 2.5

        if matched_terms == len(terms):
            score += 4.0
        elif matched_terms >= max(1, len(terms) // 2):
            score += 1.5

        return score

    def _rank_categories(self, categories: Sequence[Dict[str, Any]], terms: Sequence[str]) -> List[Dict[str, Any]]:
        ranked: List[Dict[str, Any]] = []
        for category in categories:
            category_text = normalize_text(join_values(category.values()))
            score = sum(1 for term in terms if term in category_text)
            if score:
                ranked.append({**category, "score": score})
        return sorted(ranked, key=lambda item: (item["score"], item["label"], item["ten"]), reverse=True)


class LLMClient:
    def __init__(
        self,
        provider: str,
        model: Optional[str] = None,
        temperature: float = 0.1,
    ) -> None:
        self.provider = provider.lower()
        self.temperature = temperature
        self.model = model or self._default_model()

    @classmethod
    def from_env(
        cls,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.1,
    ) -> "LLMClient":
        selected_provider = provider or os.getenv("LLM_PROVIDER", "none")
        selected_model = model or os.getenv("LLM_MODEL") or os.getenv("OPENAI_MODEL")
        return cls(selected_provider, selected_model, temperature)

    def is_configured(self) -> bool:
        if self.provider in {"none", "off", "fallback"}:
            return False
        if requests is None:
            return False
        if self.provider in {"openai", "openai-compatible", "openai_compatible"}:
            return bool(os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY"))
        if self.provider == "ollama":
            return True
        return False

    def chat(self, messages: List[Dict[str, str]]) -> str:
        if not self.is_configured():
            raise RuntimeError("LLM chưa được cấu hình hoặc thiếu thư viện requests.")
        if self.provider in {"openai", "openai-compatible", "openai_compatible"}:
            return self._chat_openai_compatible(messages)
        if self.provider == "ollama":
            return self._chat_ollama(messages)
        raise RuntimeError(f"Provider LLM chưa hỗ trợ: {self.provider}")

    def _default_model(self) -> str:
        if self.provider == "ollama":
            return "llama3.1"
        return "gpt-4o-mini"

    def _chat_openai_compatible(self, messages: List[Dict[str, str]]) -> str:
        assert requests is not None
        api_key = os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY")
        base_url = (
            os.getenv("OPENAI_BASE_URL")
            or os.getenv("LLM_BASE_URL")
            or "https://api.openai.com/v1"
        ).rstrip("/")
        response = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
            },
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        return payload["choices"][0]["message"]["content"].strip()

    def _chat_ollama(self, messages: List[Dict[str, str]]) -> str:
        assert requests is not None
        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        response = requests.post(
            f"{base_url}/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {"temperature": self.temperature},
            },
            timeout=120,
        )
        response.raise_for_status()
        return response.json()["message"]["content"].strip()


class GraphRAGQA:
    def __init__(self, retriever: GraphRetriever, llm: LLMClient) -> None:
        self.retriever = retriever
        self.llm = llm

    def ask(self, question: str, limit: int = 8) -> QAResult:
        retrieval = self.retriever.retrieve(question, limit=limit)
        context = self._build_context(retrieval)
        messages = self._build_messages(question, context)

        if self.llm.is_configured():
            answer = self.llm.chat(messages)
        else:
            answer = self._fallback_answer(retrieval)

        return QAResult(answer=answer, retrieval=retrieval, context=context)

    def _build_messages(self, question: str, context: str) -> List[Dict[str, str]]:
        system_prompt = (
            "Bạn là trợ lý hỏi đáp về văn bản pháp quy dựa trên đồ thị Neo4j. "
            "Chỉ sử dụng thông tin trong CONTEXT. Nếu CONTEXT không đủ dữ liệu, "
            "hãy nói rõ là chưa đủ dữ liệu trong đồ thị. Khi nêu thông tin từ văn bản, "
            "trích nguồn bằng mã như [VB1], [VB2]. Trả lời bằng tiếng Việt, ngắn gọn, "
            "ưu tiên gạch đầu dòng khi có nhiều văn bản."
        )
        user_prompt = f"QUESTION:\n{question}\n\nCONTEXT:\n{context}"
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    def _build_context(self, retrieval: RetrievalResult) -> str:
        lines: List[str] = []
        if retrieval.graph_summary:
            summary = ", ".join(f"{label}: {total}" for label, total in retrieval.graph_summary.items())
            lines.append(f"Tổng quan đồ thị: {summary}")

        if retrieval.categories:
            lines.append("Danh mục/đối tượng liên quan:")
            for item in retrieval.categories:
                lines.append(f"- {item.get('label')}: {item.get('ten')}")

        if retrieval.documents:
            lines.append("Văn bản truy xuất:")
            for document in retrieval.documents:
                data = document.data
                lines.extend(
                    [
                        f"[{document.citation}]",
                        f"- ID: {data.get('id')}",
                        f"- Số hiệu: {data.get('so_hieu')}",
                        f"- Tên văn bản: {data.get('ten')}",
                        f"- Lĩnh vực: {data.get('linh_vuc')}",
                        f"- Cơ quan ban hành: {data.get('co_quan')}",
                        f"- Loại: {data.get('loai')}",
                        f"- Ngày ban hành: {data.get('ngay_ban_hanh')}",
                        f"- Ngày hiệu lực: {data.get('ngay_hieu_luc')}",
                        f"- Tình trạng: {data.get('tinh_trang')}",
                    ]
                )

                replaced = self._format_related(data.get("thay_the"))
                replaced_by = self._format_related(data.get("bi_thay_the_boi"))
                if replaced:
                    lines.append(f"- Thay thế văn bản: {replaced}")
                if replaced_by:
                    lines.append(f"- Bị thay thế bởi: {replaced_by}")

        if not retrieval.had_direct_match:
            lines.append(
                "Lưu ý truy xuất: không có kết quả khớp mạnh; danh sách trên là các văn bản mới/gần nhất trong đồ thị."
            )

        return "\n".join(lines)

    def _format_related(self, items: Optional[Sequence[Dict[str, Any]]]) -> str:
        if not items:
            return ""
        formatted = []
        for item in items:
            if not isinstance(item, dict):
                continue
            so_hieu = item.get("so_hieu") or "không rõ số hiệu"
            ten = item.get("ten") or "không rõ tên"
            formatted.append(f"{so_hieu} - {ten}")
        return "; ".join(formatted)

    def _fallback_answer(self, retrieval: RetrievalResult) -> str:
        if not retrieval.documents:
            return (
                "Chưa tìm thấy văn bản phù hợp trong đồ thị. "
                "Bạn có thể kiểm tra Neo4j đã import dữ liệu chưa."
            )

        header = (
            "Chưa cấu hình LLM, nên hệ thống trả về kết quả truy xuất từ đồ thị. "
            "Đặt LLM_PROVIDER và API key để sinh câu trả lời tự nhiên hơn."
        )
        if not retrieval.had_direct_match:
            header += " Hiện chưa có kết quả khớp mạnh với câu hỏi."

        lines = [header, "", "Nguồn phù hợp nhất:"]
        for document in retrieval.documents[:5]:
            lines.append(f"- {document.source_line()}")
        return "\n".join(lines)


def print_result(result: QAResult, show_context: bool = False) -> None:
    print("\n=== Trả lời ===")
    print(result.answer.strip())

    print("\n=== Nguồn từ đồ thị ===")
    if result.retrieval.documents:
        for document in result.retrieval.documents:
            print(f"- {document.source_line()} (score={document.score:.1f})")
    else:
        print("- Không có nguồn phù hợp.")

    if show_context:
        print("\n=== Context gửi cho LLM ===")
        print(result.context)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Hỏi đáp RAG dựa trên đồ thị Neo4j văn bản pháp quy.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("question", nargs="*", help="Câu hỏi cần trả lời.")
    parser.add_argument("--interactive", "-i", action="store_true", help="Chạy chế độ hỏi đáp liên tục.")
    parser.add_argument("--env-file", default=".env", help="File env tùy chọn để nạp cấu hình.")
    parser.add_argument("--provider", default=None, help="LLM provider: openai, openai-compatible, ollama, none.")
    parser.add_argument("--model", default=None, help="Tên model LLM.")
    parser.add_argument("--limit", type=int, default=8, help="Số văn bản đưa vào context.")
    parser.add_argument("--pool-limit", type=int, default=2000, help="Số node VanBan lấy từ Neo4j để xếp hạng.")
    parser.add_argument("--temperature", type=float, default=0.1, help="Độ sáng tạo của LLM.")
    parser.add_argument("--show-context", action="store_true", help="In context đã gửi cho LLM.")
    return parser


def make_qa(args: argparse.Namespace) -> GraphRAGQA:
    load_env_file(args.env_file)
    config = Neo4jConfig.from_env()
    retriever = GraphRetriever(config, pool_limit=args.pool_limit)
    llm = LLMClient.from_env(args.provider, args.model, args.temperature)
    return GraphRAGQA(retriever, llm)


def run_interactive(qa: GraphRAGQA, args: argparse.Namespace) -> None:
    print("Graph RAG đã sẵn sàng. Nhập 'exit' hoặc 'quit' để thoát.")
    while True:
        try:
            question = input("\nCâu hỏi> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if question.lower() in {"exit", "quit", "q"}:
            break
        if not question:
            continue

        result = qa.ask(question, limit=args.limit)
        print_result(result, show_context=args.show_context)


def main(argv: Optional[Sequence[str]] = None) -> int:
    configure_console_encoding()
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    question = " ".join(args.question).strip()
    if not args.interactive and not question:
        parser.error("Cần truyền câu hỏi hoặc dùng --interactive.")

    qa: Optional[GraphRAGQA] = None
    try:
        qa = make_qa(args)
        if args.interactive:
            run_interactive(qa, args)
        else:
            result = qa.ask(question, limit=args.limit)
            print_result(result, show_context=args.show_context)
        return 0
    except Exception as exc:
        print("\nLỗi khi chạy Graph RAG:", file=sys.stderr)
        print(textwrap.fill(str(exc), width=100), file=sys.stderr)
        return 1
    finally:
        if qa is not None:
            qa.retriever.close()


if __name__ == "__main__":
    raise SystemExit(main())
