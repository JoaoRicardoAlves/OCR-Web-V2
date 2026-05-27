import os
import pytesseract
from pdf2image import convert_from_path, pdfinfo_from_path
import re

POPPLER_PATH = r'C:\poppler-25.12.0\Library\bin'
TESSERACT_CMD = r'C:\Arquivos de Programas\Tesseract-OCR\tesseract.exe'
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

pdf_dir = r"IA-CARISMA-2"
pdf_files = [f for f in os.listdir(pdf_dir) if f.lower().endswith('.pdf')]

fx_regex = re.compile(r'FX\s*([0-9]{6})', re.IGNORECASE)

for pdf_file in sorted(pdf_files):
    pdf_path = os.path.join(pdf_dir, pdf_file)
    info = pdfinfo_from_path(pdf_path, poppler_path=POPPLER_PATH)
    num_pages = info["Pages"]
    print(f"\nFile: {pdf_file} | Pages: {num_pages}")
    
    for page_num in range(1, num_pages + 1):
        try:
            pages = convert_from_path(pdf_path, dpi=120, first_page=page_num, last_page=page_num, poppler_path=POPPLER_PATH)
            if pages:
                text = pytesseract.image_to_string(pages[0], lang='por+eng')
                
                # Check if it's a declaration page
                is_declaration = False
                for keyword in ["washington declaration", "fish and wildlife", "mandato speciale", "country of origin declaration"]:
                    if keyword in text.lower():
                        is_declaration = True
                        break
                
                if is_declaration:
                    print(f"  Page {page_num}: [DECLARATION] skipped")
                    continue
                
                # Search for any FX number on this page
                fx_matches = fx_regex.findall(text)
                if fx_matches:
                    print(f"  Page {page_num}: Found FX matches: {list(set(fx_matches))}")
                else:
                    print(f"  Page {page_num}: No FX match found")
        except Exception as e:
            print(f"  Page {page_num}: Error: {e}")
