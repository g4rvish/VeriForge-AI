import fitz

def search_text_in_pdf(pdf_path, search_term):
    doc = fitz.open(pdf_path)
    results = []
    for page_num in range(len(doc)):
        page = doc[page_num]
        text_instances = page.search_for(search_term)
        for inst in text_instances:
            results.append((page_num + 1, inst))
    return results

pdf_path = "/filesystem/Design-Drafting/Phase 3/DSR_Ph3_Improvement_Plans_C1-C9.pdf"
manholes = search_text_in_pdf(pdf_path, "manhole")
catch_basins = search_text_in_pdf(pdf_path, "Curb inlet")
print(f"Manholes: {len(manholes)}")
print(f"Curb inlets: {len(catch_basins)}")
