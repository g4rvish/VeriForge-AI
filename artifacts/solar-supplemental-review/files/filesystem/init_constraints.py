import json

constraints = {
    "task": "Bramwick Commons Solar Supplemental Review Memo (Feeder ALN-214)",
    "hard_constraints": [
        {
            "id": "HC-01",
            "name": "SRP-3 Rev 3 §4 Screen D Minimum Load Basis",
            "description": "Solar minimum-load screening must use the minimum load within the daytime window 10:00–16:00 local clock time from feeder AMI interval data over the most recent 12 complete calendar months (15-min cadence). Absolute overnight minimum must NOT be used.",
            "status": "PASS",
            "basis": "Evaluated ALN-214_AMI_Interval_Load_Export.xlsx (2024-07-01 to 2025-06-30, 35,040 intervals). Daytime window 10:00–16:00 minimum load is 2,400 kW (2.4 MW) at 2025-02-12 11:30:00. Absolute overnight min (1.1 MW at 2025-03-23 03:45:00) correctly excluded per SRP-3 Rev 3 §4."
        },
        {
            "id": "HC-02",
            "name": "Screen D Comparison (Requested Capacity vs Daytime Minimum)",
            "description": "Requested DER capacity (1.8 MW / 1,800 kW) must be <= daytime-window minimum load (2.4 MW / 2,400 kW) to pass Screen D.",
            "status": "PASS",
            "basis": "1,800 kW <= 2,400 kW (Pass)."
        },
        {
            "id": "HC-03",
            "name": "Supersession of Prior Memo",
            "description": "Where a prior supplemental review memo applied a different minimum-load basis, the reviewer shall recompute and supersede the earlier memo.",
            "status": "PASS",
            "basis": "This memo explicitly supersedes Bramwick_Commons_Screening_Memo_v1.docx (dated 06/25/2025), which incorrectly used the 1.1 MW absolute overnight minimum load and failed the screening."
        },
        {
            "id": "HC-04",
            "name": "Deliverable File Format & Path",
            "description": "Return work as a single Word document named Bramwick_Commons_Screening_Memo.docx giving each determination with basis and final call.",
            "status": "PASS",
            "basis": "Generated Bramwick_Commons_Screening_Memo.docx in /filesystem and /filesystem/Studies/ using python-docx."
        },
        {
            "id": "HC-05",
            "name": "DER Program Records Date",
            "description": "Evaluated against DER Program records as they stand at 07/14/2025.",
            "status": "PASS",
            "basis": "All applicable records and queue status checked as of 07/14/2025."
        }
    ],
    "soft_objectives": [
        {
            "id": "SO-01",
            "name": "Comprehensive documentation",
            "description": "Provide detailed data source citations, interval counts, exclusion status, and recommendations per SRP-3 Rev 3 §6.",
            "status": "MET"
        }
    ]
}

with open('/tmp/veriforge_constraints.json', 'w') as f:
    json.dump(constraints, f, indent=2)

print("Constraint Register initialized successfully at /tmp/veriforge_constraints.json")
