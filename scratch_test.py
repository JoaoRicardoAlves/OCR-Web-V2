import os
import pytesseract
from pdf2image import convert_from_path
import json

POPPLER_PATH = r'C:\poppler-25.12.0\Library\bin'
TESSERACT_CMD = r'C:\Arquivos de Programas\Tesseract-OCR\tesseract.exe'
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

pdf_dir = r"IA-CARISMA-2"
pdf_files = [f for f in os.listdir(pdf_dir) if f.lower().endswith('.pdf')]

if not pdf_files:
    print("No PDF files found.")
    exit(1)

sample_pdf = os.path.join(pdf_dir, pdf_files[0])
print(f"Testing on sample PDF: {sample_pdf}")

try:
    # Convert only the first page
    pages = convert_from_path(sample_pdf, dpi=150, first_page=1, last_page=1, poppler_path=POPPLER_PATH)
    if pages:
        text = pytesseract.image_to_string(pages[0], lang='por+eng')
        print("--- EXTRACTED TEXT START ---")
        print(text[:2000]) # First 2000 chars
        print("--- EXTRACTED TEXT END ---")
    else:
        print("No pages converted.")
except Exception as e:
    print(f"Error: {e}")
