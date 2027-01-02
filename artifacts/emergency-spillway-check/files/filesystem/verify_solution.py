import json
import os
import docx

def verify():
    # 1. Load constraints
    with open("/tmp/veriforge_constraints.json", "r") as f:
        constraints = json.load(f)
    
    # 2. Check deliverable existence
    file_path = "/filesystem/Memo_to_Callaway_Spillway_2026-10-31.docx"
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Deliverable {file_path} not found.")
    
    # 3. Check if file is empty
    if os.path.getsize(file_path) == 0:
        raise ValueError(f"Deliverable {file_path} is empty.")
    
    # 4. Check contents (sanity check)
    doc = docx.Document(file_path)
    full_text = "\n".join([para.text for para in doc.paragraphs])
    
    # C1, C2, C3, C4 check
    for c in constraints:
        if c["id"] == "C1" and "1.0 ft" not in full_text:
            raise ValueError(f"Constraint {c['id']} failed: Expected {c['expected']}")
        if c["id"] == "C2" and "6.4 ac-ft" not in full_text:
            raise ValueError(f"Constraint {c['id']} failed: Expected {c['expected']}")
        if c["id"] == "C3" and "10/31/2026" not in full_text:
            raise ValueError(f"Constraint {c['id']} failed: Expected {c['expected']}")
        # C4 is just file existence which is checked above
        
    print("Verification passed.")

if __name__ == "__main__":
    verify()
