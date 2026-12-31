import pandas as pd
import openpyxl
import os

# Load AMI data from ALN-214_AMI_Interval_Load_Export.xlsx
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx', skiprows=3)
df.columns = ['Timestamp', 'Feeder_Load_kW']
df['Timestamp'] = pd.to_datetime(df['Timestamp'])
df = df.dropna(subset=['Timestamp', 'Feeder_Load_kW'])

print(f"Total rows in AMI data: {len(df)}")
print(f"Date range: {df['Timestamp'].min()} to {df['Timestamp'].max()}")

# Filter for daytime window 10:00 to 16:00 (inclusive of 10:00:00 up to 16:00:00 or 15:45:00? Let's check hours)
# SRP-3 Rev 3 §4: "whose start time falls within 10:00–16:00 local clock time on the feeder"
# Let's check what times exist in the dataset: hours 0 to 23, minutes 0, 15, 30, 45.
# If start time falls within 10:00 to 16:00, does that mean hour >= 10 and hour <= 16? Or hour >= 10 and hour < 16? Or hour == 10 to 16?
# Let's inspect unique hours and minutes in the dataset.
df['Hour'] = df['Timestamp'].dt.hour
df['Minute'] = df['Timestamp'].dt.minute
print("Unique hours:", sorted(df['Hour'].unique()))

# Let's filter hours between 10 and 16 inclusive (10:00 to 16:00)
mask_inclusive = (df['Hour'] >= 10) & (df['Hour'] <= 16)
df_daytime_inc = df[mask_inclusive]
print(f"Count in 10:00-16:00 inclusive (hours 10..16): {len(df_daytime_inc)}")
print(f"Min load (kW) in 10:00-16:00 inclusive: {df_daytime_inc['Feeder_Load_kW'].min()}")
print(f"Min load row(s):\n", df_daytime_inc[df_daytime_inc['Feeder_Load_kW'] == df_daytime_inc['Feeder_Load_kW'].min()])

# What if 16:00 is exclusive (hour < 16)?
mask_exclusive = (df['Hour'] >= 10) & (df['Hour'] < 16)
df_daytime_exc = df[mask_exclusive]
print(f"Min load (kW) in 10:00-16:00 exclusive (hours 10..15): {df_daytime_exc['Feeder_Load_kW'].min()}")

# What if 10:00 to 16:00 includes 16:00:00 exactly? Let's check if there are 16:00 timestamps and what their load values are.
print("Rows at hour 16:", df[df['Hour'] == 16][['Timestamp', 'Feeder_Load_kW']].head(10))

# Also check absolute minimum across all hours
print(f"Absolute minimum load across all hours (kW): {df['Feeder_Load_kW'].min()}")
print(f"Absolute min row(s):\n", df[df['Feeder_Load_kW'] == df['Feeder_Load_kW'].min()])

# Let's check other screening and queue files for any notes on ALN-214 or Bramwick Commons
for folder, files in [
    ('/filesystem/Screening', os.listdir('/filesystem/Screening')),
    ('/filesystem/Queue', os.listdir('/filesystem/Queue')),
    ('/filesystem/Correspondence', os.listdir('/filesystem/Correspondence')),
]:
    print(f"\nFolder {folder}: {files}")
