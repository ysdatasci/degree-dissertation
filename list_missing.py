import csv
from pathlib import Path

def list_empty_c1_records(csv_path):
    records = []
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if not row.get('C1'):
                records.append({
                    'id': row.get('record_id', row.get('UT', 'N/A')),
                    'title': row.get('TI', row.get('title', 'N/A'))
                })
    
    print(f"{'No.':<4} | {'Record ID':<15} | {'Title'}")
    print("-" * 100)
    for i, rec in enumerate(records, 1):
        print(f"{i:<4} | {rec['id']:<15} | {rec['title']}")

if __name__ == "__main__":
    csv_file = Path(r"d:\pycharm\PyCharm 2025.3\PycharmProjects\wosfile_S2\WoS_Core_Enriched.csv")
    list_empty_c1_records(csv_file)
