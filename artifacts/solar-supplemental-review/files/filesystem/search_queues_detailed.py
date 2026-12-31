import pandas as pd

for path in ['/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx', '/filesystem/Queue/2025-07-14_On_Hold_Queue_Report.xlsx']:
    xl = pd.ExcelFile(path)
    for sheet in xl.sheet_names:
        df = pd.read_excel(path, sheet_name=sheet)
        for r_idx, row in df.iterrows():
            row_str = " ".join([str(val) for val in row.values])
            if 'bramwick' in row_str.lower() or 'aln-214' in row_str.lower():
                print(f"Found in {path} -> {sheet} -> row {r_idx}: {row_str}")

print("Search complete.")
