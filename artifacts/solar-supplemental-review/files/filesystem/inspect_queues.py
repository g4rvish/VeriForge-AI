import pandas as pd

for path in ['/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx', '/filesystem/Queue/2025-07-14_On_Hold_Queue_Report.xlsx']:
    print(f"\n================ {path} ================")
    xl = pd.ExcelFile(path)
    for sheet in xl.sheet_names:
        print(f"--- Sheet: {sheet} ---")
        df = pd.read_excel(path, sheet_name=sheet)
        print(df.head(10))
        for col in df.columns:
            m = df[df[col].astype(str).str.contains('Bramwick|ALN-214', case=False, na=False)]
            if not m.empty:
                print(f"MATCH found in sheet {sheet}, col {col}:")
                print(m)
