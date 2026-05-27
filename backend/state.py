import threading
import uuid
from datetime import datetime

class OCRJobState:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(OCRJobState, cls).__new__(cls)
                cls._instance._initialize()
            return cls._instance

    def _initialize(self):
        self.state_lock = threading.Lock()
        self.job_id = None
        self.status = "idle"  # idle, running, cancelling, cancelled, completed, failed
        self.start_time = None
        self.current_file = ""
        self.current_step = ""
        self.message = ""
        self.can_cancel = True
        self.results = {}
        self.cancel_requested = False
        self.logs = []

    def start(self, files_list=None):
        with self.state_lock:
            self.job_id = str(uuid.uuid4())
            self.status = "running"
            self.start_time = datetime.now().isoformat()
            self.current_file = files_list[0] if files_list else ""
            self.current_step = "Iniciando processamento"
            self.message = "Inicializando os arquivos para OCR."
            self.can_cancel = True
            self.results = {}
            self.cancel_requested = False
            self.logs = []

    def add_log(self, message, level="INFO"):
        with self.state_lock:
            self.logs.append({
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "level": level.upper(),
                "message": message
            })


    def update(self, current_file=None, current_step=None, message=None, status=None):
        with self.state_lock:
            if status:
                self.status = status
            if current_file is not None:
                self.current_file = current_file
            if current_step is not None:
                self.current_step = current_step
            if message is not None:
                self.message = message

    def request_cancel(self):
        with self.state_lock:
            if self.status == "running":
                self.status = "cancelling"
                self.cancel_requested = True
                self.message = "Cancelamento solicitado pelo usuário. Interrompendo execuções..."

    def complete(self, results):
        with self.state_lock:
            self.status = "completed"
            self.current_file = ""
            self.current_step = "Concluído"
            self.message = "Extração concluída com sucesso."
            self.results = results
            self.cancel_requested = False

    def fail(self, error_message):
        with self.state_lock:
            self.status = "failed"
            self.current_file = ""
            self.current_step = "Falha"
            self.message = error_message
            self.cancel_requested = False

    def cancel_complete(self):
        with self.state_lock:
            self.status = "cancelled"
            self.current_file = ""
            self.current_step = "Cancelado"
            self.message = "A execução do OCR foi finalizada e cancelada pelo usuário."
            self.cancel_requested = False

    def reset(self):
        with self.state_lock:
            self.job_id = None
            self.status = "idle"
            self.start_time = None
            self.current_file = ""
            self.current_step = ""
            self.message = ""
            self.can_cancel = True
            self.results = {}
            self.cancel_requested = False

    def get_state_dict(self):
        with self.state_lock:
            return {
                "job_id": self.job_id,
                "status": self.status,
                "start_time": self.start_time,
                "current_file": self.current_file,
                "current_step": self.current_step,
                "message": self.message,
                "can_cancel": self.can_cancel,
                "results": self.results,
                "cancel_requested": self.cancel_requested,
                "logs": self.logs
            }


ocr_job_state = OCRJobState()
