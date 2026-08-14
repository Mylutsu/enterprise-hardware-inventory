@echo off
echo ===================================================
echo   Compilando o Agente de TI (Modo Limpo)
echo ===================================================

:: 1. Executa o PyInstaller com a flag --clean
python -m PyInstaller --noconsole --onefile --clean agente.py

:: 2. Move o executavel da pasta 'dist' para a raiz da pasta 'agent'
if exist dist\agente.exe (
    move /y dist\agente.exe .
)

:: 3. Realiza a faxina das pastas e arquivos temporarios
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist agente.spec del /f /q agente.spec

echo ===================================================
echo   Compilacao concluida com sucesso!
echo   Arquivo 'agente.exe' gerado e pasta limpa.
echo ===================================================
pause