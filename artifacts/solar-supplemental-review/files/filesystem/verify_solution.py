import os
import docx
import json

def verify():
    print("=== VERIFYING SOLUTION ===")
    
    # 1. Check files exist and non-empty
    paths = [
        "/filesystem/Bramwick_Commons_Screening_Memo.docx",
        "/filesystem/Studies/Bramwick_Commons_Screening_Memo.docx",
        "/tmp/veriforge_constraints.json"
    ]
    for p in paths:
        assert os.path.exists(p), f"Missing file: {p}"
        size = os.path.getsize(p)
        assert size > 0, f"Empty file: {p}"
        print(f"Verified existence & size of {p}: {size} bytes")
        
    # 2. Open and inspect generated Word document
    doc = docx.Document("/filesystem/Bramwick_Commons_Screening_Memo.docx")
    text = "\n".join([p.text for p in doc.paragraphs])
    for table in doc.tables:
        for row in table.rows:
            text += "\n" + " ".join([cell.text for cell in row.cells])
            
    assert "Bramwick Commons Solar" in text, "Missing project name in memo"
    assert "ALN-214" in text, "Missing feeder name in memo"
    assert "2.4 MW" in text, "Missing daytime minimum load in memo"
    assert "1.8 MW" in text, "Missing requested capacity in memo"
    assert "supersedes" in text.lower(), "Missing supersession notice in memo"
    assert "PASS" in text, "Missing PASS determination in memo"
    print("Word document content checks passed!")
    
    # 3. Check Constraint Register
    with open("/tmp/veriforge_constraints.json") as f:
        reg = json.load(f)
    print(f"Constraint Register loaded: {reg['task']}")
    for hc in reg['hard_constraints']:
        print(f"  {hc['id']}: {hc['name']} -> {hc['status']}")
        assert hc['status'] == 'PASS', f"Hard constraint {hc['id']} failed!"
        
    print("\nAll verification checks PASSED successfully!")

if __name__ == '__main__':
    verify()
