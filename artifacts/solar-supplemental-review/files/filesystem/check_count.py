
import pandas as pd
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx', header=3)
df['Timestamp'] = pd.to_datetime(df['Timestamp'])
df_day = df[(df['Timestamp'].dt.hour >= 10) & (df['Timestamp'].dt.hour < 16)]
print(f"Count of daytime intervals: {len(df_day)}")
print(f"Start date: {df['Timestamp'].min()}")
print(f"End date: {df['Timestamp'].max()}")
