import json
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from collections import Counter
import ast

# ==========================================
# 全局设置：图表显示中文字体
# ==========================================
plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False


def get_standard_subfields(wc_text):
    """
    根据 WC 字段内容，映射到用户指定的 6 个细粒度子领域。
    """
    if not wc_text or not isinstance(wc_text, str):
        return []

    # 定义 6 个核心细分学科分类
    categories = {
        'Computer Science, Artificial Intelligence': ['Artificial Intelligence'],
        'Engineering, Electrical & Electronic': ['Electrical & Electronic'],
        'Computer Science, Hardware & Architecture': ['Hardware & Architecture'],
        'Computer Science, Theory & Methods': ['Theory & Methods'],
        'Automation & Control Systems': ['Automation & Control Systems'],
        'Computer Science, Interdisciplinary Applications': ['Interdisciplinary Applications']
    }

    found = []
    # 按照分号拆分 WC 字段
    wcs = [w.strip() for w in wc_text.split(';') if w.strip()]
    for wc in wcs:
        for standard_name, keywords in categories.items():
            # 只要 WC 中包含关键词，就映射为标准名称
            if any(kw.lower() in wc.lower() for kw in keywords):
                found.append(standard_name)
                break  # 一个 WC 项只对应一个标准分类
    return found


def analyze_data():
    """
    主分析函数：从 WoS_Core_Enriched.csv 加载数据并生成分析报告。
    """
    # ------------------------------------------
    # 1. 加载数据
    # ------------------------------------------
    project_root = Path(__file__).parent
    input_csv = project_root / "WoS_Core_Enriched.csv"
    output_dir = project_root / "analyzed_data"
    output_dir.mkdir(exist_ok=True)

    if not input_csv.exists():
        print(f"错误: 找不到输入文件 {input_csv}")
        return

    print(f"正在从 {input_csv.name} 加载数据...")
    df = pd.read_csv(input_csv, encoding='utf-8-sig')

    # ------------------------------------------
    # 2. 数据清洗与特征工程
    # ------------------------------------------
    print("正在进行特征工程解析...")

    # 辅助解析函数：安全解析 JSON 字符串
    def safe_json_load(val):
        if not val or not isinstance(val, str):
            return {}
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            return {}

    # 解析国家份额字典
    df['country_shares_dict'] = df['country_shares'].apply(safe_json_load)

    # 计算团队规模：统计作者数量（AU 字段通常以分号分隔）
    df['team_size'] = df['AU'].apply(lambda x: len(str(x).split(';')) if pd.notnull(x) else 1)

    # 确保 DI 和 RS_index 是数值型
    # 注意：CSV 中的列名可能是 'Disruption' 或 'DI'，这里统一映射
    di_col = 'Disruption' if 'Disruption' in df.columns else 'DI'
    df['DI_val'] = pd.to_numeric(df[di_col], errors='coerce').fillna(0)
    
    # 将 DI 值转换为全球百分比排名 (Percentile Rank)
    # 这样 DI_val 的取值范围将变为 [0, 1]，0 代表最低颠覆性，1 代表最高
    print("正在将 DI 转换为全球百分比排名...")
    df['DI_val'] = df['DI_val'].rank(pct=True)

    df['rs_index_val'] = pd.to_numeric(df['RS_index'], errors='coerce').fillna(0)

    # 解析年份 (year 字段)
    df['year_val'] = pd.to_numeric(df['year'], errors='coerce').fillna(0).astype(int)

    # ------------------------------------------
    # 3. 第一部分：全球 AI 科研格局分析 (全样本汇总)
    # ------------------------------------------
    print("执行第一部分：全球国家份额分析 (全样本汇总)...")

    # 统计所有国家在全样本中的份额分布
    country_stats = {}
    for _, row in df.iterrows():
        shares = row['country_shares_dict']
        di_val = row['DI_val']
        for country, share in shares.items():
            if country not in country_stats:
                country_stats[country] = {'count': 0.0, 'di_sum': 0.0}
            country_stats[country]['count'] += share
            country_stats[country]['di_sum'] += di_val * share

    # 构建表 1
    table1_data = []
    total_shares = sum(c['count'] for c in country_stats.values())
    for country, stats in country_stats.items():
        table1_data.append({
            '国家/地区': country,
            '论文总量 (分数计数)': round(stats['count'], 2),
            '全球占比 (%)': round((stats['count'] / total_shares) * 100, 2) if total_shares > 0 else 0,
            '平均 DI 排名': round(stats['di_sum'] / stats['count'], 4) if stats['count'] > 0 else 0
        })

    table1 = pd.DataFrame(table1_data).sort_values(by='论文总量 (分数计数)', ascending=False).reset_index(
        drop=True)
    table1.index = table1.index + 1
    table1.to_csv(output_dir / "表1_全球AI研究国家份额分布_全样本.csv", encoding="utf-8-sig")
    print("表 1 已生成。")

    # ------------------------------------------
    # 4. 第二部分：各国内部尖端研究特征分析
    # ------------------------------------------
    print("执行第二部分：各国内部尖端研究特征分析 (各国内部 Top 10%)...")
    top_countries = table1['国家/地区'].tolist()

    table2_data = []
    for country in top_countries:
        # 提取该国所有论文
        country_df = df[df['country_shares_dict'].apply(lambda x: country in x)].copy()
        if len(country_df) < 5: continue

        # 核心逻辑：选取该国家内部排名前 10% 的论文，分析其尖端特征
        c_top_count = max(1, int(len(country_df) * 0.1))
        c_top_df = country_df.sort_values(by='DI_val', ascending=False).head(c_top_count)

        # 统计该国尖端研究的主要子领域 (使用更细致的 WC 字段)
        all_wcs = []
        for wcs in c_top_df['WC']:
            all_wcs.extend(get_standard_subfields(wcs))
        top_fields = [f"{name}({count})" for name, count in Counter(all_wcs).most_common(2)]

        table2_data.append({
            '国家': country,
            '尖端研究平均团队规模': round(c_top_df['team_size'].mean(), 2),
            '尖端研究平均 RS 指数': round(c_top_df['rs_index_val'].mean(), 4),
            '尖端研究主要子领域分布': "; ".join(top_fields)
        })

    table2 = pd.DataFrame(table2_data)
    table2.to_csv(output_dir / "表2_代表性国家尖端研究特征对比.csv", encoding="utf-8-sig")
    print("表 2 已生成。")

    # ------------------------------------------
    # 5. 第三部分：生成国家-年份面板数据 (双版本：全样本 & 各国内部 Top 10%)
    # ------------------------------------------
    print("执行第三部分：生成国家-年份面板数据 (全样本 & 各国内部 Top 10%)...")
    
    # 步骤 A: 将原始数据按“国家-年份”展开（处理分数计数）
    expanded_rows = []
    for _, row in df.iterrows():
        year = row['year_val']
        if year <= 0: continue
        shares = row['country_shares_dict']
        for country, share in shares.items():
            expanded_rows.append({
                '国家': country,
                '年份': year,
                'share': share,
                'DI_val': row['DI_val'],
                'team_size': row['team_size'],
                'rs_index_val': row['rs_index_val'],
                'WC': row.get('WC', "")
            })
    
    expanded_df = pd.DataFrame(expanded_rows)
    
    # 聚合函数：增加 DI 中位数计算
    def aggregate_stats(x):
        total_share = x['share'].sum()
        if total_share == 0:
            return pd.Series({
                '论文总量 (分数计数)': 0,
                '平均 DI 值': 0,
                '中位数 DI 值': 0,
                '平均团队规模': 0,
                '平均 RS 指数': 0,
                '主要子领域分布': ""
            })
        
        # 统计子领域
        all_fields = []
        for wc in x['WC']:
            all_fields.extend(get_standard_subfields(wc))
        top_fields_str = "; ".join([f"{name}({count})" for name, count in Counter(all_fields).most_common(2)])

        return pd.Series({
            '论文总量 (分数计数)': round(total_share, 2),
            '平均 DI 值': round((x['DI_val'] * x['share']).sum() / total_share, 4),
            '中位数 DI 值': round(x['DI_val'].median(), 4),
            '平均团队规模': round((x['team_size'] * x['share']).sum() / total_share, 2),
            '平均 RS 指数': round((x['rs_index_val'] * x['share']).sum() / total_share, 4),
            '主要子领域分布': top_fields_str
        })

    # 版本 1：全样本统计
    print("正在生成全样本国家-年份面板数据...")
    table3a = expanded_df.groupby(['国家', '年份']).apply(aggregate_stats, include_groups=False).reset_index()
    table3a.to_csv(output_dir / "表3a_国家年份面板数据_全样本.csv", encoding="utf-8-sig", index=False)
    print("表 3a 已生成。")

    # 版本 2：各国内部 Top 10% 统计
    print("正在进行分组筛选各国家每年 Top 10% 论文...")
    def get_top_10_percent_group(group):
        group = group.sort_values(by='DI_val', ascending=False)
        n = max(1, int(len(group) * 0.1))
        return group.head(n)

    top_10_panel_df = expanded_df.groupby(['国家', '年份'], group_keys=True).apply(get_top_10_percent_group, include_groups=False).reset_index(level=[0, 1])
    
    print("正在生成各国内部 Top 10% 尖端论文面板数据...")
    table3b = top_10_panel_df.groupby(['国家', '年份']).apply(aggregate_stats, include_groups=False).reset_index()
    table3b.to_csv(output_dir / "表3b_国家年份面板数据_各国内部Top10.csv", encoding="utf-8-sig", index=False)
    print("表 3b 已生成。")

    # ------------------------------------------
    # 5. 可视化分析
    # ------------------------------------------
    print("正在生成可视化图表...")

    # 图 1：全球国家 AI 论文总量份额 (全样本) 条形图
    plt.figure(figsize=(12, 6))
    sns.barplot(x='论文总量 (分数计数)', y='国家/地区', data=table1.head(15), hue='国家/地区',
                palette='viridis', legend=False)
    plt.title('全球 AI 研究国家份额分布图 (全样本)')
    plt.tight_layout()
    plt.savefig(output_dir / "1_国家分布图_全样本.png")

    # 图 2：跨学科性与颠覆性的关系 (回归分析)
    plt.figure(figsize=(8, 6))
    sns.regplot(x='rs_index_val', y='DI_val', data=df, scatter_kws={'alpha': 0.2}, line_kws={'color': 'red'})
    plt.title('跨学科程度 (RS Index) 与颠覆性 (DI) 相关性分析')
    plt.xlabel('Rao-Stirling 指数')
    plt.ylabel('颠覆性指数 (DI)')
    plt.tight_layout()
    plt.savefig(output_dir / "2_跨学科性与颠覆性相关性.png")

    # 图 3：年度趋势分析
    yearly_stats = df.groupby('year_val').agg({'DI_val': 'mean', 'rs_index_val': 'mean'}).reset_index()
    yearly_stats = yearly_stats[yearly_stats['year_val'] > 0]

    plt.figure(figsize=(10, 5))
    plt.plot(yearly_stats['year_val'], yearly_stats['DI_val'], marker='o', label='平均 DI')
    plt.plot(yearly_stats['year_val'], yearly_stats['rs_index_val'], marker='s', label='平均 RS 指数')
    plt.title('AI 研究颠覆性与跨学科性年度趋势')
    plt.xlabel('年份')
    plt.ylabel('指数值')
    plt.legend()
    plt.grid(True, linestyle='--', alpha=0.7)
    plt.tight_layout()
    plt.savefig(output_dir / "3_年度趋势分析.png")

    print(f"\n所有分析完成！结果已保存在: {output_dir}")


if __name__ == "__main__":
    analyze_data()
