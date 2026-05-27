import os
import pytesseract
from pdf2image import convert_from_path, pdfinfo_from_path
import re

POPPLER_PATH = r'C:\poppler-25.12.0\Library\bin'
TESSERACT_CMD = r'C:\Arquivos de Programas\Tesseract-OCR\tesseract.exe'
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

pdf_dir = r"IA-CARISMA-2"
pdf_files = [f for f in os.listdir(pdf_dir) if f.lower().endswith('.pdf')]

for pdf_file in sorted(pdf_files):
    pdf_path = os.path.join(pdf_dir, pdf_file)
    info = pdfinfo_from_path(pdf_path, poppler_path=POPPLER_PATH)
    num_pages = info["Pages"]
    print(f"File: {pdf_file} | Total Pages: {num_pages}")
    
    # Let's extract metadata/starting text for each page to see what's on it
    for page_num in range(1, num_pages + 1):
        try:
            pages = convert_from_path(pdf_path, dpi=120, first_page=page_num, last_page=page_num, poppler_path=POPPLER_PATH)
            if pages:
                text = pytesseract.image_to_string(pages[0], lang='por+eng')
                # Find invoice number in text
                invoice_match = re.search(r'Invoice:\s*([\w\d\s\-]+)', text, re.IGNORECASE)
                invoice_str = invoice_match.group(1).strip() if invoice_match else "NOT FOUND"
                # Check for declarations
                is_declaration = False
                for keyword in ["washington", "fish and wildlife", "mandato", "declaration", "procura"]:
                    if keyword in text.lower():
                        is_declaration = True
                        break
                print(f"  Page {page_num}: Invoice Ref: {invoice_str} | Decl: {is_declaration} | Text snippet: {repr(text[:120])}")
        except Exception as e:
            print(f"  Page {page_num}: Error: {e}")
