# Use a imagem oficial do uv para Python 3.11
FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim

# Instala dependências do sistema para OCR e processamento de PDF
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-por \
    poppler-utils \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

# Define o diretório de trabalho
WORKDIR /app

# Ativa a compilação de bytecode para performance
ENV UV_COMPILE_BYTECODE=1

# Copia os arquivos de projeto
COPY pyproject.toml uv.lock ./

# Instala as dependências usando o lockfile
RUN uv sync --frozen --no-dev

# Copia o restante da aplicação
COPY . .

# Expõe a porta 8000
EXPOSE 8000

# Variáveis de ambiente padrão para o Docker
ENV POPPLER_PATH=""
ENV TESSERACT_CMD="tesseract"

# Comando para rodar a aplicação
CMD ["uv", "run", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
