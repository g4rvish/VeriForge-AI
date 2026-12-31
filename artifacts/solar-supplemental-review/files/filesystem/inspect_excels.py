import pandas as pd
import os

files_to_check = [
    '/filesystem/Screening/Existing_DER_Register_Extract.xlsx',
    '/filesystem/Screening/Standards_Conflict_Hold_List.xlsx',
    '/filesystem/Screening/Abnormality_Hold_List.xlsx',
    '/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx',
    '/filesystem/Queue/2025-07-14_On_Hold_Queue_Report.xlsx',
]

for fpath in files_to_check:
    print(f"\n================ {fpath} ================")
    xl = pd.ExcelFile(fpath)
    print("Sheets:", xl.sheet_names)
    for sheet in xl.sheet_names:
        df = xl.parse(sheet)
        print(f"--- Sheet: {sheet} (shape: {df.shape}) ---")
        print(df.head(15))
        # Search for Bramwick or ALN-214
        for col in df.columns:
            matches = df[df[col].astype(str).str.contains('Bramwick|ALN-214', case=False, na=False)]
            if not matches.empty:
                print(f"FOUND match in {sheet}, column {col}:")
                print(matches)
