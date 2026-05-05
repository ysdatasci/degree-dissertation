import csv
from pathlib import Path
from collections import Counter

def check_sc_coverage(csv_path):
    # 定义现有的分类关键词逻辑
    categories = {
        'CS': ['Computer Science', 'Information Systems', 'Artificial Intelligence', 'Software Engineering'],
        'ENG': ['Engineering', 'Electrical & Electronic', 'Automation & Control Systems', 'Telecommunications'],
        'MATH': ['Mathematics', 'Statistics', 'Applied Mathematics'],
        'MED': ['Medical Informatics', 'Health Care Sciences & Services', 'Neurosciences & Neurology'],
        'SOCIAL': ['Psychology', 'Social Sciences', 'Management']
    }
    
    unrecognized_sc = Counter()
    
    # SC 字段统计
    all_sc_counts = Counter()
    sc_main_cat_counts = Counter()
    
    # WC 字段统计
    all_wc_counts = Counter()
    wc_main_cat_counts = Counter()
    wc_sub_cat_counts = Counter()
    
    total_sc_occurrences = 0
    total_wc_occurrences = 0
    recognized_sc_occurrences = 0
    
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # 1. 统计 SC 字段 (一级学科)
            sc_text = row.get('SC', '')
            if sc_text:
                sc_list = [s.strip() for s in sc_text.split(';') if s.strip()]
                for sc in sc_list:
                    total_sc_occurrences += 1
                    all_sc_counts[sc] += 1
                    sc_main_cat_counts[sc] += 1 # SC 通常就是一级学科
                    
                    # 覆盖率检查逻辑
                    is_recognized = False
                    for cat, keywords in categories.items():
                        if any(kw.lower() in sc.lower() for kw in keywords):
                            is_recognized = True
                            break
                    if is_recognized:
                        recognized_sc_occurrences += 1
                    else:
                        unrecognized_sc[sc] += 1

            # 2. 统计 WC 字段 (层级学科)
            wc_text = row.get('WC', '')
            if wc_text:
                wc_list = [w.strip() for s in wc_text.split(';') for w in s.split(';') if w.strip()]
                for wc in wc_list:
                    total_wc_occurrences += 1
                    all_wc_counts[wc] += 1
                    if ',' in wc:
                        parts = [p.strip() for p in wc.split(',')]
                        wc_main_cat_counts[parts[0]] += 1
                        for sub in parts[1:]:
                            wc_sub_cat_counts[sub] += 1
                    else:
                        wc_main_cat_counts[wc] += 1

    print(f"--- 学科分类 (SC & WC) 深度统计报告 ---")
    print(f"SC 总出现次数: {total_sc_occurrences} | 已覆盖次数: {recognized_sc_occurrences} ({recognized_sc_occurrences/total_sc_occurrences:.2%})")
    print(f"WC 总出现次数: {total_wc_occurrences}")
    
    print("\n" + "="*60)
    print(f"{'SC 一级学科 (SC Main Category)':<45} | {'频次'}")
    print("-" * 60)
    for cat, count in sc_main_cat_counts.most_common():
        print(f"{cat:<45} | {count} 次")

    print("\n" + "="*60)
    print(f"{'WC 一级大类 (WC Main Category)':<45} | {'频次'}")
    print("-" * 60)
    for cat, count in wc_main_cat_counts.most_common():
        print(f"{cat:<45} | {count} 次")
        
    print("\n" + "="*60)
    print(f"{'WC 二级细分学科 (WC Sub Category)':<45} | {'频次'}")
    print("-" * 60)
    for cat, count in wc_sub_cat_counts.most_common():
        print(f"{cat:<45} | {count} 次")
    print("="*60)

    print("\n" + "="*60)
    print(f"{'WC 完整标签 (Full WC Label)':<45} | {'频次'}")
    print("-" * 60)
    for wc, count in all_wc_counts.most_common(20):
        print(f"{wc:<45} | {count} 次")
    print("="*60)

    if unrecognized_sc:
        print("\n以下是未被现有 5 大类包含的学科 (Top 30):")
        for sc, count in unrecognized_sc.most_common(30):
            print(f"  - {sc}: {count} 次")

if __name__ == "__main__":
    project_root = Path(__file__).parent
    csv_file = project_root / "WoS_Core_Enriched.csv"
    if csv_file.exists():
        check_sc_coverage(csv_file)
    else:
        print("错误: 找不到 WoS_Core_Enriched.csv 文件。")
