import pandas as pd
tracker = pd.ExcelFile('Reports-Studies/DSR_Irrigation_Demand_Worksheet.xlsx')
for sheet in tracker.sheet_names:
    print(f"Sheet: {sheet}")
    df = pd.read_excel('Reports-Studies/DSR_Irrigation_Demand_Worksheet.xlsx', sheet_name=sheet)
    print(df)
    print("\n")
