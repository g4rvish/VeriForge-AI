import pandas as pd

# Load the CSV
df = pd.read_csv('/filesystem/Active_Queue_Report.csv')

# Filter for ALN-108
aln108_projects = df[df['Feeder'] == 'ALN-108']

# Function to convert capacity strings to kW
def convert_to_kw(capacity_str):
    if pd.isna(capacity_str):
        return 0
    capacity_str = str(capacity_str).lower().strip()
    if 'mw' in capacity_str:
        return float(capacity_str.replace('mw', '').strip()) * 1000
    elif 'kw' in capacity_str:
        return float(capacity_str.replace('kw', '').strip())
    else:
        return 0

# Calculate total capacity
aln108_projects['Capacity_kW'] = aln108_projects['Capacity'].apply(convert_to_kw)
total_capacity = aln108_projects['Capacity_kW'].sum()

print(f"Projects on ALN-108:\n{aln108_projects[['Project ID', 'Customer', 'Capacity', 'Capacity_kW', 'Status']]}")
print(f"Total committed capacity on ALN-108: {total_capacity} kW")
