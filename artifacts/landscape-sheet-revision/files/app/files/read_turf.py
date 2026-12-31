import pandas as pd
tracker = pd.ExcelFile('Design-Drafting/Landscape/DSR_Ph3_Turf_Planting_Tabulation.xlsx')
for sheet in tracker.sheet_names:
    print(f"Sheet: {sheet}")
    df = pd.read_excel('Design-Drafting/Landscape/DSR_Ph3_Turf_Planting_Tabulation.xlsx', sheet_name=sheet)
    print(df)
    print("\n")
