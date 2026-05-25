import pandas as pd
import re
import os
import requests
import pytesseract
from pdf2image import convert_from_path
from PIL import Image
from bs4 import BeautifulSoup

import platform

# ================= CONFIGURAÇÕES DE AMBIENTE =================
# No Docker (Linux), o Tesseract e Poppler geralmente estão no PATH.
# No Windows, usamos os caminhos específicos.
DEFAULT_POPPLER = r'C:\poppler-25.12.0\Library\bin' if platform.system() == 'Windows' else None
DEFAULT_TESSERACT = r'C:\Arquivos de Programas\Tesseract-OCR\tesseract.exe' if platform.system() == 'Windows' else 'tesseract'

CAMINHO_POPPLER = os.environ.get('POPPLER_PATH', DEFAULT_POPPLER)
TESSERACT_CMD = os.environ.get('TESSERACT_CMD', DEFAULT_TESSERACT)

if TESSERACT_CMD:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

WEBHOOK_URL = os.environ.get('WEBHOOK_URL', "https://n8n-n8n.50okbd.easypanel.host/webhook/2323a3a6-0077-4a92-b060-12a1d9ad1d06")

# ================= FUNÇÕES DE APOIO =================

def normalize_ref(ref):
    if not ref or pd.isna(ref) or str(ref).strip() == "": return ""
    ref = str(ref).upper()
    ref = re.sub(r'[^A-Z0-9]', '', ref)
    return ref.strip()

def to_number_br(val):
    if not val or pd.isna(val): return 0.0
    s = str(val).strip()
    if '.' in s and ',' in s: s = s.replace('.', '').replace(',', '.')
    elif ',' in s: s = s.replace(',', '.')
    try:
        s = re.sub(r'[^\d.-]', '', s)
        return float(s) if s else 0.0
    except: return 0.0

# ================= EXTRAÇÃO DA PLANILHA =================

def extrair_dados_planilha(xml_path):
    print(f"Lendo planilha: {os.path.basename(xml_path)}")
    with open(xml_path, 'rb') as f:
        soup = BeautifulSoup(f.read(), 'lxml-xml')
    
    worksheets = soup.find_all('Worksheet')
    if len(worksheets) < 2: return []
    aba = worksheets[1] 
    
    dados = []
    for row in aba.find_all('Row'):
        celulas = [c.get_text().strip() if c.get_text() else "" for c in row.find_all('Data')]
        dados.append(celulas)
    
    df_bruto = pd.DataFrame(dados)
    
    header_idx = 0
    for i, row in df_bruto.iterrows():
        txt = " ".join(str(v).lower() for v in row.values if v)
        if any(x in txt for x in ['referencia', 'cód', 'item', 'descri']):
            header_idx = i
            break
            
    df = df_bruto.iloc[header_idx+1:].copy()
    
    colunas_header = [str(c).strip() for c in df_bruto.iloc[header_idx]]
    df.columns = [col if col else f"col_{i}" for i, col in enumerate(colunas_header)]
    
    df['ref_limpa'] = df.apply(lambda x: normalize_ref(x.get('Referencia2') or x.get('Referencia1') or x.get('Cód. Prod.') or x.get('Referência')), axis=1)
    df['fabricante_limpo'] = df.apply(lambda x: str(x.get('Fabricante') or x.get('R') or "").strip(), axis=1)
    df['qtd_num'] = df.apply(lambda x: to_number_br(x.get('Quantidade') or x.get('I') or x.get('Qtde')), axis=1)
    df['val_num'] = df.apply(lambda x: to_number_br(x.get('Preco Total') or x.get('L') or x.get('Valor Total')), axis=1)
    df['pes_num'] = df.apply(lambda x: to_number_br(x.get('Peso Total') or x.get('N') or x.get('Peso Líquido')), axis=1)
    
    df = df[df['ref_limpa'] != ""].copy()

    agrupado = df.groupby('ref_limpa').agg({
        'qtd_num': 'sum', 
        'val_num': 'sum', 
        'pes_num': 'sum',
        'fabricante_limpo': 'first'
    }).reset_index()
    
    agrupado.columns = ['referencia', 'quantidade', 'valor', 'peso', 'fabricante']
    return agrupado.to_dict(orient='records')

# ================= EXTRAÇÃO DAS FATURAS =================

def extrair_bruto_faturas_selecionadas(lista_arquivos):
    lista_json_bruta = []
    for caminho in lista_arquivos:
        arq_nome = os.path.basename(caminho)
        print(f"OCR em: {arq_nome}")
        texto_completo = ""
        try:
            if caminho.lower().endswith('.pdf'):
                paginas = convert_from_path(caminho, 300, poppler_path=CAMINHO_POPPLER)
                for p in paginas:
                    texto_completo += pytesseract.image_to_string(p, lang='por')
            else:
                texto_completo = pytesseract.image_to_string(Image.open(caminho), lang='por')
            
            lista_json_bruta.append({
                "arquivo": arq_nome,
                "conteudo_extraido": texto_completo.strip()
            })
        except Exception as e:
            print(f"Erro no arquivo {arq_nome}: {e}")
            lista_json_bruta.append({"arquivo": arq_nome, "erro": str(e)})
    return lista_json_bruta

# ================= ENVIO WEBHOOK =================

def enviar_para_n8n(dados_planilha, dados_faturas, processo):
    payload = {
        "processo": processo,
        "data": {
            "planilha": dados_planilha,
            "faturas": dados_faturas
        }
    }
    print(f"Enviando processo '{processo}' com {len(dados_planilha)} itens da planilha e {len(dados_faturas)} faturas para o n8n...")
    try:
        response = requests.post(WEBHOOK_URL, json=payload, timeout=120)
        return response.status_code == 200
    except Exception as e:
        print(f"Erro ao enviar webhook: {e}")
        return False
