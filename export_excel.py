import json
import os
import sys
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

def export_json_to_excel(json_filename, excel_filename):
    json_path = os.path.join(SCRIPT_DIR, json_filename)
    if not os.path.exists(json_path):
        print(f"[!] Khong tim thay tep: {json_path}")
        return False
    
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if not data:
            print(f"[!] Tep '{json_filename}' chua co du lieu.")
            return False

        df = pd.DataFrame(data)
        excel_path = os.path.join(SCRIPT_DIR, excel_filename)
        
        column_order = [
            "stt", "title", "cuisineType", "phone", "email", 
            "website", "facebook", "instagram", "address", 
            "totalScore", "url", "source"
        ]
        cols = [c for c in column_order if c in df.columns] + [c for c in df.columns if c not in column_order]
        df = df[cols]

        df.to_excel(excel_path, index=False, engine='openpyxl')
        print(f"[OK] Da xuat thanh cong {len(df)} ban ghi sang: {excel_path}")
        return True
    except Exception as e:
        print(f"[!] Loi khi xuat Excel: {e}")
        return False

def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "all"
    if target in ("hotel", "all"):
        export_json_to_excel("data.json", "Danh_sach_Khach_san.xlsx")
    if target in ("restaurant", "all"):
        export_json_to_excel("data_restaurants.json", "Danh_sach_Nha_hang.xlsx")

if __name__ == "__main__":
    main()
