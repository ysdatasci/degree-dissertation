import json
import csv
import os
from pathlib import Path
import wosfile
from collections import Counter
import logging
import sys
from s2_service import S2Service, S2RateLimitError, S2APIError

# ==========================================
# 初始化 S2 服务 (使用您提供的 API Key)
# ==========================================
S2_API_KEY = "ccjRgcLSaF6QnKszh2TcHaQEFLwfKw89a06ebmXl"
s2 = S2Service(api_key=S2_API_KEY)

# ==========================================
# 跨学科性计算模块 (Rao-Stirling 指数)
# ==========================================
def calculate_rs_index(sc_list):
    if not sc_list: return 0.0
    if isinstance(sc_list, str): sc_list = [sc_list]
    counts = Counter(sc_list)
    total = sum(counts.values())
    probs = {k: v/total for k, v in counts.items()}
    
    def get_distance(s1, s2):
        if s1 == s2: return 0.0
        categories = {
            'CS': ['Computer Science', 'Information Systems', 'Artificial Intelligence', 'Software Engineering'],
            'ENG': ['Engineering', 'Electrical & Electronic', 'Automation & Control Systems', 'Telecommunications'],
            'MATH': ['Mathematics', 'Statistics', 'Applied Mathematics'],
            'MED': ['Medical Informatics', 'Health Care Sciences & Services', 'Neurosciences & Neurology'],
            'SOCIAL': ['Psychology', 'Social Sciences', 'Management']
        }
        def find_cat(s):
            for cat, keywords in categories.items():
                if any(kw.lower() in s.lower() for kw in keywords): return cat
            return 'OTHER'
        cat1, cat2 = find_cat(s1), find_cat(s2)
        return 0.3 if (cat1 == cat2 and cat1 != 'OTHER') else 1.0
    
    subjects = list(probs.keys())
    rs_value = 0.0
    for i in range(len(subjects)):
        for j in range(len(subjects)):
            rs_value += get_distance(subjects[i], subjects[j]) * probs[subjects[i]] * probs[subjects[j]]
    return round(rs_value, 4)

def get_country_shares(record, country_mapping):
    author_addresses = record.author_address
    if not author_addresses:
        c3_field = record.get("C3")
        if not c3_field: return {}
        author_addresses = [c3_field]
    all_address_strings = []
    if isinstance(author_addresses, dict):
        for addresses in author_addresses.values(): all_address_strings.extend(addresses)
    elif isinstance(author_addresses, list): all_address_strings = author_addresses
    full_address_text = "; ".join(all_address_strings).lower()
    found_countries = set()
    for name_variant, standard_name in country_mapping.items():
        if name_variant in full_address_text: found_countries.add(standard_name)
    if not found_countries: return {}
    share = 1.0 / len(found_countries)
    return {country: share for country in found_countries}

# ==========================================
# 全局 DI 计算核心逻辑 (基于 Semantic Scholar)
# ==========================================
def calculate_global_di_metrics(rec):
    """
    通过 S2 API 获取全局引文网络并计算 DI 指标。
    """
    doi = rec.get("DI")
    title = rec.get("TI")
    # 获取核心论文的发表年份 (PY 字段)
    try:
        core_year = int(rec.get("PY", 0))
    except (ValueError, TypeError):
        core_year = 0

    s2_id = s2.get_paper_id(doi=doi, title=title)
    if not s2_id:
        return None

    p_network = s2.get_paper_network(s2_id)
    if not p_network: return None

    # 获取所有施引文献列表 (包含年份)
    all_cit_p_list = p_network.get('citations') or []
    ref_p_list = p_network.get('references') or []
    
    # --- 核心修改：只保留核心论文发布后 5 年内的引用数据 ---
    # 范围：core_year <= citing_year <= core_year + 5
    if core_year > 0:
        cit_p_list = [
            c for c in all_cit_p_list 
            if c.get('year') and core_year <= c.get('year') <= core_year + 5
        ]
        # 如果引用文献没有年份信息，且为了保守起见，可以选择包含或排除。这里我们仅包含有明确年份且在范围内的。
    else:
        cit_p_list = all_cit_p_list

    ref_count_s2 = p_network.get('referenceCount') or len(ref_p_list)
    cit_count_total = p_network.get('citationCount') or len(all_cit_p_list)
    cit_count_filtered = len(cit_p_list)
    
    cit_p = {c['paperId'] for c in cit_p_list if c.get('paperId')}
    ref_p = {r['paperId'] for r in ref_p_list if r.get('paperId')}

    if not cit_p and cit_count_filtered == 0:
        return {"DI": 0, "ni": 0, "nj": 0, "nk": 0, "citations": 0, "references": ref_count_s2, "status": "no_citations"}

    if not ref_p and ref_count_s2 == 0:
        print(f"  [信息] 确认论文无参考文献: {title[:40]}...")
        return {"DI": 1.0, "ni": 0, "nj": len(cit_p), "nk": 0, "citations": len(cit_p), "references": 0, "status": "no_references"}
    
    # 如果列表为空但 S2 说有参考文献，这通常是 API 限制或索引问题
    if not ref_p and ref_count_s2 > 0:
        print(f"  [跳过] 无法获取参考文献详情，DI 计算不准确: {title[:40]}...")
        return None

    # 同理，如果账面有引用但抓不到任何详情，说明数据抓取不完整，应跳过
    if not all_cit_p_list and cit_count_total > 0:
        print(f"  [跳过] 无法获取施引文献详情，DI 计算不准确: {title[:40]}...")
        return None

    # 3. 批量获取所有参考文献的施引文献 (大幅优化速度)
    all_citers_of_refs = set()
    ref_details = s2.get_papers_batch(list(ref_p))
    for detail in ref_details:
        if detail:
            r_cit_list = detail.get('citations') or []
            # 这里是计算 ni, nj, nk 的关键：
            # 根据 Wu et al. (2019) 的定义：
            # ni 是只引用核心论文 (Disruption)
            # nj 是既引用核心论文又引用其参考文献 (Consolidation)
            # nk 是只引用其参考文献而不引核心论文 (Context)
            if core_year > 0:
                citers = {
                    c['paperId'] for c in r_cit_list 
                    if c.get('paperId') and c.get('year') and core_year <= c.get('year') <= core_year + 5
                }
            else:
                citers = {c['paperId'] for c in r_cit_list if c.get('paperId')}
            all_citers_of_refs.update(citers)

    # 按照 Wu (2019) 规范进行变量分配
    # ni: Disruption (cit_p 中没有出现在 all_citers_of_refs 中的)
    ni = len(cit_p - all_citers_of_refs)
    # nj: Consolidation (cit_p 与 all_citers_of_refs 的交集)
    nj = len(cit_p.intersection(all_citers_of_refs))
    # nk: Context (all_citers_of_refs 中没有出现在 cit_p 中的)
    nk = len(all_citers_of_refs - cit_p)

    denominator = ni + nj + nk
    di = (ni - nj) / denominator if denominator > 0 else 0

    return {
        "DI": round(di, 6),
        "ni": ni,
        "nj": nj,
        "nk": nk,
        "citations": len(cit_p),
        "references": len(ref_p),
        "status": "calculated"
    }

def calculate_di():
    # 使用脚本所在目录作为项目根目录
    project_root = Path(__file__).parent
    data_dir = project_root / "original_data"
    output_dir = project_root / "processed_data"
    mapping_file = project_root / "country_mapping.json"
    output_dir.mkdir(exist_ok=True)

    with open(mapping_file, "r", encoding="utf-8") as f:
        country_mapping = json.load(f)

    all_files = list(data_dir.glob("*.txt"))
    # 按文件名数字顺序排序 (1.txt, 2.txt...)
    all_files.sort(key=lambda x: int(x.stem) if x.stem.isdigit() else 999)
    print(f"找到 {len(all_files)} 个文件，准备开始全局网络计算...")

    csv_headers = ["record_id", "TI", "AU", "PY", "SO", "C1", "SC", "DE", "DI", "DI_status", "RS_index", "ni", "nj", "nk", "citation_count", "reference_count", "country_shares"]

    for file_path in all_files:
        output_file_csv = output_dir / f"{file_path.stem}_processed.csv"
        
        # 记录该文件中已处理过的论文 record_id
        processed_rids = set()
        file_exists = output_file_csv.exists()
        
        if file_exists:
            with open(output_file_csv, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    processed_rids.add(row["record_id"])
            print(f"文件 {file_path.name} 已存在，已处理 {len(processed_rids)} 条记录，准备续传...")
        else:
            # 创建新文件并写入表头
            with open(output_file_csv, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=csv_headers)
                writer.writeheader()

        print(f"正在处理文件: {file_path.name} ...")
        
        for rec in wosfile.records_from(str(file_path)):
            rid = rec.record_id
            # 修正点：行级断点续传
            if rid in processed_rids:
                continue

            # --- 核心修改：只考虑 2020 年及以前的核心文献 ---
            try:
                py = int(rec.get("PY", 0))
            except (ValueError, TypeError):
                py = 0
            
            if py > 2020:
                # print(f"  [跳过] 论文年份为 {py} (> 2020): {rec.get('TI')[:50]}...")
                continue

            try:
                res = calculate_global_di_metrics(rec)
                
                if not res:
                    print(f"  [跳过] 无法在 S2 中找到论文: {rec.get('TI')[:50]}...")
                    continue

                country_shares = get_country_shares(rec, country_mapping)
                rs_index = calculate_rs_index(rec.get("SC", []))

                record_info = {
                    "record_id": rid,
                    "TI": rec.get("TI", ""),
                    "AU": rec.get("AU", []),
                    "PY": rec.get("PY", ""),
                    "SO": rec.get("SO", ""),
                    "C1": rec.get("C1", ""),
                    "SC": rec.get("SC", []),
                    "DE": rec.get("DE", []),
                    "DI": res["DI"],
                    "DI_status": res["status"],
                    "RS_index": rs_index,
                    "ni": res["ni"],
                    "nj": res["nj"],
                    "nk": res["nk"],
                    "citation_count": res["citations"],
                    "reference_count": res["references"],
                    "country_shares": json.dumps(country_shares) if country_shares else "{}"
                }
                
                # 立即追加写入 CSV
                with open(output_file_csv, "a", newline="", encoding="utf-8-sig") as f:
                    writer = csv.DictWriter(f, fieldnames=csv_headers)
                    writer.writerow(record_info)
                    
                print(f"  [成功] DI: {res['DI']} | Citations: {res['citations']} | Paper: {rec.get('TI')[:40]}...")
            
            except S2RateLimitError as e:
                print(f"\n[错误] 触发 API 频率限制，已达到最大重试次数: {e}")
                print("请等待一段时间后再次运行脚本。程序已自动保存进度，下次运行将接续处理。")
                sys.exit(1)
            except S2APIError as e:
                print(f"\n[错误] S2 API 发生严重故障: {e}")
                print("程序已暂停，请检查网络连接或 API 状态后重试。")
                sys.exit(1)
            except Exception as e:
                print(f"\n[意外错误] 处理论文时出错: {e}")
                # 对于其他意外错误，我们可以选择跳过或停止。为了保证准确性，建议记录后停止。
                logging.exception("意外错误详情:")
                sys.exit(1)

    print(f"所有文件处理完成！")

if __name__ == "__main__":
    calculate_di()
