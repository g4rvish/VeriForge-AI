
import pandas as pd

# Check active queue
df_queue = pd.read_excel('/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx', sheet_name='Active Queue')
aln_214_queue = df_queue[df_queue['Feeder'] == 'ALN-214']
print("Queue entries for ALN-214:")
print(aln_214_queue[['Project ID', 'Site', 'Capacity', 'Status']])

# Check existing DERs
df_existing = pd.read_excel('/filesystem/Screening/Existing_DER_Register_Extract.xlsx', sheet_name='Register')
# Need to check if there is a Feeder column.
print("\nExisting DER columns:")
print(df_existing.columns)
# Wait, I might need to inspect the data again, maybe it's in a different column?
print(df_existing.head())
