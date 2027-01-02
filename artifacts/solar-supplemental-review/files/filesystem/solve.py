
import pandas as pd
import openpyxl

# Load the Excel file
file_path = '/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx'

# The sheet seems to be "AMI Interval Load" at index 0.
# The data starts at row 5 (index 4 in 0-based), skipping the first 3 lines (or maybe 4).
# Header is at row 4 (index 3).
# Let's read it with pandas
df = pd.read_excel(file_path, sheet_name=0, header=3)

# Filter for the daytime window (10:00-16:00)
# Convert Timestamp to datetime
df['Timestamp'] = pd.to_datetime(df['Timestamp'])

# Filter based on time
# The condition is start time falls within 10:00-16:00.
# Let's define the window
# 10:00:00 to 16:00:00 inclusive. 
# Actually, if the start time falls within 10:00-16:00, 
# for a 15-min interval, the intervals would be:
# 10:00, 10:15, ..., 15:45 (if we consider 16:00 not included as the start time, 
# or maybe 16:00 is the end of the last interval)
# Let's re-read: "evaluated only over intervals whose start time falls within 10:00–16:00 local clock time"
# So from 10:00:00 up to and including 16:00:00.

# Actually, "within 10:00-16:00" probably means 10:00:00, 10:15:00, ..., 16:00:00.
# Let's filter df['Timestamp'].dt.hour
# The condition is start time: 10:00 <= hour < 16:00, or 10:00 <= time <= 16:00.
# Let's just check the data.

df_day = df[(df['Timestamp'].dt.hour >= 10) & (df['Timestamp'].dt.hour < 16)]

min_load = df_day['Feeder Load (kW)'].min()
print(f"Minimum daytime load: {min_load}")
print(f"Count of intervals: {len(df_day)}")
