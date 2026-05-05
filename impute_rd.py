
import pandas as pd
from sklearn.experimental import enable_iterative_imputer
from sklearn.impute import IterativeImputer
from sklearn.linear_model import BayesianRidge
import numpy as np

def impute_panel_data(input_path, output_path):
    """
    对面板数据中的多个缺失字段进行多重插补。
    """
    print(f"正在从 {input_path} 读取数据...")
    try:
        # 增加编码兼容逻辑
        try:
            df = pd.read_csv(input_path, encoding='utf-8-sig')
        except UnicodeDecodeError:
            df = pd.read_csv(input_path, encoding='gbk')
    except FileNotFoundError:
        print(f"错误: 文件未找到 {input_path}")
        return

    # 定义需要插补的原始列
    target_cols = ['GDP_RAW', 'Patent_RAW', 'RL_RAW', 'RQ_RAW', 'RD_RAW']
    
    # 确保基础列存在 (兼容中英文表头)
    col_mapping = {'country': '国家', 'year': '年份'}
    for eng, chn in col_mapping.items():
        if eng in df.columns:
            df.rename(columns={eng: chn}, inplace=True)
            
    required_base = ['国家', '年份']
    if not all(col in df.columns for col in required_base):
        print(f"错误: CSV 文件必须包含国家和年份列。当前列: {df.columns.tolist()}")
        return

    print("数据读取成功，开始准备插补...")

    # ==========================================
    # 2. 特征工程：添加 developed 标识与数值化
    # ==========================================
    developed_countries = [
        'United States', 'United Kingdom', 'Germany', 'France', 'Japan', 'Canada', 'Italy',
        'Australia', 'New Zealand', 'South Korea', 'Singapore', 'Israel',
        'Sweden', 'Norway', 'Denmark', 'Finland', 'Iceland',
        'Netherlands', 'Switzerland', 'Belgium', 'Austria', 'Ireland', 'Luxembourg', 'Monaco', 'Liechtenstein',
        'Spain', 'Portugal', 'Greece', 'Cyprus', 'Malta', 'San Marino', 'Andorra',
        'Czech Republic', 'Slovakia', 'Slovenia', 'Estonia', 'Latvia', 'Lithuania', 'Poland', 'Hungary', 'Croatia'
    ]
    
    df['developed'] = df['国家'].apply(lambda x: 1 if x in developed_countries else 0)

    # 准备插补列：创建副本列并确保为数值型
    imp_cols = []
    for col in target_cols:
        if col in df.columns:
            new_col = col.replace('_RAW', '_imp')
            df[new_col] = pd.to_numeric(df[col], errors='coerce')
            imp_cols.append(new_col)
        else:
            print(f"警告: 跳过缺失列 {col}")

    # 创建独热编码 (One-Hot Encoding)
    country_dummies = pd.get_dummies(df['国家'], prefix='country', drop_first=True)
    
    # 准备插补数据集：仅包含年份、developed、国家独热编码以及待插补列
    # 为了避免内生性，不包含 paper, DI, team, RS 等科研指标
    base_features = df[['年份', 'developed']]
    impute_df = pd.concat([base_features, df[imp_cols], country_dummies], axis=1)

    # ==========================================
    # 3. 执行多重插补 (MICE)
    # ==========================================
    print(f"正在对 {imp_cols} 执行多重插补...")
    
    imputer = IterativeImputer(
        estimator=BayesianRidge(),
        max_iter=10,
        random_state=42,
        imputation_order='ascending'
    )

    imputed_data = imputer.fit_transform(impute_df)

    # ==========================================
    # 4. 数据回填与导出
    # ==========================================
    # 找到插补列在矩阵中的索引并回填
    for col in imp_cols:
        col_idx = impute_df.columns.get_loc(col)
        df[col] = imputed_data[:, col_idx]
        
        # 经济数据通常非负 (GDP, Patent, RD 等)
        if col in ['GDP_imp', 'Patent_imp', 'RD_imp']:
            df[col] = df[col].clip(lower=0)

    df.to_csv(output_path, index=False, encoding='utf-8-sig')
    
    print(f"插补完成！结果已保存至: {output_path}")
    for col in imp_cols:
        raw_col = col.replace('_imp', '_RAW')
        print(f"{col} 插补前缺失: {df[raw_col].isnull().sum()} -> 插补后缺失: {df[col].isnull().sum()}")


if __name__ == "__main__":
    # 更新路径为桌面上的新文件
    input_file = r'C:\Users\黄彦松\Desktop\表3_国家年份面板数据1.csv'
    output_file = r'C:\Users\黄彦松\Desktop\表3_国家年份面板数据1_imputed.csv'
    
    impute_panel_data(input_file, output_file)
