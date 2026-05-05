import csv
import json
from pathlib import Path

def debug_unrecognized_countries(csv_path, mapping_path):
    # 1. 加载现有的映射表
    with open(mapping_path, 'r', encoding='utf-8') as f:
        mapping = json.load(f)
    
    mapping_keys = [k.lower() for k in mapping.keys()]
    
    unrecognized_records = []
    total_count = 0
    empty_c1_count = 0

    # 2. 读取 CSV 文件
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_count += 1
            c1 = row.get('C1', '').lower()
            
            if not c1:
                empty_c1_count += 1
                continue
            
            # 检查是否能匹配到任何已知的国家 Key
            found = False
            for key in mapping_keys:
                if key in c1:
                    found = True
                    break
            
            if not found:
                unrecognized_records.append({
                    'record_id': row.get('record_id', row.get('UT', 'N/A')),
                    'TI': row.get('TI', row.get('title', 'N/A')),
                    'C1': row.get('C1', 'N/A')
                })

    print(f"--- 调试报告 ---")
    print(f"总记录数: {total_count}")
    print(f"C1 字段为空的记录数: {empty_c1_count}")
    print(f"C1 不为空但无法识别国家的记录数: {len(unrecognized_records)}")
    
    if unrecognized_records:
        print("\n未识别记录详情:")
        for i, rec in enumerate(unrecognized_records, 1):
            print(f"{i}. ID: {rec['record_id']}")
            print(f"   Title: {rec['TI']}")
            print(f"   C1: {rec['C1']}")
            print("-" * 20)

if __name__ == "__main__":
    project_root = Path(__file__).parent
    csv_file = project_root / "WoS_Core_Enriched.csv"
    mapping_file = project_root / "country_mapping.json"
    debug_unrecognized_countries(csv_file, mapping_file)
