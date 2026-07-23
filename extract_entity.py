import os
from pdf2image import convert_from_path
import pytesseract
import re

# Chỉ định đường dẫn tới tệp Tesseract trên máy tính (nếu cần, ví dụ trên Windows)
# pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\\Tesseract-OCR\\tesseract.exe'
def extract_text_from_scanned_pdf(pdf_path):
    """Chuyển đổi PDF dạng ảnh sang văn bản sử dụng OCR"""
    text = ""
    try:
        # Chuyển từng trang PDF thành hình ảnh
        # (Nếu hệ điều hành yêu cầu, thêm poppler_path vào hàm convert_from_path)

        pages = convert_from_path(
            pdf_path, 
            300, 
            poppler_path=r'C:/Program Files/poppler-26.02.0/Library/bin' # Thay đổi đường dẫn này theo thực tế trên máy của bạn
        )
        print("Đọc PDF thành công!")
        for page in pages:
            # Sử dụng pytesseract để nhận dạng chữ tiếng Việt ('vie')
            page_text = pytesseract.image_to_string(page, lang='vie')
            text += page_text + "\n"
            
    except Exception as e:
        print(f"Lỗi chuyển đổi hoặc OCR: {e}")
    # print("TEXT:  ",text)    
    return text

def extract_entities(text):
    """Trích xuất các thông tin từ văn bản đã được OCR"""
    # 1. Trích xuất số hiệu văn bản
    so_hieu_match = re.search(r'Số:\s*([^\n\r]+)', text, re.IGNORECASE)
    so_hieu = so_hieu_match.group(1).strip() if so_hieu_match else "Không tìm thấy"

    # 2. Trích xuất ngày ban hành
    ngay_match = re.search(r'ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})', text, re.IGNORECASE)
    if ngay_match:
        ngay_ban_hanh = f"Ngày {ngay_match.group(1)} tháng {ngay_match.group(2)} năm {ngay_match.group(3)}"
    else:
        ngay_ban_hanh = "Không tìm thấy"

    # 3. Trích xuất người ký
    nguoi_ky_match = re.search(r'KT\.\s*BỘ TRƯỞNG\s*THỨ TRƯỞNG\s*(?:[^\n\r]*)\s*([^\n\r]+)', text, re.IGNORECASE)
    nguoi_ky = nguoi_ky_match.group(1).strip() if nguoi_ky_match else "Không tìm thấy"

    # 4. Trích xuất trích yếu
    trich_yeu_match = re.search(r'QUYẾT ĐỊNH\s*(?:[^\n\r]*)\s*(?:về việc|Công bố)\s*([^\n\r]+)', text, re.IGNORECASE)
    trich_yeu = trich_yeu_match.group(1).strip() if trich_yeu_match else "Không tìm thấy"

    return {
        "Số hiệu": so_hieu,
        "Trích yếu": trich_yeu,
        "Ngày ban hành": ngay_ban_hanh,
        "Người ký": nguoi_ky
    }

# --- Thực thi chương trình ---
if __name__ == "__main__":
    # Lấy thư mục chứa file script hiện tại
    current_dir = os.path.dirname(os.path.abspath(__file__))

# Tạo đường dẫn đầy đủ đến file PDF
    pdf_path = os.path.join(current_dir, "data_pdf\\519_754.pdf")
    print("pdf_path:",pdf_path)
    # Bước 1: Chuyển đổi PDF ảnh sang văn bản bằng OCR
    text_content = extract_text_from_scanned_pdf(pdf_path)
    print("Text content:", text_content)
    # Bước 2: Trích xuất các thuộc tính
    extracted_data = extract_entities(text_content)
    
    for key, value in extracted_data.items():
        print(f"{key}: {value}")