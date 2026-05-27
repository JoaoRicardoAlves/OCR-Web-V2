from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import shutil
import os
import uuid
from typing import List

from backend.state import ocr_job_state
from backend.processor import (
    extrair_dados_planilha,
    extrair_bruto_faturas_selecionadas,
    enviar_para_n8n,
    OCRCancelledException
)

app = FastAPI(title="OCR Web App")

# Serve the static frontend
app.mount("/frontend", StaticFiles(directory="frontend"), name="frontend")

# Serve the index page on the root URL
@app.get("/")
async def root():
    return FileResponse("frontend/index.html")

TEMP_DIR = "temp_uploads"

def safe_rmtree(dir_path: str):
    if not os.path.exists(dir_path):
        return
    import time
    for _ in range(3):
        try:
            shutil.rmtree(dir_path)
            return
        except Exception:
            time.sleep(0.5)
    
    # Fallback: remove files one by one on Windows if locked
    for root, dirs, files in os.walk(dir_path, topdown=False):
        for f in files:
            try:
                os.remove(os.path.join(root, f))
            except Exception:
                pass
        for d in dirs:
            try:
                os.rmdir(os.path.join(root, d))
            except Exception:
                pass
    try:
        os.rmdir(dir_path)
    except Exception:
        pass

def run_ocr_background(session_dir: str, xml_path: str, faturas_paths: List[str], processo: str):
    try:
        # Process XML
        json_planilha = extrair_dados_planilha(xml_path)
        
        # Process Faturas
        json_faturas = extrair_bruto_faturas_selecionadas(faturas_paths)
        
        # Check for errors in faturas
        erros_faturas = [f for f in json_faturas if "erro" in f]
        
        # Send to webhook
        webhook_success = enviar_para_n8n(json_planilha, json_faturas, processo)
        
        # Check if empty results
        is_empty = False
        if isinstance(json_planilha, dict):
            num_itens_planilha = len(json_planilha.get("planilha", []))
        else:
            num_itens_planilha = len(json_planilha)
        num_faturas_processadas = len(json_faturas) - len(erros_faturas)
        
        if num_itens_planilha == 0 and num_faturas_processadas == 0:
            is_empty = True
        else:
            # Check if all fatura contents are empty/non-existent
            all_text_empty = True
            for fat in json_faturas:
                if fat.get("conteudo_extraido", "").strip():
                    all_text_empty = False
                    break
            if num_itens_planilha == 0 and all_text_empty:
                is_empty = True
        
        results = {
            "success": True,
            "webhook_success": webhook_success,
            "message": "Processamento concluído com sucesso.",
            "empty_result": is_empty,
            "data": {
                "itens_planilha": num_itens_planilha,
                "faturas_processadas": num_faturas_processadas,
                "erros": len(erros_faturas)
            }
        }
        
        ocr_job_state.complete(results)
        
    except OCRCancelledException:
        print("Execução de OCR cancelada pelo usuário no background.")
        ocr_job_state.cancel_complete()
    except Exception as e:
        import traceback
        traceback.print_exc()
        ocr_job_state.fail(str(e))
    finally:
        # Cleanup temp files
        try:
            safe_rmtree(session_dir)
        except Exception as ex:
            print(f"Failed to cleanup {session_dir}: {ex}")

@app.post("/api/process")
async def process_documents(
    background_tasks: BackgroundTasks,
    xml_file: UploadFile = File(...),
    faturas: List[UploadFile] = File(...),
    processo: str = Form(...)
):
    # Verify concurrency lock
    current_state = ocr_job_state.get_state_dict()
    if current_state["status"] in ["running", "cancelling"]:
        return JSONResponse(
            status_code=200,
            content={
                "success": False,
                "already_running": True,
                "state": current_state
            }
        )
        
    try:
        # Create temp directory for this session
        os.makedirs(TEMP_DIR, exist_ok=True)
        session_id = str(uuid.uuid4())
        session_dir = os.path.join(TEMP_DIR, session_id)
        os.makedirs(session_dir, exist_ok=True)
        
        # Save XML file
        xml_path = os.path.join(session_dir, xml_file.filename)
        with open(xml_path, "wb") as buffer:
            shutil.copyfileobj(xml_file.file, buffer)
            
        # Save Faturas files
        faturas_paths = []
        faturas_names = []
        for fatura in faturas:
            fatura_path = os.path.join(session_dir, fatura.filename)
            with open(fatura_path, "wb") as buffer:
                shutil.copyfileobj(fatura.file, buffer)
            faturas_paths.append(fatura_path)
            faturas_names.append(fatura.filename)
            
        # Initialize and start state manager
        files_list = [xml_file.filename] + faturas_names
        ocr_job_state.start(files_list)
        
        # Schedule execution in background
        background_tasks.add_task(
            run_ocr_background,
            session_dir,
            xml_path,
            faturas_paths,
            processo
        )
        
        return {
            "success": True,
            "message": "Processamento iniciado em segundo plano.",
            "state": ocr_job_state.get_state_dict()
        }
        
    except Exception as e:
        ocr_job_state.fail(str(e))
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/status")
async def get_status():
    return ocr_job_state.get_state_dict()

@app.post("/api/cancel")
async def cancel_processing():
    ocr_job_state.request_cancel()
    return {
        "success": True,
        "message": "Cancelamento solicitado.",
        "state": ocr_job_state.get_state_dict()
    }

@app.post("/api/reset")
async def reset_state():
    ocr_job_state.reset()
    return {
        "success": True,
        "message": "Estado do job reiniciado para idle.",
        "state": ocr_job_state.get_state_dict()
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
