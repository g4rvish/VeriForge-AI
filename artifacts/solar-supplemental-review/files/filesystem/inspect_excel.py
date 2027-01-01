import pandas as pd
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx', header=None)
print(df.head(10))
