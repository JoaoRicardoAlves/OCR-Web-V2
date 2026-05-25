document.addEventListener('DOMContentLoaded', () => {
    // Elements
    const uploadForm = document.getElementById('uploadForm');
    const loadingState = document.getElementById('loadingState');
    const successState = document.getElementById('successState');
    const errorState = document.getElementById('errorState');
    
    const dropZoneXml = document.getElementById('dropZoneXml');
    const xmlInput = document.getElementById('xmlFile');
    const xmlFileName = document.getElementById('xmlFileName');
    
    const dropZoneFaturas = document.getElementById('dropZoneFaturas');
    const faturasInput = document.getElementById('faturasFiles');
    const faturasFileNames = document.getElementById('faturasFileNames');
    
    const submitBtn = document.getElementById('submitBtn');
    
    // Variables to store selected files
    let xmlFile = null;
    let faturasFiles = [];

    // Helper: Setup Drop Zone
    function setupDropZone(dropZone, input, isMultiple, onFilesSelected) {
        dropZone.addEventListener('click', () => input.click());

        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.classList.add('dragover');
        });

        dropZone.addEventListener('dragleave', (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
        });

        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
            
            if (e.dataTransfer.files.length > 0) {
                if (!isMultiple) {
                    input.files = e.dataTransfer.files;
                } else {
                    // For multiple, we just use the data transfer files
                    input.files = e.dataTransfer.files;
                }
                onFilesSelected(e.dataTransfer.files);
            }
        });

        input.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                onFilesSelected(e.target.files);
            }
        });
    }

    // Setup XML Zone
    setupDropZone(dropZoneXml, xmlInput, false, (files) => {
        if (files[0] && files[0].name.toLowerCase().endsWith('.xml')) {
            xmlFile = files[0];
            xmlFileName.textContent = xmlFile.name;
            xmlFileName.style.color = 'var(--success)';
            checkReady();
        } else {
            alert('Por favor, selecione um arquivo XML válido.');
            xmlInput.value = '';
        }
    });

    // Setup Faturas Zone
    setupDropZone(dropZoneFaturas, faturasInput, true, (files) => {
        const validFiles = Array.from(files).filter(f => 
            f.name.toLowerCase().match(/\.(pdf|png|jpg|jpeg)$/)
        );
        
        if (validFiles.length > 0) {
            faturasFiles = validFiles;
            faturasFileNames.textContent = `${validFiles.length} arquivo(s) selecionado(s)`;
            faturasFileNames.style.color = 'var(--success)';
            
            // Need to set dataTransfer if dropped to input.files (done automatically by browser for drag&drop sometimes, but let's trust our variable)
            checkReady();
        } else {
            alert('Por favor, selecione arquivos válidos (PDF, PNG, JPG).');
            faturasInput.value = '';
        }
    });

    function checkReady() {
        if (xmlFile && faturasFiles.length > 0) {
            submitBtn.disabled = false;
        } else {
            submitBtn.disabled = true;
        }
    }

    // Form Submit
    uploadForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        if (!xmlFile || faturasFiles.length === 0) return;

        // Show Loading
        uploadForm.classList.add('hidden');
        loadingState.classList.remove('hidden');

        const processoInput = document.getElementById('processoInput').value;

        const formData = new FormData();
        formData.append('processo', processoInput);
        formData.append('xml_file', xmlFile);
        
        // Append faturas
        faturasFiles.forEach(f => {
            formData.append('faturas', f);
        });

        try {
            const response = await fetch('/api/process', {
                method: 'POST',
                body: formData
            });

            if (!response.ok) {
                const errData = await response.json().catch(() => ({}));
                throw new Error(errData.detail || `Erro no servidor: ${response.status}`);
            }

            const data = await response.json();
            
            // Show Success
            loadingState.classList.add('hidden');
            successState.classList.remove('hidden');
            
            document.getElementById('statPlanilha').textContent = data.data.itens_planilha;
            document.getElementById('statFaturas').textContent = data.data.faturas_processadas;
            
            const webhookStatusText = document.getElementById('webhookStatusText');
            if (data.webhook_success) {
                webhookStatusText.textContent = "Dados enviados com sucesso para o Webhook (n8n).";
                webhookStatusText.className = "status-text success";
            } else {
                webhookStatusText.textContent = "Processamento concluído, mas falha ao enviar para o Webhook (n8n).";
                webhookStatusText.className = "status-text error";
            }

        } catch (error) {
            console.error(error);
            loadingState.classList.add('hidden');
            errorState.classList.remove('hidden');
            document.getElementById('errorText').textContent = error.message || "Ocorreu um erro inesperado durante o processamento.";
        }
    });

    // Reset logic
    document.getElementById('resetBtn').addEventListener('click', resetApp);
    document.getElementById('retryBtn').addEventListener('click', resetApp);

    function resetApp() {
        // Reset variables
        xmlFile = null;
        faturasFiles = [];
        
        // Reset DOM
        uploadForm.reset();
        xmlFileName.textContent = 'Nenhum arquivo selecionado';
        xmlFileName.style.color = 'var(--accent-1)';
        faturasFileNames.textContent = 'Nenhum arquivo selecionado';
        faturasFileNames.style.color = 'var(--accent-1)';
        submitBtn.disabled = true;

        // Switch Views
        successState.classList.add('hidden');
        errorState.classList.add('hidden');
        uploadForm.classList.remove('hidden');
    }
});
