import csv
import json
from pathlib import Path
from collections import Counter

def check_country_coverage(csv_path, mapping_path):
    # 1. 加载现有的映射表
    with open(mapping_path, 'r', encoding='utf-8') as f:
        mapping = json.load(f)
    
    mapping_keys = [k.lower() for k in mapping.keys()]
    
    unrecognized_records = []
    total_count = 0
    recognized_count = 0

    # 2. 读取 CSV 文件
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_count += 1
            c1 = row.get('C1', '').lower()
            
            # 如果 C1 为空，我们跳过它（因为它本来就没有地址信息）
            if not c1:
                continue
            
            # 检查是否能匹配到任何已知的国家 Key
            found = False
            for key in mapping_keys:
                if key in c1:
                    found = True
                    break
            
            if found:
                recognized_count += 1
            else:
                # 记录未识别的完整记录信息
                unrecognized_records.append({
                    'record_id': row.get('record_id', row.get('UT', 'N/A')),
                    'TI': row.get('TI', row.get('title', 'N/A')),
                    'C1': row.get('C1', 'N/A')
                })

    # 3. 打印报告
    print(f"--- 国家识别完整性详细报告 ---")
    print(f"总记录数: {total_count}")
    print(f"成功识别国家数: {recognized_count} ({recognized_count/total_count:.2%})")
    print(f"未识别记录数: {len(unrecognized_records)}")
    
    if unrecognized_records:
        print("\n" + "="*50)
        print(f"{'ID':<15} | {'Title (Truncated)':<40} | {'C1 Address Field'}")
        print("-" * 120)
        for rec in unrecognized_records:
            title = rec['TI'][:37] + "..." if len(rec['TI']) > 37 else rec['TI']
            print(f"{rec['record_id']:<15} | {title:<40} | {rec['C1']}")
        print("="*50)

        # 进一步分析未识别地址的末尾，给出建议
        potential_new_countries = []
        for rec in unrecognized_records:
            addr = rec['C1'].lower().strip().rstrip('.').split(',')
            if addr:
                last_part = addr[-1].strip()
                last_word = last_part.split(' ')[-1]
                if len(last_word) > 2:
                    potential_new_countries.append(last_word)
        
        if potential_new_countries:
            print("\n建议补充到映射表的词汇 (从 C1 末尾提取):")
            counts = Counter(potential_new_countries).most_common()
            for word, freq in counts:
                print(f"  - {word}: {freq} 次")

if __name__ == "__main__":
    project_root = Path(__file__).parent
    csv_file = project_root / "WoS_Core_Enriched.csv"
    mapping_file = project_root / "country_mapping.json"
    
    if csv_file.exists() and mapping_file.exists():
        check_country_coverage(csv_file, mapping_file)
    else:
        print("错误: 找不到 CSV 文件或映射表文件。")
