import pandas as pd

# Load Active Queue
queue_df = pd.read_excel('/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx', sheet_name='Active Queue')

print("Unique feeders:", queue_df['Feeder'].unique())
