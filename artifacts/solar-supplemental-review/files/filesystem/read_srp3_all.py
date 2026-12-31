import fitz

doc = fitz.open("/filesystem/Standards/SRP-3_Rev3_Supplemental_Review_Procedure.pdf")
for i, page in enumerate(doc):
    print(f"=== Page {i+1} ===")
    print(page.get_text())
