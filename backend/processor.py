import pandas as pd
import re
import os
import requests
import pytesseract
from pdf2image import convert_from_path
from PIL import Image
from bs4 import BeautifulSoup
import platform
from backend.state import ocr_job_state

class OCRCancelledException(Exception):
    """Exceção levantada quando a execução do OCR é explicitamente cancelada pelo usuário."""
    pass

import logging
from datetime import datetime

# ================= CONFIGURAÇÕES DE LOGS =================
LOG_FILE = "ocr_processing.log"
logger = logging.getLogger("ocr_web")
logger.setLevel(logging.INFO)

# Evitar duplicidade de handlers ao recarregar
if not logger.handlers:
    formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

    # File Handler (salva em arquivo físico)
    fh = logging.FileHandler(LOG_FILE, encoding='utf-8')
    fh.setLevel(logging.INFO)
    fh.setFormatter(formatter)
    logger.addHandler(fh)

    # Console Handler (mostra no terminal do uvicorn)
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(formatter)
    logger.addHandler(ch)

def log_event(msg: str, level: str = "INFO", log_list: list = None):
    """
    Registra um evento de log no terminal, no arquivo ocr_processing.log 
    e opcionalmente adiciona em uma lista em memória para ser retornada na resposta HTTP.
    Também armazena no singleton de estado global para que o frontend exiba em tempo real.
    """
    if level.upper() == "INFO":
        logger.info(msg)
    elif level.upper() == "WARNING":
        logger.warning(msg)
    elif level.upper() == "ERROR":
        logger.error(msg)

    # Adiciona no estado global do job ativo
    ocr_job_state.add_log(msg, level)

    if log_list is not None:
        log_list.append({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "level": level.upper(),
            "message": msg
        })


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

def extrair_dados_planilha(xml_path, log_list=None):
    if ocr_job_state.cancel_requested:
        raise OCRCancelledException("Processamento cancelado pelo usuário.")
        
    nome_arq = os.path.basename(xml_path)
    ocr_job_state.update(
        current_file=nome_arq,
        current_step="Planilha XML",
        message="Lendo e extraindo dados da planilha XML."
    )
    log_event(f"Iniciando leitura da planilha XML: {nome_arq}", "INFO", log_list)

    
    try:
        with open(xml_path, 'rb') as f:
            soup = BeautifulSoup(f.read(), 'lxml-xml')
        
        worksheets = soup.find_all('Worksheet')
        if len(worksheets) < 2:
            log_event("Planilha XML possui menos de 2 abas (Worksheets). Extração cancelada.", "ERROR", log_list)
            return []
            
        aba = worksheets[1] 
        log_event(f"Aba identificada para extração: '{aba.get('ss:Name') or 'Aba 2'}'. Lendo linhas...", "INFO", log_list)
        
        dados = []
        for row in aba.find_all('Row'):
            celulas = [c.get_text().strip() if c.get_text() else "" for c in row.find_all('Data')]
            dados.append(celulas)
        
        df_bruto = pd.DataFrame(dados)
        log_event(f"Total de {len(df_bruto)} linhas brutas lidas na planilha.", "INFO", log_list)
        
        header_idx = 0
        for i, row in df_bruto.iterrows():
            txt = " ".join(str(v).lower() for v in row.values if v)
            if any(x in txt for x in ['referencia', 'cód', 'item', 'descri']):
                header_idx = i
                break
                
        log_event(f"Linha de cabeçalho identificada no índice: {header_idx}.", "INFO", log_list)
        df = df_bruto.iloc[header_idx+1:].copy()
        
        colunas_header = [str(c).strip() for c in df_bruto.iloc[header_idx]]
        df.columns = [col if col else f"col_{i}" for i, col in enumerate(colunas_header)]
        
        df['ref_limpa'] = df.apply(lambda x: normalize_ref(x.get('Referencia2') or x.get('Referencia1') or x.get('Cód. Prod.') or x.get('Referência')), axis=1)
        df['fabricante_limpo'] = df.apply(lambda x: str(x.get('Fabricante') or x.get('R') or "").strip(), axis=1)
        df['qtd_num'] = df.apply(lambda x: to_number_br(x.get('Quantidade') or x.get('I') or x.get('Qtde')), axis=1)
        df['val_num'] = df.apply(lambda x: to_number_br(x.get('Preco Total') or x.get('L') or x.get('Valor Total')), axis=1)
        df['pes_num'] = df.apply(lambda x: to_number_br(x.get('Peso Total') or x.get('N') or x.get('Peso Líquido')), axis=1)
        
        df = df[df['ref_limpa'] != ""].copy()
        log_event(f"Total de {len(df)} linhas válidas com referência limpa após filtragem.", "INFO", log_list)

        agrupado = df.groupby('ref_limpa').agg({
            'qtd_num': 'sum', 
            'val_num': 'sum', 
            'pes_num': 'sum',
            'fabricante_limpo': 'first'
        }).reset_index()
        
        agrupado.columns = ['referencia', 'quantidade', 'valor', 'peso', 'fabricante']
        log_event(f"Agrupamento concluído. {len(agrupado)} referências únicas consolidadas.", "INFO", log_list)
        return agrupado.to_dict(orient='records')
        
    except Exception as e:
        log_event(f"Erro ao processar planilha XML {nome_arq}: {e}", "ERROR", log_list)
        raise e

# ================= EXTRAÇÃO DAS FATURAS =================

def extrair_bruto_faturas_selecionadas(lista_arquivos, log_list=None):
    lista_json_bruta = []
    total_arqs = len(lista_arquivos)
    log_event(f"Iniciando OCR em lote para {total_arqs} fatura(s)...", "INFO", log_list)
    
    for idx, caminho in enumerate(lista_arquivos, 1):
        if ocr_job_state.cancel_requested:
            raise OCRCancelledException("Processamento cancelado pelo usuário.")
            
        arq_nome = os.path.basename(caminho)
        ocr_job_state.update(
            current_file=arq_nome,
            current_step=f"OCR Faturas ({idx}/{total_arqs})",
            message="Iniciando processamento do arquivo..."
        )
        log_event(f"[{idx}/{total_arqs}] Processando OCR no arquivo: {arq_nome}", "INFO", log_list)
        texto_completo = ""
        try:
            if caminho.lower().endswith('.pdf'):
                log_event(f"-> Arquivo PDF detectado. Convertendo páginas em imagens...", "INFO", log_list)
                paginas = convert_from_path(caminho, 300, poppler_path=CAMINHO_POPPLER)
                log_event(f"-> PDF convertido em {len(paginas)} imagem(ns) de página(s). Iniciando OCR em cada página...", "INFO", log_list)
                for p_idx, p in enumerate(paginas, 1):
                    if ocr_job_state.cancel_requested:
                        raise OCRCancelledException("Processamento cancelado pelo usuário.")
                    
                    ocr_job_state.update(
                        current_file=arq_nome,
                        current_step=f"OCR Faturas ({idx}/{total_arqs})",
                        message=f"Executando OCR na página {p_idx} de {len(paginas)}..."
                    )
                    log_event(f"--> Lendo página {p_idx}/{len(paginas)}...", "INFO", log_list)
                    texto_completo += pytesseract.image_to_string(p, lang='por')
            else:
                log_event(f"-> Arquivo de imagem detectado. Iniciando OCR...", "INFO", log_list)
                ocr_job_state.update(
                    current_file=arq_nome,
                    current_step=f"OCR Faturas ({idx}/{total_arqs})",
                    message="Executando OCR na imagem..."
                )
                with Image.open(caminho) as img:
                    texto_completo = pytesseract.image_to_string(img, lang='por')

            
            caracteres_lidos = len(texto_completo.strip())
            log_event(f"-> Sucesso no OCR de '{arq_nome}': {caracteres_lidos} caracteres extraídos.", "INFO", log_list)
            
            lista_json_bruta.append({
                "arquivo": arq_nome,
                "conteudo_extraido": texto_completo.strip()
            })
        except OCRCancelledException as ce:
            raise ce
        except Exception as e:
            log_event(f"-> Falha no processamento de '{arq_nome}': {e}", "ERROR", log_list)
            lista_json_bruta.append({"arquivo": arq_nome, "erro": str(e)})
            
    return lista_json_bruta


# ================= ENVIO WEBHOOK =================

def enviar_para_n8n(dados_planilha, dados_faturas, processo, log_list=None):
    if ocr_job_state.cancel_requested:
        raise OCRCancelledException("Processamento cancelado pelo usuário.")
        
    ocr_job_state.update(
        current_file="",
        current_step="Enviando Webhook",
        message=f"Enviando dados consolidados para o n8n (Processo: {processo})..."
    )
    payload = {
        "processo": processo,
        "data": {
            "planilha": dados_planilha,
            "faturas": dados_faturas
        }
    }
    log_event(f"Preparando envio para o n8n. Payload: {len(dados_planilha)} itens da planilha e {len(dados_faturas)} faturas.", "INFO", log_list)
    log_event(f"Enviando processo '{processo}' para o webhook do n8n...", "INFO", log_list)

    
    try:
        response = requests.post(WEBHOOK_URL, json=payload, timeout=120)
        if response.status_code == 200:
            log_event(f"Webhook enviado com sucesso! Status do n8n: 200 OK.", "INFO", log_list)
            return True
        else:
            log_event(f"Falha ao enviar webhook. Status de resposta n8n: {response.status_code}. Resposta: {response.text}", "WARNING", log_list)
            return False
    except Exception as e:
        log_event(f"Erro de conexão ao enviar webhook para o n8n: {e}", "ERROR", log_list)
        return False
