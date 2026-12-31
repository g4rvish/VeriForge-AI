import pandas as pd

for path in ['/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx', '/filesystem/Queue/2025-07-14_On_Hold_Queue_Report.xlsx']:
    print(f"\n--- {path} ---")
    xl = pd.ExcelFile(path)
    for sheet in xl.sheet_names:
        df = xl.parse(sheet)
        for col in df.columns:
            m = df[df[col].astype(str).str.contains('Bramwick|ALN-214', case=False, na=False)]
            if not m.empty:
                print(f"Sheet {sheet}, col {col}:")
                print(m)
