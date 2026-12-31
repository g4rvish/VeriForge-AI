import pandas as pd

df = pd.read_excel("/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx", sheet_name="AMI Interval Load", skiprows=3)

abs_min = df.loc[df['Feeder Load (kW)'].idxmin()]
print(f"Absolute Minimum Load:")
print(abs_min)

print("\nMin load by hour:")
for h in range(24):
    h_df = df[df['Timestamp'].dt.hour == h]
    if not h_df.empty:
        min_row = h_df.loc[h_df['Feeder Load (kW)'].idxmin()]
        print(f"Hour {h:02d}: Min {min_row['Feeder Load (kW)']} kW at {min_row['Timestamp']}")

dt_window = df[(df['Timestamp'].dt.hour >= 10) & (df['Timestamp'].dt.hour < 16)]
dt_min = dt_window.loc[dt_window['Feeder Load (kW)'].idxmin()]
print(f"\nDaytime window (10:00 to 15:45 start times, i.e. 10:00-16:00 window) minimum load:")
print(dt_min)

dt_window_inc = df[(df['Timestamp'].dt.hour >= 10) & (df['Timestamp'].dt.hour <= 16)]
print(f"Daytime min (10:00 to 16:00 inclusive): {dt_window_inc['Feeder Load (kW)'].min()} kW at {dt_window_inc.loc[dt_window_inc['Feeder Load (kW)'].idxmin()]['Timestamp']}")
