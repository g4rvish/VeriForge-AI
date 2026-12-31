import pandas as pd
df = pd.read_excel('Correspondence/DSR_Ph3_Resubmittal_Tracker.xlsx', sheet_name='Comment Response Log')
pd.set_option('display.max_colwidth', None)
print(df.iloc[14])
