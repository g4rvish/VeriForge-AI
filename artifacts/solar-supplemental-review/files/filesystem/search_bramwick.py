import pandas as pd
import openpyxl
import os

def search_excel(path):
    xl = pd.ExcelFile(path)
    for sheet in xl.sheet_names:
        df = xl.parse(sheet)
        for col in df.columns:
            m = df[df[col].astype(str).str.contains('Bramwick|ALN-214', case=False, na=False)]
            if not m.empty:
                print(f"Found in {path} -> {sheet} -> col {col}:")
                print(m)

for root, dirs, files in os.walk('/filesystem'):
    for file in files:
        if file.endswith('.xlsx'):
            fpath = os.path.join(root, file)
            try:
                search_excel(fpath)
            except Exception as e:
                pass
