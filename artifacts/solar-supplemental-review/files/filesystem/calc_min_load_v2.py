import pandas as pd
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx', skiprows=3, names=['Timestamp', 'Load_kW'])
print(df.head())
df['Timestamp'] = pd.to_datetime(df['Timestamp'])
df['Time'] = df['Timestamp'].dt.time
import datetime
start_time = datetime.time(10, 0, 0)
end_time = datetime.time(16, 0, 0)
mask = (df['Time'] >= start_time) & (df['Time'] <= end_time)
min_load = df.loc[mask, 'Load_kW'].min()
print(f"Minimum load between 10:00 and 16:00: {min_load} kW")
