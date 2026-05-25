from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import shutil
import os
import uuid
from typing import List

from backend.processor import (
    extrair_dados_planilha,
    extrair_bruto_faturas_selecionadas,
    enviar_para_n8n
)

app = FastAPI(title="OCR Web App")

# Serve the static frontend
app.mount("/frontend", StaticFiles(directory="frontend"), name="frontend")

# Serve the index page on the root URL
@app.get("/")
async def root():
    return FileResponse("frontend/index.html")

TEMP_DIR = "temp_uploads"

@app.post("/api/process")
async def process_documents(
    xml_file: UploadFile = File(...),
    faturas: List[UploadFile] = File(...),
    processo: str = Form(...)
):
    try:
        # Create temp directory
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
        for fatura in faturas:
            fatura_path = os.path.join(session_dir, fatura.filename)
            with open(fatura_path, "wb") as buffer:
                shutil.copyfileobj(fatura.file, buffer)
            faturas_paths.append(fatura_path)
            
        # Process XML
        json_planilha = extrair_dados_planilha(xml_path)
        
        # Process Faturas
        json_faturas = extrair_bruto_faturas_selecionadas(faturas_paths)
        
        # Check for errors in faturas
        erros_faturas = [f for f in json_faturas if "erro" in f]
        if erros_faturas:
            print("Erros encontrados nas faturas:", erros_faturas)
            
        # Send to webhook
        webhook_success = enviar_para_n8n(json_planilha, json_faturas, processo)
        
        # Cleanup temp files
        try:
            shutil.rmtree(session_dir)
        except Exception as e:
            print(f"Failed to cleanup {session_dir}: {e}")
            
        return {
            "success": True,
            "webhook_success": webhook_success,
            "message": "Processamento concluído com sucesso.",
            "data": {
                "itens_planilha": len(json_planilha),
                "faturas_processadas": len(json_faturas) - len(erros_faturas),
                "erros": len(erros_faturas)
            }
        }
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
