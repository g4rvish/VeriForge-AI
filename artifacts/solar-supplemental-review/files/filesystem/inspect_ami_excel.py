import openpyxl
import pandas as pd

wb = openpyxl.load_workbook("/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx", data_only=True)
print("Sheet names:", wb.sheetnames)

for name in wb.sheetnames:
    sheet = wb[name]
    print(f"\n--- Sheet: {name} ---")
    for r in range(1, 15):
        row_vals = [sheet.cell(r, c).value for c in range(1, sheet.max_column + 1)]
        if any(row_vals):
            print(f"Row {r}: {row_vals[:8]}")

df = pd.read_excel("/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx", sheet_name="AMI Interval Load", skiprows=3)
print("\nDataFrame head:")
print(df.head())
print("DataFrame tail:")
print(df.tail())
print("DataFrame info:")
print(df.info())
print("Columns:", df.columns)
