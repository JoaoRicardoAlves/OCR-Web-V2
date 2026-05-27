import os
import pytesseract
from pdf2image import convert_from_path, pdfinfo_from_path
import re
import json
from concurrent.futures import ThreadPoolExecutor, as_completed

POPPLER_PATH = r'C:\poppler-25.12.0\Library\bin'
TESSERACT_CMD = r'C:\Arquivos de Programas\Tesseract-OCR\tesseract.exe'
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

pdf_dir = r"IA-CARISMA-2"
pdf_files = [f for f in os.listdir(pdf_dir) if f.lower().endswith('.pdf')]

item_regex = re.compile(r'([A-Z0-9]{2}\s*-\s*[A-Z0-9]{3}\s*-\s*[A-Z0-9]{5}\s*-\s*[A-Z0-9]{2}\s*-\s*[A-Z0-9]{5})', re.IGNORECASE)
fx_regex = re.compile(r'FX\s*([0-9]{6})', re.IGNORECASE)

def clean_code(code_str):
    code = code_str.upper()
    code = re.sub(r'\s+', '', code)
    code = code.strip(' -_|,[]\\/')
    return code

def clean_description(after_code_text):
    text = after_code_text.strip()
    words = text.split()
    if not words:
        return "PRODUCT"
    
    if len(words[0]) <= 3 and re.match(r'^[A-Z0-9]+$', words[0], re.I):
        words = words[1:]
    
    desc_words = []
    for w in words:
        w_upper = w.upper()
        if w_upper in ['NR', 'IT', 'RO', 'MD', 'TR', 'ITALY', 'ROMANIA', 'MOLDOVA', 'TURKEY', 'KG', 'PCS', 'PC', 'TOTE']:
            break
        if re.match(r'^[\d.,+\-*\/]+$', w):
            break
        
        w_clean = w.strip(' -_|,[]\\/*()')
        if w_clean:
            desc_words.append(w_clean)
            
    desc = " ".join(desc_words).strip()
    desc = desc.upper()
    desc = re.sub(r'\s+', ' ', desc)
    return desc if desc else "PRODUCT"

def process_page(pdf_path, page_num):
    try:
        pages = convert_from_path(pdf_path, dpi=120, first_page=page_num, last_page=page_num, poppler_path=POPPLER_PATH)
        if not pages:
            return None
        text = pytesseract.image_to_string(pages[0], lang='por+eng')
        return page_num, text
    except Exception as e:
        return page_num, ""

def process_pdf(pdf_file):
    pdf_path = os.path.join(pdf_dir, pdf_file)
    info = pdfinfo_from_path(pdf_path, poppler_path=POPPLER_PATH)
    num_pages = info["Pages"]
    
    # Process all pages of this PDF in parallel
    page_texts = {}
    with ThreadPoolExecutor(max_workers=8) as page_executor:
        futures = {page_executor.submit(process_page, pdf_path, page_num): page_num for page_num in range(1, num_pages + 1)}
        for fut in as_completed(futures):
            res = fut.result()
            if res:
                page_num, text = res
                page_texts[page_num] = text
                
    # Now sequentially trace active invoice context and extract items
    current_invoice = None
    pdf_results = []
    
    for page_num in sorted(page_texts.keys()):
        text = page_texts[page_num]
        if not text:
            continue
            
        # Skip declaration pages
        is_declaration = False
        for keyword in ["washington declaration", "fish and wildlife", "mandato speciale", "country of origin declaration"]:
            if keyword in text.lower():
                is_declaration = True
                break
        if is_declaration:
            continue
            
        # Update active invoice
        fx_matches = fx_regex.findall(text)
        if fx_matches:
            current_invoice = "FX_" + fx_matches[0]
            
        if not current_invoice:
            continue
            
        lines = text.split('\n')
        for line in lines:
            match = item_regex.search(line)
            if match:
                raw_code = match.group(1)
                code = clean_code(raw_code)
                start_idx = line.find(raw_code) + len(raw_code)
                after_code = line[start_idx:]
                description = clean_description(after_code)
                
                pdf_results.append((current_invoice, code, description))
                
    return pdf_results

# Dictionary to hold consolidated invoices: { invoice_number: { code: description } }
consolidated_invoices = {}

# Process PDFs in parallel
with ThreadPoolExecutor(max_workers=3) as pdf_executor:
    futures = {pdf_executor.submit(process_pdf, f): f for f in pdf_files}
    for fut in as_completed(futures):
        results = fut.result()
        for inv, code, desc in results:
            if inv not in consolidated_invoices:
                consolidated_invoices[inv] = {}
            existing_desc = consolidated_invoices[inv].get(code)
            if not existing_desc or existing_desc == "PRODUCT":
                consolidated_invoices[inv][code] = desc

# Format to the expected final JSON output structure
output_json = []
for inv_num in sorted(consolidated_invoices.keys()):
    items_list = []
    for code, desc in consolidated_invoices[inv_num].items():
        items_list.append({
            "code": code,
            "description": desc
        })
    output_json.append({
        "invoice_number": inv_num,
        "items": items_list
    })

# Save to file in the workspace directory
output_file = "dados_extraidos_n8n.json"
with open(output_file, "w", encoding="utf-8") as f:
    json.dump(output_json, f, indent=2, ensure_ascii=False)

print(f"Sucesso! Os dados foram extraídos e salvos no arquivo: {os.path.abspath(output_file)}")

