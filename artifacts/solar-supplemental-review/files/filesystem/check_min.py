
import pandas as pd
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx', header=3)
df['Timestamp'] = pd.to_datetime(df['Timestamp'])
print(f"Overall min: {df['Feeder Load (kW)'].min()}")
df_day = df[(df['Timestamp'].dt.hour >= 10) & (df['Timestamp'].dt.hour < 16)]
print(f"Daytime min: {df_day['Feeder Load (kW)'].min()}")
# Let's inspect some of the values
print(df_day.sort_values('Feeder Load (kW)').head())
