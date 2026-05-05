import csv
import json
from pathlib import Path
from collections import Counter
from tqdm import tqdm

# ==========================================
# 跨学科性计算模块 (Rao-Stirling 指数)
# ==========================================
def calculate_rs_index(sc_list):
    if not sc_list: return 0.0
    if isinstance(sc_list, str): 
        # 处理 CSV 中的分号分隔字符串
        sc_list = [s.strip() for s in sc_list.split(';') if s.strip()]
    
    if not sc_list: return 0.0
    
    counts = Counter(sc_list)
    total = sum(counts.values())
    probs = {k: v/total for k, v in counts.items()}
    
    def get_distance(s1, s2):
        if s1 == s2: return 0.0
        
        # 定义 6 个核心细分学科分类
        categories = {
            'AI': ['Artificial Intelligence'],
            'EE': ['Electrical & Electronic'],
            'HARDWARE': ['Hardware & Architecture'],
            'THEORY': ['Theory & Methods'],
            'AUTOMATION': ['Automation & Control Systems'],
            'APPS': ['Interdisciplinary Applications']
        }
        
        def find_cat(s):
            for cat, keywords in categories.items():
                if any(kw.lower() in s.lower() for kw in keywords): return cat
            return 'OTHER'
        
        cat1, cat2 = find_cat(s1), find_cat(s2)
        
        # 建立精细化的距离矩阵 (基于您数据的 6 个核心标签)
        cs_cats = ['AI', 'HARDWARE', 'THEORY', 'APPS']
        eng_cats = ['EE', 'AUTOMATION']
        
        # 1. 阵营内部
        if cat1 in cs_cats and cat2 in cs_cats: return 0.2
        if cat1 in eng_cats and cat2 in eng_cats: return 0.1
        
        # 2. 跨 CS 和 ENG 阵营
        if (cat1 in cs_cats and cat2 in eng_cats) or (cat1 in eng_cats and cat2 in cs_cats):
            if 'THEORY' in [cat1, cat2]: return 0.6
            return 0.5
            
        # 3. 兜底 (理论上在您的数据中不会触发)
        return 1.0
    
    subjects = list(probs.keys())
    rs_value = 0.0
    for i in range(len(subjects)):
        for j in range(len(subjects)):
            rs_value += get_distance(subjects[i], subjects[j]) * probs[subjects[i]] * probs[subjects[j]]
    return round(rs_value, 4)

# ==========================================
# 国家份额计算模块
# ==========================================
def get_country_metrics(c1_text, country_mapping):
    if not c1_text:
        return "", "{}"
    
    full_address_text = c1_text.lower()
    found_countries = set()
    for name_variant, standard_name in country_mapping.items():
        if name_variant in full_address_text:
            found_countries.add(standard_name)
    
    if not found_countries:
        return "", "{}"
    
    sorted_countries = sorted(list(found_countries))
    countries_str = "; ".join(sorted_countries)
    
    share = 1.0 / len(found_countries)
    country_shares = {country: round(share, 4) for country in sorted_countries}
    
    return countries_str, json.dumps(country_shares, ensure_ascii=False)

def calculate_additional_metrics(csv_path, mapping_path, output_path):
    # 1. 加载映射表
    with open(mapping_path, 'r', encoding='utf-8') as f:
        country_mapping = json.load(f)

    # 2. 读取并处理数据
    rows = []
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        
        # 确保新字段在表头中
        new_fields = ["countries", "country_shares", "RS_index"]
        for field in new_fields:
            if field not in fieldnames:
                fieldnames.append(field)

        for row in tqdm(reader, desc="Calculating metrics"):
            # A. 计算国家
            c1_field = row.get("C1", "")
            countries, shares = get_country_metrics(c1_field, country_mapping)
            row["countries"] = countries
            row["country_shares"] = shares
            
            # B. 计算 RS 指数 (使用更细致的 WC 字段)
            wc_field = row.get("WC", "")
            row["RS_index"] = calculate_rs_index(wc_field)
            
            rows.append(row)

    # 3. 写入结果
    with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

if __name__ == "__main__":
    project_root = Path(__file__).parent
    input_csv = project_root / "WoS_Core_Enriched.csv"
    mapping_file = project_root / "country_mapping.json"
    output_csv = project_root / "WoS_Core_Enriched.csv" # 直接更新原文件
    
    print(f"开始计算额外指标并更新 {input_csv.name}...")
    calculate_additional_metrics(input_csv, mapping_file, output_csv)
    print(f"处理完成！结果已更新至: {output_csv}")
