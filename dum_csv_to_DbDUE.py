import pandas as pd
from neo4j import GraphDatabase

class Neo4jImporter:
    def __init__(self, uri, user, password, database="db_due"):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self.database = database

    def close(self):
        self.driver.close()

    def query(self, query, parameters=None):
        with self.driver.session(database=self.database) as session:
            session.run(query, parameters)

    def prepare_db(self):
        # Tạo Unique Constraint để tránh trùng lặp và tăng tốc độ truy vấn
        constraints = [
            "CREATE CONSTRAINT IF NOT EXISTS FOR (v:VanBan) REQUIRE v.id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (c:CoQuan) REQUIRE c.ten IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (l:LinhVuc) REQUIRE l.ten IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (t:LoaiVanBan) REQUIRE t.ten IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (d:DoiTuong) REQUIRE d.ten IS UNIQUE"
        ]
        for c in constraints:
            self.query(c)

    def import_data(self):
        # Đọc dữ liệu từ các file CSV
        df_vb = pd.read_csv('data/van_ban.csv')
        df_cq = pd.read_csv('data/co_quan_ban_hanh.csv')
        df_lv = pd.read_csv('data/linh_vuc.csv')
        df_loai = pd.read_csv('data/loai_van_ban.csv')
        df_dt = pd.read_csv('data/doi_tuong.csv')

        # 1. Đổ dữ liệu các Node danh mục (Bỏ qua mục "Tất cả")
        print("Đang tạo các node danh mục...")
        for _, row in df_cq[df_cq['TenCoQuan'] != 'Tất cả'].iterrows():
            self.query("MERGE (:CoQuan {ten: $name})", {"name": row['TenCoQuan']})

        for _, row in df_lv[df_lv['TenLinhVuc'] != 'Tất cả'].iterrows():
            self.query("MERGE (:LinhVuc {ten: $name})", {"name": row['TenLinhVuc']})

        for _, row in df_loai[df_loai['TenLoaiVanBan'] != 'Tất cả'].iterrows():
            self.query("MERGE (:LoaiVanBan {ten: $name})", {"name": row['TenLoaiVanBan']})

        for _, row in df_dt.iterrows():
            self.query("MERGE (:DoiTuong {ten: $name})", {"name": row['TenDoiTuong']})

        # 2. Đổ dữ liệu Văn bản và tạo Quan hệ
        print("Đang tạo node Văn bản và các quan hệ...")
        for _, row in df_vb.iterrows():
            # Tạo node Văn bản
            vb_params = {
                "id": str(row['ID']),
                "ten": row['TÊN VĂN BẢN'],
                "so_hieu": row['SỐ HIỆU'],
                "ngay_bh": row['NGÀY BAN HÀNH'],
                "ngay_hl": row['NGÀY HIỆU LỰC'],
                "tinh_trang": row['TÌNH TRẠNG'],
                "linh_vuc": row['LĨNH VỰC'],
                "co_quan": row['CƠ QUAN BAN HÀNH'],
                "loai": row['LOẠI']
            }

            # Cypher query tạo Văn bản và nối quan hệ
            cypher = """
            MERGE (v:VanBan {id: $id})
            SET v.ten = $ten, 
                v.so_hieu = $so_hieu, 
                v.ngay_ban_hanh = $ngay_bh, 
                v.ngay_hieu_luc = $ngay_hl, 
                v.tinh_trang = $tinh_trang
            
            WITH v
            // Quan hệ THUOC_LINH_VUC
            MATCH (lv:LinhVuc {ten: $linh_vuc})
            MERGE (v)-[:THUOC_LINH_VUC]->(lv)
            
            WITH v
            // Quan hệ BAN_HANH
            MATCH (cq:CoQuan {ten: $co_quan})
            MERGE (v)-[:BAN_HANH]->(cq)
            
            WITH v
            // Quan hệ THUOC_LOAI_VAN_BAN
            MATCH (loai:LoaiVanBan {ten: $loai})
            MERGE (v)-[:THUOC_LOAI_VAN_BAN]->(loai)
            """
            self.query(cypher, vb_params)

            # 3. Xử lý quan hệ THAY_THE (REPLACES) 
            # Dựa trên thông tin trong cột TÌNH TRẠNG (Ví dụ: "Thay thế QĐ 123")
            if "Thay thế" in str(row['TÌNH TRẠNG']):
                so_hieu_cu = row['TÌNH TRẠNG'].split("Thay thế")[-1].strip()
                if so_hieu_cu:
                    self.query("""
                        MATCH (moi:VanBan {so_hieu: $so_moi})
                        MATCH (cu:VanBan {so_hieu: $so_cu})
                        MERGE (moi)-[:THAY_THE]->(cu)
                    """, {"so_moi": row['SỐ HIỆU'], "so_cu": so_hieu_cu})

        print("Hoàn thành dump dữ liệu vào Neo4j!")

# Cấu hình kết nối
URI = "neo4j://127.0.0.1:7687"
USER = "neo4j"
PASSWORD = "12345678" # Thay bằng mật khẩu của bạn

importer = Neo4jImporter(URI, USER, PASSWORD, database="dbdue")
try:
    importer.prepare_db()
    importer.import_data()
finally:
    importer.close()