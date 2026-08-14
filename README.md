# EnterpriseHardwareInventory - Sistema Central de Auditoria & Inventário de Hardware 🖥️📊

O **EnterpriseHardwareInventory** é uma solução completa, modular e de nível empresarial desenvolvida para automatizar o mapeamento, auditoria e gerenciamento de ativos de hardware e conformidade de softwares em infraestruturas baseadas em Windows.

A aplicação adota um modelo de arquitetura desacoplada (Agente-Servidor), comunicando-se por meio de uma API REST baseada em payloads JSON e autenticação via token.

---

## 🚀 Principais Funcionalidades

* **Telemetria Avançada de Hardware:** Extração nativa de especificações diretamente do Registro do Windows (`winreg`) e subprocessos PowerShell, mapeando processador, memória RAM total instalada, fabricante, modelo e identificação do tipo de chassi (Notebook vs. Desktop).
* **Mapeamento Inteligente de Usuários:** Algoritmo proprietário de heurística e scoring capaz de realizar varreduras em perfis locais do Microsoft Outlook, chaves de identidades corporativas e variáveis de domínio para associar a máquina ao colaborador responsável, eliminando falso-positivos de contas genéricas.
* **Auditoria de Segurança e Compliance:** Varredura recursiva de programas instalados com motor de filtragem customizável para otimização de buscas, acompanhado de um módulo de detecção automática de softwares não autorizados ou de risco à governança.
* **Rastreamento de Licenciamento:** Coleta automatizada da chave física original do Windows (Product Key) e diagnóstico do status real de ativação de licenças corporativas do pacote Microsoft Office.
* **Painel Centralizador (Dashboard):** Interface analítica em tempo real com status de conectividade das máquinas (Online/Ausente/Offline), gráficos interativos via Chart.js e tabelas responsivas controladas por DataTables.
* **Portabilidade de Dados:** Motor de exportação que gera relatórios estruturados em planilhas Excel multicamadas utilizando engenharia de dados com Pandas.

---

## 🏗️ Arquitetura do Sistema

```text
📂 EnterpriseHardwareInventory/
├── 📂 agent/                 # Cliente de Coleta Silenciosa e Autônoma
│   ├── agente.py             # Script coletor principal
│   ├── config_agent.example.json
│   └── compilar.bat          # Automação de compilação limpa
├── 📂 server/                # API REST, Inteligência de Dados e Painel Web
│   ├── 📂 templates/
│   │   └── index.html        # Dashboard Bootstrap 5
│   ├── app.py                # Backend Flask e rotas da API
│   └── config_server.example.json
├── .gitignore                # Proteção contra vazamento de credenciais locais
├── instalador.bat            # Automação de implantação em lote no Windows
├── requirements.txt          # Dependências do ecossistema Python
└── README.md

🔒 Segurança e Governança
-- Autenticação por API Key: Todas as requisições de telemetria enviadas pelo agente exigem um cabeçalho HTTP seguro (X-API-Key).

-- Sanitização e ORM: Utilização do SQLAlchemy para prevenção nativa contra ataques de SQL Injection.

-- Isolamento de Credenciais: Arquivos de configuração com senhas e rotas internas (config_agent.json e config_server.json) são isolados via .gitignore para evitar exposição em repositórios públicos.

🛠️ Como Executar o Projeto
1. Iniciando o Servidor (Painel Web)
# Instale as dependências do projeto
pip install -r ../requirements.txt

# Crie seu arquivo de configuração a partir do exemplo
config_server.example.json e config_server.json

# Inicie a aplicação
python app.py

# Acesse pelo link informado
algo como: localhost:5000

# Rode o compilar.bat
ele se encontra na pasta raiz do projeto

# Rodar o programa
lembre-se de manter o instalador.bat na mesma pasta que o agente.exe e config_agente.json na hora da instalação em alguma máquina
