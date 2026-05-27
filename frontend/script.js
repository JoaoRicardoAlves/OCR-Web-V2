document.addEventListener('DOMContentLoaded', () => {
    // Elements
    const uploadForm = document.getElementById('uploadForm');
    const loadingState = document.getElementById('loadingState');
    const successState = document.getElementById('successState');
    const errorState = document.getElementById('errorState');
    const emptyState = document.getElementById('emptyState');
    
    const dropZoneXml = document.getElementById('dropZoneXml');
    const xmlInput = document.getElementById('xmlFile');
    const xmlFileName = document.getElementById('xmlFileName');
    
    const dropZoneFaturas = document.getElementById('dropZoneFaturas');
    const faturasInput = document.getElementById('faturasFiles');
    const faturasFileNames = document.getElementById('faturasFileNames');
    
    const submitBtn = document.getElementById('submitBtn');
    
    // Concurrency Alerts & Actions
    const concurrencyAlert = document.getElementById('concurrencyAlert');
    const forceCancelBtn = document.getElementById('forceCancelBtn');
    const continueActiveBtn = document.getElementById('continueActiveBtn');
    
    // Progress Widget
    const progressAlert = document.getElementById('progressAlert');
    const cancelOcrBtn = document.getElementById('cancelOcrBtn');
    const progressStep = document.getElementById('progressStep');
    const progressFile = document.getElementById('progressFile');
    const progressMsg = document.getElementById('progressMsg');
    const logConsole = document.getElementById('logConsole');

    // Variables to store selected files
    let xmlFile = null;
    let faturasFiles = [];
    let pollingInterval = null;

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
                input.files = e.dataTransfer.files;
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

    // Polling Mechanism
    function startPolling() {
        if (pollingInterval) return;
        pollingInterval = setInterval(checkStatus, 1500);
    }

    function stopPolling() {
        if (pollingInterval) {
            clearInterval(pollingInterval);
            pollingInterval = null;
        }
    }

    async function checkStatus() {
        try {
            const response = await fetch('/api/status');
            if (!response.ok) return;
            const state = await response.json();
            updateUIWithState(state);
        } catch (err) {
            console.error("Erro ao verificar status:", err);
        }
    }

    function updateUIWithState(state) {
        const status = state.status;

        if (status === "idle") {
            stopPolling();
            progressAlert.classList.add('hidden');
            concurrencyAlert.classList.add('hidden');
            uploadForm.classList.remove('hidden');
            checkReady();
            return;
        }

        if (status === "running") {
            // Non-blocking progress display
            uploadForm.classList.add('hidden');
            loadingState.classList.add('hidden');
            successState.classList.add('hidden');
            errorState.classList.add('hidden');
            emptyState.classList.add('hidden');
            concurrencyAlert.classList.add('hidden');

            progressAlert.classList.remove('hidden');
            cancelOcrBtn.disabled = false;
            cancelOcrBtn.innerHTML = '<i data-lucide="x"></i> Finalizar execução';

            progressStep.textContent = state.current_step || "Processando...";
            progressFile.textContent = state.current_file || "-";
            progressMsg.textContent = state.message || "Executando OCR em segundo plano...";
            
            // Add logs to console!
            updateLogConsole(state.logs);

            startPolling();
            lucide.createIcons();
            return;
        }

        if (status === "cancelling") {
            uploadForm.classList.add('hidden');
            progressAlert.classList.remove('hidden');
            cancelOcrBtn.disabled = true;
            cancelOcrBtn.innerHTML = '<i data-lucide="loader"></i> Cancelando...';
            
            progressStep.textContent = "Cancelamento";
            progressFile.textContent = "-";
            progressMsg.textContent = "Cancelando execução atual. Por favor, aguarde...";
            
            // Add logs to console!
            updateLogConsole(state.logs);

            startPolling();
            lucide.createIcons();
            return;
        }

        if (status === "cancelled") {
            stopPolling();
            progressAlert.classList.add('hidden');
            concurrencyAlert.classList.add('hidden');
            uploadForm.classList.add('hidden');
            successState.classList.add('hidden');
            emptyState.classList.add('hidden');

            errorState.classList.remove('hidden');
            document.getElementById('errorText').textContent = "A execução de OCR foi cancelada pelo usuário.";
            return;
        }

        if (status === "completed") {
            stopPolling();
            progressAlert.classList.add('hidden');
            concurrencyAlert.classList.add('hidden');
            uploadForm.classList.add('hidden');
            
            const results = state.results;
            if (results && results.empty_result) {
                // Empty state warning
                successState.classList.add('hidden');
                errorState.classList.add('hidden');
                emptyState.classList.remove('hidden');
            } else if (results) {
                // Populate Success Stats
                emptyState.classList.add('hidden');
                errorState.classList.add('hidden');
                successState.classList.remove('hidden');
                
                document.getElementById('statPlanilha').textContent = results.data.itens_planilha;
                document.getElementById('statFaturas').textContent = results.data.faturas_processadas;
                
                const webhookStatusText = document.getElementById('webhookStatusText');
                if (results.webhook_success) {
                    webhookStatusText.textContent = "Dados enviados com sucesso para o Webhook (n8n).";
                    webhookStatusText.className = "status-text success";
                } else {
                    webhookStatusText.textContent = "Processamento concluído, mas falha ao enviar para o Webhook (n8n).";
                    webhookStatusText.className = "status-text error";
                }
            }
            return;
        }

        if (status === "failed") {
            stopPolling();
            progressAlert.classList.add('hidden');
            concurrencyAlert.classList.add('hidden');
            uploadForm.classList.add('hidden');
            successState.classList.add('hidden');
            emptyState.classList.add('hidden');

            errorState.classList.remove('hidden');
            document.getElementById('errorText').textContent = state.message || "Ocorreu um erro inesperado durante o processamento.";
            return;
        }
    }

    // Form Submit (Start OCR)
    uploadForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (!xmlFile || faturasFiles.length === 0) return;

        const processoInput = document.getElementById('processoInput').value;
        const formData = new FormData();
        formData.append('processo', processoInput);
        formData.append('xml_file', xmlFile);
        
        faturasFiles.forEach(f => {
            formData.append('faturas', f);
        });

        // Temporarily disable form elements to avoid duplicate clicks
        submitBtn.disabled = true;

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
            
            if (data.already_running) {
                // Show Concurrency Choice Alert
                concurrencyAlert.classList.remove('hidden');
                submitBtn.disabled = false;
                window.scrollTo({ top: 0, behavior: 'smooth' });
                lucide.createIcons();
            } else if (data.success) {
                // Start polling background task
                startPolling();
            }
        } catch (error) {
            console.error(error);
            submitBtn.disabled = false;
            uploadForm.classList.add('hidden');
            errorState.classList.remove('hidden');
            document.getElementById('errorText').textContent = error.message || "Ocorreu um erro inesperado.";
        }
    });

    // Cancellation buttons triggers
    cancelOcrBtn.addEventListener('click', cancelCurrentOcr);
    forceCancelBtn.addEventListener('click', async () => {
        concurrencyAlert.classList.add('hidden');
        await cancelCurrentOcr();
    });

    async function cancelCurrentOcr() {
        try {
            cancelOcrBtn.disabled = true;
            cancelOcrBtn.innerHTML = '<i data-lucide="loader"></i> Cancelando...';
            lucide.createIcons();

            await fetch('/api/cancel', { method: 'POST' });
            checkStatus(); // Immediately update view
        } catch (err) {
            console.error("Falha ao cancelar:", err);
        }
    }

    // Continue tracking button
    continueActiveBtn.addEventListener('click', () => {
        concurrencyAlert.classList.add('hidden');
        startPolling();
    });

    // Reset / Retry handlers
    document.getElementById('resetBtn').addEventListener('click', resetAndRestart);
    document.getElementById('retryBtn').addEventListener('click', resetAndRestart);
    document.getElementById('emptyResetBtn').addEventListener('click', resetAndRestart);

    async function resetAndRestart() {
        try {
            // Reset status in backend
            await fetch('/api/reset', { method: 'POST' });
            
            // Reset local DOM variables
            xmlFile = null;
            faturasFiles = [];
            
            uploadForm.reset();
            xmlFileName.textContent = 'Nenhum arquivo selecionado';
            xmlFileName.style.color = 'var(--accent-1)';
            faturasFileNames.textContent = 'Nenhum arquivo selecionado';
            faturasFileNames.style.color = 'var(--accent-1)';
            submitBtn.disabled = true;

            // Switch Views
            successState.classList.add('hidden');
            errorState.classList.add('hidden');
            emptyState.classList.add('hidden');
            progressAlert.classList.add('hidden');
            concurrencyAlert.classList.add('hidden');
            
            uploadForm.classList.remove('hidden');
        } catch (err) {
            console.error("Falha ao resetar:", err);
        }
    }

    // Update log console elements
    function updateLogConsole(logs) {
        if (!logConsole) return;
        if (!logs || logs.length === 0) {
            logConsole.innerHTML = '<span class="log-line empty">Aguardando logs...</span>';
            return;
        }
        
        let html = '';
        logs.forEach(l => {
            const levelClass = l.level.toLowerCase(); // info, warning, error
            html += `<div class="log-line ${levelClass}"><span class="log-time">[${l.timestamp}]</span>${l.message}</div>`;
        });
        logConsole.innerHTML = html;
        
        // Auto scroll to bottom
        logConsole.scrollTop = logConsole.scrollHeight;
    }

    // Check active status when page first loads to recover state
    async function checkActiveStatus() {
        try {
            const response = await fetch('/api/status');
            if (response.ok) {
                const state = await response.json();
                if (state.status !== "idle") {
                    updateUIWithState(state);
                }
            }
        } catch (err) {
            console.error("Falha ao verificar status inicial:", err);
        }
    }

    checkActiveStatus();
});
