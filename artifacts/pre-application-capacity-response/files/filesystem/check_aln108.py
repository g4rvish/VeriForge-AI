import pandas as pd
# Read Excel file
df = pd.read_excel('/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx', sheet_name=1)
# Filter for Feeder ALN-108
aln108 = df[df['Feeder'] == 'ALN-108']
print(aln108[['Project ID', 'Capacity', 'Feeder']])
