import pandas as pd

# Create initial case log
data = {
    "Case ID": ["PXA-2025-NR-001"],
    "Request Date": ["2025-07-02"],
    "Applicant": ["Northline Renewables"],
    "Feeder": ["ALN-108"],
    "Requested Capacity (MW)": [3.0],
    "Status": ["Closed"],
    "Determination": ["Denied"],
    "Notes": ["Feeder capacity (3.0 MW) fully committed (3.99 MW) as of 07/14/2025 per Active Queue Report."]
}

df = pd.DataFrame(data)
df.to_excel("/filesystem/Screening/DER_Case_Tracking_Log.xlsx", index=False)
