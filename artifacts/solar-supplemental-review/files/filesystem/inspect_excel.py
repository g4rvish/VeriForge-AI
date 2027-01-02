import pandas as pd
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx', header=3)
print(df.head())
print(df.columns)
