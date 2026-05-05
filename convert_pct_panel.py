import sys
from pathlib import Path
import pandas as pd


def convert_to_panel(input_path: Path, output_path: Path) -> None:
    if not input_path.exists():
        print(f"错误: 找不到输入文件 {input_path}")
        return

    print(f"正在读取源数据: {input_path}")
    try:
        df = pd.read_csv(input_path, encoding="utf-8-sig", dtype=str)
    except UnicodeDecodeError:
        df = pd.read_csv(input_path, encoding="gbk", dtype=str)
    df.columns = [str(c).strip() for c in df.columns]

    required_cols = ["来源地", "来源地(代码)"]
    if not all(col in df.columns for col in required_cols):
        print(f"错误: CSV 必须包含列: {required_cols}")
        return

    year_cols = [c for c in df.columns if c.isdigit() and len(c) == 4]
    if not year_cols:
        print("错误: 未检测到年份列（形如 1995、1996 ... 的列名）")
        return

    panel = df.melt(
        id_vars=required_cols,
        value_vars=year_cols,
        var_name="年份",
        value_name="值",
    )

    panel = panel.rename(columns={"来源地": "国家"})
    panel = panel[["国家", "来源地(代码)", "年份", "值"]]
    panel = panel.sort_values(by=["国家", "年份"], kind="mergesort").reset_index(drop=True)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    panel.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"转换完成，已输出面板数据: {output_path}")


def main() -> None:
    default_input = Path(r"C:\Users\黄彦松\Desktop\pct.csv")
    default_output = Path(r"C:\Users\黄彦松\Desktop\pct_panel.csv")

    in_path = Path(sys.argv[1]) if len(sys.argv) >= 2 else default_input
    out_path = Path(sys.argv[2]) if len(sys.argv) >= 3 else default_output

    convert_to_panel(in_path, out_path)


if __name__ == "__main__":
    main()
