import pandas as pd
from datetime import time

# Load the Excel file
# The header is at row 3
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx', header=3)

# The timestamps are already in the "Timestamp" column, but I need to ensure they are datetime objects
df['Timestamp'] = pd.to_datetime(df['Timestamp'])

# Filter for 10:00 to 16:00
# The daytime-window is 10:00-16:00. 16:00 is probably not included, or is it?
# Let's assume [10:00, 16:00)
mask = (df['Timestamp'].dt.time >= time(10, 0)) & (df['Timestamp'].dt.time < time(16, 0))
daytime_df = df[mask]

# Find the minimum
min_load = daytime_df['Feeder Load (kW)'].min()
print(f"Minimum load in daytime window: {min_load} kW")
