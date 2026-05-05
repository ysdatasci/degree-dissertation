import json
import csv
from pathlib import Path

"""
此脚本用于汇总所有处理后的 JSON 文件，
并生成一个包含所有记录的 汇总.json 文件，
以及一个包含所有记录的 汇总.csv 文件。
汇总后的数据将按照 DI (颠覆性指数) 由大到小进行全局排序。
"""

def summarize_all_data():
    """
    核心汇总函数：
    1. 扫描 processed_data 目录下所有经过处理的单文件 JSON 结果。
    2. 将所有论文记录提取并整合到一个全局列表中。
    3. 执行基于 DI 指数的降序排列。
    4. 导出全局汇总的 JSON 和 CSV 文件。
    """
    # 路径配置：读取处理后的数据目录
    processed_dir = Path(r"d:\pycharm\PyCharm 2025.3\PycharmProjects\wosfile\processed_data")
    output_dir = Path(r"d:\pycharm\PyCharm 2025.3\PycharmProjects\wosfile\processed_data")
    
    all_summarized_data = [] # 用于存储所有论文记录的全局列表
    
    # ------------------------------------------
    # 第一阶段：查找并加载所有已处理的 CSV 文件
    # ------------------------------------------
    # 匹配模式：文件名以 _processed.csv 结尾
    csv_files = list(processed_dir.glob("*_processed.csv"))
    
    if not csv_files:
        print("未找到任何已处理的 CSV 文件。请确保已运行 process_di.py。")
        return

    print(f"正在汇总 {len(csv_files)} 个文件的处理数据...")
    
    for csv_file in csv_files:
        # 安全检查：跳过脚本自身可能生成的汇总文件，防止循环包含
        if csv_file.name == "汇总.csv":
            continue
            
        # 读取单文件中的 CSV 数据并合并到全局列表
        with open(csv_file, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # DI 值需要从字符串转换为浮点数
                row['DI'] = float(row.get('DI', 0))
                all_summarized_data.append(row)
    
    # ------------------------------------------
    # 第二阶段：全局排序逻辑
    # ------------------------------------------
    # 按照 DI (Disruption Index) 指数由大到小排序。
    # DI 为 1 代表最具颠覆性，-1 代表最具巩固性。
    all_summarized_data.sort(key=lambda x: x.get("DI", 0), reverse=True)
    
    # ------------------------------------------
    # 第三阶段：导出汇总结果
    # ------------------------------------------
    
    # 1. 保存为全局汇总 JSON 文件 (保留数据原始类型，如列表、字典)
    output_json = output_dir / "汇总.json"
    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(all_summarized_data, f, ensure_ascii=False, indent=2)
    
    # 2. 保存为全局汇总 CSV 文件 (便于 Excel 筛选、排序和统计分析)
    output_csv = output_dir / "汇总.csv"
    if all_summarized_data:
        # 获取第一条记录的所有键作为 CSV 的表头 (Header)
        keys = all_summarized_data[0].keys()
        # 使用 utf-8-sig 编码以确保 Excel 打开时不出现中文乱码
        with open(output_csv, "w", newline="", encoding="utf-8-sig") as f:
            dict_writer = csv.DictWriter(f, fieldnames=keys)
            dict_writer.writeheader() # 写入表头
            dict_writer.writerows(all_summarized_data) # 写入所有行数据
            
    print(f"汇总完成！共计汇总 {len(all_summarized_data)} 条论文记录。")
    print(f"汇总结果已保存至: {output_dir}")

if __name__ == "__main__":
    summarize_all_data()
