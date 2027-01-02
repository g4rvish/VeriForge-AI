import pandas as pd

# Load Load Export
df = pd.read_excel('/filesystem/Studies/ALN-214_AMI_Interval_Load_Export.xlsx')
# Find minimum load between 10:00 and 16:00
# The file likely has timestamp/load columns. Let's inspect columns first.
print(df.head())
print(df.columns)
