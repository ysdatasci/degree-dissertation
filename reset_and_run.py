
import sqlite3
import os
from pathlib import Path

db_path = 's2_cache.db'
if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    # 彻底清理详情缓存，保留 mapping 缓存（节省 ID 查询时间）
    conn.execute('DELETE FROM paper_details')
    conn.commit()
    conn.close()
    print("S2 paper details cache cleared.")
else:
    print("No cache database found.")

# 同时清理 processed_data，确保从头开始生成正确的数据
processed_dir = Path('processed_data')
if processed_dir.exists():
    for f in processed_dir.glob('*.csv'):
        os.remove(f)
    print("Old processed files cleared.")

print("Starting process_di.py...")
os.system('python process_di.py')
