import pandas as pd
import json

# Read the file
df = pd.read_excel('/filesystem/Queue/2025-07-14_Active_Queue_Report.xlsx', sheet_name='Active Queue')

# Filter for ALN-108
aln108 = df[df['Feeder'] == 'ALN-108'].copy()

# Parse capacity
def parse_capacity(cap_str):
    if isinstance(cap_str, str):
        if 'MW' in cap_str:
            return float(cap_str.replace(' MW', '')) * 1000
        elif 'kW' in cap_str:
            return float(cap_str.replace(' kW', ''))
    return 0

aln108['Capacity_kW'] = aln108['Capacity'].apply(parse_capacity)

print("Projects on ALN-108:")
print(aln108[['Project ID', 'Customer', 'Capacity_kW', 'Status']])
print(f"Total capacity: {aln108['Capacity_kW'].sum()} kW")
