import csv
import wosfile
from pathlib import Path
from tqdm import tqdm

def enrich_core_csv(original_data_dir, core_csv_path, output_csv_path):
    """
    使用原始 WoS 数据丰富核心文献 CSV 文件。
    """
    # 1. 从原始数据构建一个完整的记录索引
    print("第一步：正在从原始数据构建记录索引...")
    wos_records_map = {}
    data_path = Path(original_data_dir)
    all_files = list(data_path.glob("*.txt"))

    for file_path in tqdm(all_files, desc="Processing WoS files"):
        try:
            for rec in wosfile.records_from(str(file_path)):
                record_id = rec.get('UT')
                if record_id:
                    wos_records_map[record_id] = rec
        except Exception as e:
            print(f"  处理文件 {file_path.name} 时出错: {e}")
    
    print(f"索引构建完成，共加载 {len(wos_records_map)} 条完整记录。\n")

    # 2. 读取核心文献CSV，并进行丰富
    print("第二步：正在丰富核心文献数据...")
    
    # 定义需要补充的字段及其默认值
    fields_to_add = {
        'AU': [], 'C1': '', 'RP': '', 'DE': [], 'ID': [], 
        'AB': '', 'SC': [], 'WC': [], 'Z9': 0, 'NR': 0
    }

    enriched_rows = []
    missing_count = 0
    total_core_records = 0

    with open(core_csv_path, 'r', encoding='latin-1') as f_in:
        reader = csv.DictReader(f_in)
        # 假设核心CSV中包含一个能与WoS UT匹配的列，我们尝试 'record_id' 或 'UT'
        id_key = 'record_id' if 'record_id' in reader.fieldnames else 'UT'
        if id_key not in reader.fieldnames:
            print(f"错误: 核心文献CSV中未找到 'record_id' 或 'UT' 列用于匹配。")
            return

        original_headers = reader.fieldnames
        new_headers = original_headers + list(fields_to_add.keys())

        for row in tqdm(reader, desc="Enriching core records"):
            total_core_records += 1
            record_id_to_match = row.get(id_key)
            
            full_record = wos_records_map.get(record_id_to_match)
            
            if full_record:
                for field, default_value in fields_to_add.items():
                    value = full_record.get(field, default_value)
                    # 将列表转换为分号分隔的字符串
                    if isinstance(value, list):
                        row[field] = "; ".join(value)
                    else:
                        row[field] = value
            else:
                missing_count += 1
                for field in fields_to_add:
                    row[field] = '' # 如果找不到匹配，则补充空值
            
            enriched_rows.append(row)

    # 3. 写入新的CSV文件
    print("\n第三步：正在写入最终的丰富版CSV文件...")
    with open(output_csv_path, 'w', newline='', encoding='utf-8-sig') as f_out:
        writer = csv.DictWriter(f_out, fieldnames=new_headers)
        writer.writeheader()
        writer.writerows(enriched_rows)

    print("\n处理完成！")
    print(f"核心文献总数: {total_core_records}")
    print(f"成功补充字段的记录数: {total_core_records - missing_count}")
    if missing_count > 0:
        print(f"警告: 有 {missing_count} 条核心记录在原始数据中未找到匹配项。")
    print(f"丰富后的文件已保存至: {output_csv_path}")

if __name__ == "__main__":
    project_root = Path(__file__).parent
    original_dir = project_root / "original_data"
    core_csv = project_root / "WoS_Original_with_S2ID_corpusid_add_disruption.csv"
    output_csv = project_root / "WoS_Core_Enriched.csv"
    
    enrich_core_csv(original_dir, core_csv, output_csv)
