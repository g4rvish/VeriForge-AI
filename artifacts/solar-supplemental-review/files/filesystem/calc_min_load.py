import pandas as pd

# Load Load Export, skip first 2 rows
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx', header=2)
print(df.head())

# Filter for 10:00 - 16:00
df['Timestamp'] = pd.to_datetime(df['Timestamp'])
# Assuming time is in the 'Timestamp' column. Let's make sure.
# Wait, the previous output showed:
# 3 2024-07-01 00:00:00 6624
# 2  Timestamp Feeder Load (kW)
# Yes, it looks like header=2 works.

# Filter 10:00 - 16:00
# How to get the time component?
df['Time'] = df['Timestamp'].dt.time
import datetime
start_time = datetime.time(10, 0, 0)
end_time = datetime.time(16, 0, 0)
mask = (df['Time'] >= start_time) & (df['Time'] <= end_time)
min_load = df.loc[mask, 'Feeder Load (kW)'].min()
print(f"Minimum load between 10:00 and 16:00: {min_load} kW")
