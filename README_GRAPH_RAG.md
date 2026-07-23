# Graph RAG cho đồ thị Neo4j văn bản pháp quy

Phần này được thêm độc lập để không chỉnh sửa các file crawl/import hiện có.
Module chính là `graph_rag_qa.py`.

## Cấu trúc đang dùng

- `crawl_nodes.py`: crawl danh mục lĩnh vực, loại văn bản, cơ quan ban hành ra CSV.
- `crawl_vanban.py`: crawl danh sách văn bản ra `data/van_ban.csv`.
- `dum_csv_to_DbDUE.py`: import CSV vào Neo4j, tạo node `VanBan`, `CoQuan`, `LinhVuc`, `LoaiVanBan`, `DoiTuong` và các quan hệ.
- `extract_entity.py`: OCR/trích xuất thông tin từ PDF.
- `graph_rag_qa.py`: hỏi đáp RAG dựa trên đồ thị Neo4j.

## Cài dependency

```powershell
pip install -r requirements-rag.txt
```

## Cấu hình Neo4j

Mặc định module dùng cấu hình giống file import hiện tại:

```powershell
$env:NEO4J_URI="neo4j://127.0.0.1:7687"
$env:NEO4J_USER="neo4j"
$env:NEO4J_PASSWORD="12345678"
$env:NEO4J_DATABASE="dbdue"
```

## Chạy không dùng LLM

Lệnh này kiểm tra phần truy xuất từ đồ thị. Nếu chưa cấu hình LLM, chương trình vẫn trả về các nguồn phù hợp nhất.

```powershell
python .\graph_rag_qa.py "Các văn bản về tuyển sinh còn hiệu lực?"
```

## Chạy với OpenAI hoặc API tương thích OpenAI

```powershell
$env:LLM_PROVIDER="openai"
$env:OPENAI_API_KEY="sk-..."
$env:LLM_MODEL="gpt-4o-mini"

python .\graph_rag_qa.py "Quyết định 1478/QĐ-ĐHĐN nói về nội dung gì?"
```

Nếu dùng endpoint tương thích OpenAI khác:

```powershell
$env:LLM_PROVIDER="openai-compatible"
$env:LLM_API_KEY="your-key"
$env:LLM_BASE_URL="https://your-provider.example/v1"
$env:LLM_MODEL="your-model"
```

## Chạy với Ollama local

```powershell
$env:LLM_PROVIDER="ollama"
$env:LLM_MODEL="llama3.1"

python .\graph_rag_qa.py "Những văn bản nào thuộc lĩnh vực đào tạo?"
```

## Chế độ hỏi đáp liên tục

```powershell
python .\graph_rag_qa.py --interactive
```

Thêm `--show-context` nếu muốn xem context được gửi cho LLM:

```powershell
python .\graph_rag_qa.py "Văn bản nào do Bộ Giáo dục và Đào tạo ban hành?" --show-context
```
