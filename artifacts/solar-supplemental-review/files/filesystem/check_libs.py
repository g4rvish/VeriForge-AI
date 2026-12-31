import importlib.util

libs = ['pypdf', 'pdfplumber', 'fitz', 'pymupdf', 'pdfminer', 'pandas', 'openpyxl', 'docx']
for lib in libs:
    spec = importlib.util.find_spec(lib)
    print(f"{lib}: {'Available' if spec is not None else 'Not available'}")
