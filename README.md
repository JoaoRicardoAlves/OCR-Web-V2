# OCR Web - Processamento Inteligente de Documentos

Este é um aplicativo web desenvolvido para a **Internacional Serviços Aduaneiros** que automatiza a leitura de planilhas XML e realiza OCR (Reconhecimento Óptico de Caracteres) em faturas/documentos digitalizados (PDFs ou imagens). Os dados consolidados são automaticamente estruturados e enviados para uma esteira de automação no **n8n**.

---

## 🚀 Funcionalidades

- **Extração de Planilhas XML:** Lê e interpreta arquivos XML estruturados em formato Excel, limpando códigos de referência, consolidando quantidades, valores e pesos agrupados por item.
- **OCR de Faturas:** Realiza leitura automatizada em documentos nos formatos **PDF, PNG, JPG e JPEG** extraindo todo o conteúdo textual.
- **Integração com n8n (Webhook):** Consolida as informações da planilha e o conteúdo textual extraído das faturas em um único JSON estruturado e envia diretamente para o webhook do n8n para continuidade dos processos aduaneiros.
- **Interface Moderna e Responsiva:** Interface SPA (Single Page Application) limpa e focada na experiência do usuário, construída com HTML5, CSS customizado e componentes interativos.

---

## 📂 Estrutura do Projeto

```text
OCR-WEB/
│
├── backend/                  # Código fonte do servidor web (FastAPI)
│   ├── main.py               # Definição das rotas API e servidor
│   └── processor.py          # Lógica de extração de dados e processamento OCR
│
├── frontend/                 # Arquivos estáticos do painel do usuário
│   ├── index.html            # Estrutura principal da tela
│   ├── style.css             # Estilização corporativa moderna
│   ├── script.js             # Lógica de validações, drag-and-drop e consumo da API
│   └── logo.png              # Identidade visual corporativa
│
├── temp_uploads/             # Pasta temporária para armazenamento local de arquivos em processamento
├── Dockerfile                # Configuração para empacotamento da aplicação
├── docker-compose.yml        # Orquestração do container local
├── pyproject.toml            # Dependências e metadados do projeto Python (gerenciado pelo uv)
├── uv.lock                   # Lockfile determinístico das dependências do Python
└── README.md                 # Instruções de configuração e uso
```

---

## 🛠️ Pré-requisitos e Dependências

Para rodar o projeto localmente (fora de containers) no Windows, é necessário instalar as seguintes ferramentas externas utilizadas no processamento de imagens e PDFs:

1. **Tesseract-OCR:**
   - O aplicativo necessita do executável do Tesseract instalado.
   - Caminho padrão configurado no Windows: `C:\Arquivos de Programas\Tesseract-OCR\tesseract.exe`
   - Certifique-se de instalar o pacote de idioma em português (`por.traineddata`).

2. **Poppler:**
   - Necessário para converter páginas de PDFs em imagens legíveis pelo Tesseract.
   - Caminho padrão configurado no Windows: `C:\poppler-25.12.0\Library\bin`

3. **Gerenciador Python (uv):**
   - Recomendamos o uso do **uv** para gerenciar dependências de forma extremamente veloz.

---

## 💻 Como Executar o Projeto

Você tem duas formas de rodar a aplicação em seu ambiente:

### Método 1: Execução Local Direta (Recomendado para Desenvolvimento)

Se você já possui o `Tesseract-OCR` e `Poppler` instalados nos caminhos padrões descritos acima:

1. Sincronize e crie o ambiente virtual com as dependências do Python:
   ```bash
   uv sync
   ```
2. Inicialize o servidor com recarregamento em tempo real (hot-reload):
   ```bash
   uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
   ```
3. Acesse a aplicação no seu navegador: [http://localhost:8000](http://localhost:8000)

### Método 2: Execução com Docker (Tudo-em-Um)

O Docker empacota automaticamente todas as dependências do sistema necessárias (`tesseract-ocr`, `poppler-utils` e pacotes de idioma), dispensando a necessidade de instalá-las no seu Windows.

1. Suba o container com o Docker Compose:
   ```bash
   docker compose up --build -d
   ```
2. Acesse a aplicação no seu navegador: [http://localhost:8000](http://localhost:8000)
3. Para parar o container quando terminar:
   ```bash
   docker compose down
   ```

---

## ⚙️ Configurações e Variáveis de Ambiente

As configurações de ambiente podem ser ajustadas no arquivo `backend/processor.py` ou passadas como variáveis de ambiente (especialmente via Docker):

- `WEBHOOK_URL`: A URL do webhook do n8n que receberá o JSON consolidado.
- `POPPLER_PATH`: Caminho da biblioteca Poppler no Windows.
- `TESSERACT_CMD`: Caminho do executável do Tesseract no Windows.
