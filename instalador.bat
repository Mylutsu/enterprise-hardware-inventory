@echo off
:: Define a codificacao do console para UTF-8 para evitar caracteres quebrados
chcp 65001 > nul

echo =====================================================================
echo           INSTALADOR AUTOMÁTICO DO AGENTE DE INVENTÁRIO
echo =====================================================================
echo.

:: -------------------------------------------------------------------------
:: PASSO 1: VERIFICAÇÃO DE PRIVILÉGIOS ADMINISTRATIVOS
:: -------------------------------------------------------------------------
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERRO] Este instalador precisa de privilégios de Administrador!
    echo.
    echo -- COMO RESOLVER:
    echo 1. Clique com o botão direito no arquivo 'instalador.bat'
    echo 2. Selecione a opção "Executar como Administrador"
    echo.
    pause
    exit /b
)

:: -------------------------------------------------------------------------
:: PASSO 2: CONFIGURAÇÃO DE DIRETÓRIOS E COMPONENTES
:: -------------------------------------------------------------------------
set "PASTA_DESTINO=C:\TI_Inventario"
set "NOME_AGENTE=agente.exe"
set "NOME_CONFIG=config_agent.json"
set "CAMINHO_ORIGEM_EXE=%~dp0%NOME_AGENTE%"
set "CAMINHO_ORIGEM_CFG=%~dp0%NOME_CONFIG%"
set "CAMINHO_DESTINO_EXE=%PASTA_DESTINO%\%NOME_AGENTE%"
set "CAMINHO_DESTINO_CFG=%PASTA_DESTINO%\%NOME_CONFIG%"

echo [1/5] Procurando pelos arquivos do agente...
if not exist "%CAMINHO_ORIGEM_EXE%" (
    echo [ERRO] O arquivo '%NOME_AGENTE%' não foi encontrado nesta pasta!
    pause
    exit /b
)
if not exist "%CAMINHO_ORIGEM_CFG%" (
    echo [ERRO] O arquivo '%NOME_CONFIG%' não foi encontrado nesta pasta!
    echo Certifique-se de que o JSON de configuração está ao lado deste .bat.
    pause
    exit /b
)
echo -- Componentes localizados com sucesso.
echo.

:: -------------------------------------------------------------------------
:: PASSO 3: CRIAÇÃO DA PASTA CORPORATIVA NO DISCO LOCAL (C:)
:: -------------------------------------------------------------------------
echo [2/5] Preparando diretório definitivo...
if not exist "%PASTA_DESTINO%" (
    mkdir "%PASTA_DESTINO%"
    echo -- Pasta criada com sucesso: %PASTA_DESTINO%
) else (
    echo -- A pasta %PASTA_DESTINO% já existe no sistema.
)
echo.

:: -------------------------------------------------------------------------
:: PASSO 4: COPIA SEGURA DOS ARQUIVOS
:: -------------------------------------------------------------------------
echo [3/5] Copiando os arquivos para a pasta segura...
copy /Y "%CAMINHO_ORIGEM_EXE%" "%CAMINHO_DESTINO_EXE%" > nul
copy /Y "%CAMINHO_ORIGEM_CFG%" "%CAMINHO_DESTINO_CFG%" > nul
if %errorLevel% neq 0 (
    echo [ERRO] Falha crítica ao tentar copiar os arquivos para %PASTA_DESTINO%.
    pause
    exit /b
)
echo -- Executável e arquivo de configuração copiados com sucesso.
echo.

:: -------------------------------------------------------------------------
:: PASSO 5: CONFIGURAÇÃO DO AGENDADOR DE TAREFAS DO WINDOWS
:: -------------------------------------------------------------------------
echo [4/5] Configurando inicialização automática silenciosa...

:: Remove a tarefa anterior caso ela já exista (evita duplicidade)
schtasks /delete /tn "TI_Inventario_Agente" /f >nul 2>&1

:: Cria a nova tarefa agendada para rodar ao fazer logon de qualquer usuário
schtasks /create /tn "TI_Inventario_Agente" /tr "\"%CAMINHO_DESTINO_EXE%\"" /sc ONLOGON /rl LIMITED /f > nul

if %errorLevel% eq 0 (
    echo -- Tarefa agendada "TI_Inventario_Agente" cadastrada com sucesso!
    echo.
    echo =====================================================================
    echo                   IMPLEMENTAÇÃO CONCLUÍDA!
    echo =====================================================================
    echo  [v] Diretório definitivo:  %PASTA_DESTINO%
    echo  [v] Executável instalado:  %CAMINHO_DESTINO_EXE%
    echo  [v] Configuração ativa:    %CAMINHO_DESTINO_CFG%
    echo  [v] Inicialização:         Automática ao fazer logon do colaborador.
    echo.
    echo O agente executará de forma silenciosa no próximo boot desta máquina.
    echo =====================================================================
) else (
    echo [ERRO] Falha ao registrar a tarefa no Agendador do Windows.
)

echo.
pause