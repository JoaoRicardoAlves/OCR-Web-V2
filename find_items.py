import os
import pytesseract
from pdf2image import convert_from_path, pdfinfo_from_path
import re

POPPLER_PATH = r'C:\poppler-25.12.0\Library\bin'
TESSERACT_CMD = r'C:\Arquivos de Programas\Tesseract-OCR\tesseract.exe'
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

pdf_dir = r"IA-CARISMA-2"
pdf_files = [f for f in os.listdir(pdf_dir) if f.lower().endswith('.pdf')]

item_regex = re.compile(r'([A-Z0-9]{2}\s*-\s*[A-Z0-9]{3}\s*-\s*[A-Z0-9]{5}\s*-\s*[A-Z0-9]{2}\s*-\s*[A-Z0-9]{5})', re.IGNORECASE)

for pdf_file in sorted(pdf_files):
    pdf_path = os.path.join(pdf_dir, pdf_file)
    info = pdfinfo_from_path(pdf_path, poppler_path=POPPLER_PATH)
    num_pages = info["Pages"]
    print(f"========================================\nFile: {pdf_file} | Pages: {num_pages}")
    
    for page_num in range(1, num_pages + 1):
        # We only care about pages that are NOT declarations
        try:
            pages = convert_from_path(pdf_path, dpi=150, first_page=page_num, last_page=page_num, poppler_path=POPPLER_PATH)
            if pages:
                text = pytesseract.image_to_string(pages[0], lang='por+eng')
                
                # Check for declarations
                is_declaration = False
                for keyword in ["washington declaration", "fish and wildlife", "mandato speciale", "country of origin declaration"]:
                    if keyword in text.lower():
                        is_declaration = True
                        break
                
                if is_declaration:
                    continue
                
                # Find matching item codes
                matches = item_regex.findall(text)
                if matches:
                    print(f"  Page {page_num}: Found {len(matches)} item codes:")
                    for match in matches:
                        # Find the line containing the match
                        for line in text.split('\n'):
                            if match in line:
                                print(f"    Line: {repr(line)}")
        except Exception as e:
            print(f"  Page {page_num}: Error: {e}")
