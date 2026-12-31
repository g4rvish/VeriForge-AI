import pandas as pd
tracker = pd.ExcelFile('Reports-Studies/DSR_Ph3_Water_Budget.xlsx')
for sheet in tracker.sheet_names:
    print(f"Sheet: {sheet}")
    df = pd.read_excel('Reports-Studies/DSR_Ph3_Water_Budget.xlsx', sheet_name=sheet)
    print(df.head(10))
    print("\n")
