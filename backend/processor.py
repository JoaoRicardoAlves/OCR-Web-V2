import pandas as pd
import re
import os
import requests
import pytesseract
from pdf2image import convert_from_path
from PIL import Image
from bs4 import BeautifulSoup
import platform
import numpy as np
import cv2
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

WEBHOOK_URL = os.environ.get('WEBHOOK_URL', "https://n8n-n8n.50okbd.easypanel.host/webhook/44a610ad-8495-4076-8237-2e9e86dd7a0f")

# ================= FUNÇÕES DE APOIO =================

def preprocess_image_cv(pil_img: Image.Image, log_list: list = None) -> Image.Image:
    """
    Melhora a precisão do OCR usando OpenCV e Pillow de forma combinada:
    1. Conversão de qualquer formato para RGB padronizado
    2. Conversão para tons de cinza
    3. Redimensionamento inteligente (Lanczos/Cubic) se a imagem for muito pequena
    4. Remoção de ruído (Gaussian Blur sutil)
    5. Correção de rotação / alinhamento automático (Deskewing)
    6. Binarização de alta fidelidade usando o limiar adaptativo de Otsu
    """
    try:
        # Padroniza imagem PIL para RGB para evitar problemas com formatos paletizados (P) ou tons de cinza
        img_rgb = pil_img.convert('RGB')
        img_np = np.array(img_rgb)
        
        # Converte para tons de cinza
        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        
        # 1. Redimensionamento Inteligente (se a largura for menor que 2200px)
        # O Tesseract exige fontes com altura de 30-40px para boa precisão.
        h, w = gray.shape[:2]
        if w < 2200:
            scale = 2200.0 / w
            new_w = int(w * scale)
            new_h = int(h * scale)
            gray = cv2.resize(gray, (new_w, new_h), interpolation=cv2.INTER_CUBIC)
            h, w = gray.shape[:2]

        # 2. Correção de Inclinação (Deskewing)
        # Binariza temporariamente a imagem de forma invertida (texto em branco) para achar os pontos
        thresh_inv = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
        pts = np.column_stack(np.where(thresh_inv > 0))
        
        if len(pts) > 0:
            rect = cv2.minAreaRect(pts)
            angle = rect[-1]
            
            # minAreaRect retorna ângulos no intervalo [-90, 0)
            if angle < -45:
                angle = -(90 + angle)
            else:
                angle = -angle
            
            # Se a inclinação for perceptível e dentro do desvio comum de scan (0.3 a 15 graus), rotaciona
            if 0.3 < abs(angle) < 15.0:
                center = (w // 2, h // 2)
                M = cv2.getRotationMatrix2D(center, angle, 1.0)
                gray = cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

        # 3. Suavização suave e binarização adaptativa de Otsu
        blurred = cv2.GaussianBlur(gray, (3, 3), 0)
        _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        
        # Retorna convertendo de volta para PIL
        return Image.fromarray(thresh)
        
    except Exception as e:
        log_event(f"Aviso no pré-processamento OpenCV: {e}. Prosseguindo com a imagem original.", "WARNING", log_list)
        return pil_img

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
            return {"planilha": [], "planilha_agrupada": []}
            
        aba = worksheets[1] 
        log_event(f"Aba identificada para extração: '{aba.get('ss:Name') or 'Aba 2'}'. Lendo linhas...", "INFO", log_list)
        
        dados = []
        for row in aba.find_all('Row'):
            row_data = []
            current_col = 0
            for cell in row.find_all('Cell'):
                idx_attr = cell.get('ss:Index')
                if idx_attr:
                    col_idx = int(idx_attr) - 1
                    while current_col < col_idx:
                        row_data.append("")
                        current_col += 1
                val_data = cell.find('Data')
                val = val_data.get_text().strip() if val_data else ""
                row_data.append(val)
                current_col += 1
            dados.append(row_data)
        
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
        df['invoice_limpo'] = df.apply(lambda x: str(x.get('Invoice') or x.get('Fatura') or x.get('Faturas') or "").strip().upper(), axis=1)
        
        df = df[df['ref_limpa'] != ""].copy()
        log_event(f"Total de {len(df)} linhas válidas com referência limpa após filtragem.", "INFO", log_list)

        agrupado = df.groupby(['invoice_limpo', 'ref_limpa']).agg({
            'qtd_num': 'sum', 
            'val_num': 'sum', 
            'pes_num': 'sum',
            'fabricante_limpo': 'first'
        }).reset_index()
        
        agrupado.columns = ['invoice', 'referencia', 'quantidade', 'valor', 'peso', 'fabricante']
        
        # Build flat list (Option 1 format)
        list_flat = agrupado.to_dict(orient='records')
        
        # Build grouped list (Option 2 format)
        grouped_dict = {}
        for item in list_flat:
            inv = item["invoice"]
            item_data = {
                "referencia": item["referencia"],
                "quantidade": item["quantidade"],
                "valor": item["valor"],
                "peso": item["peso"],
                "fabricante": item["fabricante"]
            }
            if inv not in grouped_dict:
                grouped_dict[inv] = []
            grouped_dict[inv].append(item_data)
            
        list_grouped = []
        for inv, items in grouped_dict.items():
            list_grouped.append({
                "invoice": inv,
                "itens": items
            })
            
        log_event(f"Agrupamento concluído. {len(list_flat)} referências por invoice consolidadas em {len(list_grouped)} invoices.", "INFO", log_list)
        return {
            "planilha": list_flat,
            "planilha_agrupada": list_grouped
        }
        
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
                        message=f"Pré-processando e lendo página {p_idx} de {len(paginas)}..."
                    )
                    log_event(f"--> Pré-processando e executando OCR na página {p_idx}/{len(paginas)}...", "INFO", log_list)
                    p_preprocessed = preprocess_image_cv(p, log_list)
                    texto_completo += pytesseract.image_to_string(p_preprocessed, lang='por+eng')
            else:
                log_event(f"-> Arquivo de imagem detectado. Iniciando OCR...", "INFO", log_list)
                ocr_job_state.update(
                    current_file=arq_nome,
                    current_step=f"OCR Faturas ({idx}/{total_arqs})",
                    message="Executando OCR na imagem..."
                )
                with Image.open(caminho) as img:
                    img_preprocessed = preprocess_image_cv(img, log_list)
                    texto_completo = pytesseract.image_to_string(img_preprocessed, lang='por+eng')

            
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
    
    # Support Option 3 hybrid structure
    if isinstance(dados_planilha, dict):
        planilha_flat = dados_planilha.get("planilha", [])
        planilha_grouped = dados_planilha.get("planilha_agrupada", [])
    else:
        planilha_flat = dados_planilha
        planilha_grouped = []
        
    payload = {
        "processo": processo,
        "data": {
            "planilha": planilha_flat,
            "planilha_agrupada": planilha_grouped,
            "faturas": dados_faturas
        }
    }
    
    # Salvar payload enviado em arquivos JSON locais para fins de histórico e conferência
    try:
        import json
        from datetime import datetime
        
        # Cria a pasta de envios se ela não existir
        os.makedirs("envios_n8n", exist_ok=True)
        
        # Higieniza o nome do processo para evitar caracteres inválidos no nome do arquivo
        processo_limpo = re.sub(r'[^\w\-]', '_', processo)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Grava o histórico
        caminho_historico = f"envios_n8n/envio_{processo_limpo}_{timestamp}.json"
        with open(caminho_historico, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4, ensure_ascii=False)
            
        # Grava/sobrescreve o último envio na raiz do projeto
        caminho_ultimo = "ultimo_envio_n8n.json"
        with open(caminho_ultimo, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4, ensure_ascii=False)
            
        log_event(f"Dados enviados gravados localmente em '{caminho_historico}' e '{caminho_ultimo}'.", "INFO", log_list)
    except Exception as e:
        log_event(f"Aviso: Não foi possível salvar os dados JSON localmente: {e}", "WARNING", log_list)
        
    log_event(f"Preparando envio para o n8n. Payload: {len(planilha_flat)} itens da planilha ({len(planilha_grouped)} agrupados por invoice) e {len(dados_faturas)} faturas.", "INFO", log_list)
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
