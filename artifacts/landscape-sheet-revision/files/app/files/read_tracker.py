import pandas as pd
tracker = pd.ExcelFile('Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx')
df = pd.read_excel('Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx', sheet_name='Comment Response Log')
# Print the whole row for item 14 (which is index 14 in the log)
print(df.iloc[14])
