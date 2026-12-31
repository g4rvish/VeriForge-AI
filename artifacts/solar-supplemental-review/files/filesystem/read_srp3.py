import fitz

def read_pdf(path):
    doc = fitz.open(path)
    print(f"=== {path} ===")
    for i, page in enumerate(doc):
        print(f"--- Page {i+1} ---")
        print(page.get_text())

read_pdf("/filesystem/Standards/SRP-3_Rev3_Supplemental_Review_Procedure.pdf")
