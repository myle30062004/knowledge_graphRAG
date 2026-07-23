import requests
from bs4 import BeautifulSoup
import pandas as pd
import os

def get_dropdown_options(url):
    """
    Hàm lấy dữ liệu từ các combobox/dropdown trên trang tra cứu Văn bản pháp quy
    """
    try:
        # Gửi yêu cầu GET tới trang web
        response = requests.get(url, timeout=10)
        
        # Kiểm tra xem kết nối có thành công không
        if response.status_code != 200:
            return f"Không thể kết nối đến trang web. Mã trạng thái: {response.status_code}"
        
        # Dùng BeautifulSoup để phân tích nội dung HTML
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Tìm tất cả các thẻ select (thường đại diện cho các combobox trên web)
        select_tags = soup.find_all('select')
        
        result = {}
        
        # Duyệt qua các thẻ select để lấy tên mục và các tùy chọn (options)
        for select in select_tags:
            # Lấy id hoặc name của select làm tên mục
            select_name = select.get('id') or select.get('name') or 'Chưa rõ tên'
            
            options = []
            for option in select.find_all('option'):
                # Loại bỏ các giá trị mặc định trống rỗng
                if option.text.strip():
                    options.append(option.text.strip())
            
            result[select_name] = options
            
        return result

    except Exception as e:
        return f"Đã xảy ra lỗi: {e}"

def export_to_csv(crawled_data):
    """
    Hàm tạo và ghi các tùy chọn ra 3 file CSV tương ứng: 
    Lĩnh vực, Loại văn bản, Cơ quan ban hành
    """
    # Đảm bảo thư mục 'data' tồn tại
    os.makedirs('data', exist_ok=True)
    
    # Giả định thứ tự hoặc tên các key của select từ trang web:
    # (Bạn có thể điều chỉnh tên key nếu web có id khác)
    keys = list(crawled_data.keys())
    
    # 1. File cho Lĩnh vực (nếu có dữ liệu)
    df_linh_vuc = pd.DataFrame()
    if len(keys) > 0:
        k = keys[0] # Thay đổi index tương ứng với ID của Lĩnh vực trên HTML
        df_linh_vuc = pd.DataFrame({"TenLinhVuc": crawled_data[k]})
        df_linh_vuc.index.name = "ID_LinhVuc"
        df_linh_vuc.reset_index(inplace=True)
        df_linh_vuc['ID_LinhVuc'] = df_linh_vuc['ID_LinhVuc'] + 1
        df_linh_vuc.to_csv('data/linh_vuc.csv', index=False, encoding='utf-8-sig')

    # 2. File cho Loại văn bản (nếu có dữ liệu)
    df_loai = pd.DataFrame()
    if len(keys) > 1:
        k = keys[1] # Thay đổi index tương ứng với ID của Loại văn bản trên HTML
        df_loai = pd.DataFrame({"TenLoaiVanBan": crawled_data[k]})
        df_loai.index.name = "ID_LoaiVanBan"
        df_loai.reset_index(inplace=True)
        df_loai['ID_LoaiVanBan'] = df_loai['ID_LoaiVanBan'] + 1
        df_loai.to_csv('data/loai_van_ban.csv', index=False, encoding='utf-8-sig')
        
    # 3. File cho Cơ quan ban hành (nếu có dữ liệu)
    df_co_quan = pd.DataFrame()
    if len(keys) > 2:
        k = keys[2] # Thay đổi index tương ứng với ID của Cơ quan ban hành trên HTML
        df_co_quan = pd.DataFrame({"TenCoQuan": crawled_data[k]})
        df_co_quan.index.name = "ID_CoQuan"
        df_co_quan.reset_index(inplace=True)
        df_co_quan['ID_CoQuan'] = df_co_quan['ID_CoQuan'] + 1
        df_co_quan.to_csv('data/co_quan_ban_hanh.csv', index=False, encoding='utf-8-sig')
        
    print("\nĐã tạo thành công các file CSV trong thư mục 'data/':")
    print("- data/linh_vuc.csv")
    print("- data/loai_van_ban.csv")
    print("- data/co_quan_ban_hanh.csv")

# --- Thực thi chương trình ---
if __name__ == "__main__":
    url = "http://dut.udn.vn/VanBanPhapQuy"
    data = get_dropdown_options(url)
    
    if isinstance(data, dict):
        # In kết quả lấy được ra màn hình console
        for key, values in data.items():
            print(f"\n--- Mục: {key} ---")
            for idx, val in enumerate(values, 1):
                print(f"{idx}. {val}")
                
        # Gọi hàm xuất ra CSV
        export_to_csv(data)
    else:
        print(data)