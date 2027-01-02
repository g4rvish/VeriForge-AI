import pandas as pd

# Load Active Queue
queue_df = pd.read_excel('/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx', sheet_name='Active Queue')

# Clean Capacity column (e.g., "1.8 MW" -> 1800 kW, "610 kW" -> 610 kW)
def parse_capacity(val):
    if isinstance(val, str):
        if 'MW' in val:
            return float(val.replace(' MW', '').strip()) * 1000
        elif 'kW' in val:
            return float(val.replace(' kW', '').strip())
    return float(val)

queue_df['Capacity_kW'] = queue_df['Capacity'].apply(parse_capacity)

# Sum for ALN-214
aln214_queue = queue_df[queue_df['Feeder'] == 'ALN-214']
total_aln214_queue = aln214_queue['Capacity_kW'].sum()

print(f"ALN-214 Queued DER Capacity: {total_aln214_queue} kW")
print(aln214_queue)
