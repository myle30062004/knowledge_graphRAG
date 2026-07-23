from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import pandas as pd
import time
import os

def crawl_all_pages(url):
    options = webdriver.ChromeOptions()
    # options.add_argument("--headless") # Bỏ dấu # nếu muốn chạy ngầm, không mở cửa sổ trình duyệt
    
    # Khởi tạo trình duyệt. Selenium Manager sẽ tự động tải/sử dụng đúng driver cho Chrome 140.x
    driver = webdriver.Chrome(executable_path='E:/Setup/Chrome/chromedriver.exe')
    
    all_data = []
    page_index = 1
    
    try:
        driver.get(url)
        time.sleep(3) # Chờ trang web tải xong
        
        while True:
            print(f"Đang thu thập dữ liệu từ trang: {page_index}")
            
            # Đợi bảng dữ liệu xuất hiện
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "table"))
            )
            
            table = driver.find_element(By.TAG_NAME, "table")
            rows = table.find_elements(By.TAG_NAME, "tr")[1:] # Bỏ qua dòng tiêu đề
            
            for index, row in enumerate(rows):
                # Bỏ qua dòng thứ 0 (thường là dòng tiêu đề)
                if index == 1:
                    continue
                try:
                    cols = row.find_elements(By.TAG_NAME, "td")
                    if len(cols) >= 6:
                        if "ID" not in cols[0].text.strip():
                            item = {
                                "ID": cols[0].text.strip(),
                                "LĨNH VỰC": cols[1].text.strip(),
                                "TÊN VĂN BẢN": cols[2].text.strip(),
                                "SỐ HIỆU": cols[3].text.strip(),
                                "NGÀY BAN HÀNH": cols[4].text.strip(),
                                "NGÀY HIỆU LỰC": cols[5].text.strip(),
                                "CƠ QUAN BAN HÀNH": cols[6].text.strip(),
                                "LOẠI": cols[7].text.strip(), #if len(cols) > 6 else "N/A",
                                "TÌNH TRẠNG": cols[8].text.strip() #if len(cols) > 7 else "Còn hiệu lực"
                            }
                            all_data.append(item)
                except Exception as e:
                    continue
            
            # Chuyển trang (nhấn nút Tiếp)
            try:
                next_button = driver.find_element(By.PARTIAL_LINK_TEXT, ">") 
                next_button.click()
                page_index += 1
                time.sleep(3) # Chờ trang mới tải
            except Exception:
                print("Đã duyệt hết tất cả các trang dữ liệu.")
                break
                
    finally:
        driver.quit()
        
    return all_data

def save_to_csv(data_records):
    """Lưu dữ liệu xuống thư mục data/van_ban.csv"""
    df = pd.DataFrame(data_records)
    
    os.makedirs('data', exist_ok=True)
    file_path = 'data/van_ban.csv'
    
    df.to_csv(file_path, index=False, encoding='utf-8-sig')
    print(f"\nĐã xuất thành công {len(data_records)} bản ghi ra file CSV tại: {file_path}")
    print(df.head().to_string())

if __name__ == "__main__":
    target_url = "http://dut.udn.vn/VanBanPhapQuy"
    records = crawl_all_pages(target_url)
    
    if records:
        save_to_csv(records)
    else:
        print("Không thu thập được dữ liệu nào.")