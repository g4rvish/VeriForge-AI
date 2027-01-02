import pandas as pd

# Load the file, specifying the header row as 3
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx', header=3)

# Filter out any potential rows that might not be data
df = df.dropna(subset=['Timestamp', 'Feeder Load (kW)'])

# Convert Timestamp to datetime
df['Timestamp'] = pd.to_datetime(df['Timestamp'])

# Filter by time range 10:00 to 16:00
df_filtered = df[(df['Timestamp'].dt.time >= pd.to_datetime('10:00:00').time()) &
                 (df['Timestamp'].dt.time <= pd.to_datetime('16:00:00').time())]

# Calculate the minimum
min_load = df_filtered['Feeder Load (kW)'].min()
print(f"Minimum Load: {min_load} kW")
