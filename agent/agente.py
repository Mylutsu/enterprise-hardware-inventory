import platform
import socket
import subprocess
import json
import winreg  # Biblioteca nativa do Windows
import sys
import os
import re  # Importado para extração cirúrgica de e-mails via Regex
import getpass
import urllib.request
import time

# Caminho para o arquivo de configuração no mesmo diretório do script ou executável compilado
BASE_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config_agent.json")

# Configurações padrão caso o arquivo config_agent.json não exista
CONFIG = {
    "servidor_url": "http://localhost:5000/api/inventario",
    "api_key": "",
    "timeout_requisicao": 10,
    "domain_prioritario": "local.com.br"
}

if os.path.exists(CONFIG_PATH):
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            CONFIG.update(json.load(f))
    except Exception as e:
        print(f"Erro ao ler config_agent.json, usando padrões: {e}")

def obter_memoria_ram():
    """Coleta o total de memória RAM instalada no sistema e converte para GB."""
    try:
        comando = 'powershell -Command "(Get-CimInstance Win32_PhysicalMemory | Measure-Object -Property Capacity -Sum).Sum"'
        resultado = subprocess.check_output(comando, shell=True).decode('utf-8').strip()
        
        if resultado.isdigit():
            bytes_ram = int(resultado)
            gb_ram = round(bytes_ram / (1024**3))
            return f"{gb_ram} GB"
    except Exception:
        pass
    return "Não identificado"


def obter_dados_registro():
    """Lê fabricante, modelo e processador diretamente do Registro do Windows."""
    dados = {
        "fabricante": "Desconhecido",
        "modelo": "Desconhecido",
        "processador": "Desconhecido"
    }
    
    try:
        chave_bios = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS")
        try:
            dados["fabricante"], _ = winreg.QueryValueEx(chave_bios, "SystemManufacturer")
            dados["fabricante"] = dados["fabricante"].strip()
        except FileNotFoundError:
            pass
            
        try:
            dados["modelo"], _ = winreg.QueryValueEx(chave_bios, "SystemProductName")
            dados["modelo"] = dados["modelo"].strip()
        except FileNotFoundError:
            pass
        winreg.CloseKey(chave_bios)
    except Exception:
        pass

    try:
        chave_cpu = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        try:
            dados["processador"], _ = winreg.QueryValueEx(chave_cpu, "ProcessorNameString")
            dados["processador"] = dados["processador"].strip()
        except FileNotFoundError:
            pass
        winreg.CloseKey(chave_cpu)
    except Exception:
        pass

    return dados


def obter_tipo_dispositivo(modelo):
    """Descobre se o computador é um Desktop ou Notebook direto da placa-mãe."""
    codigos_portateis = [8, 9, 10, 11, 12, 14]
    
    try:
        comando_ps = "powershell -Command '(Get-CimInstance Win32_SystemEnclosure).ChassisTypes'"
        resultado = subprocess.check_output(comando_ps, shell=True).decode('utf-8').strip()
        numeros = [int(s) for s in resultado.replace('{', '').replace('}', '').replace(',', ' ').split() if s.isdigit()]
        if numeros:
            chassis_id = numeros[0]
            if chassis_id in codigos_portateis:
                return "Notebook"
            else:
                return "Desktop"
    except Exception:
        pass

    termos_notebook = [
        "notebook", "laptop", "latitude", "thinkpad", "book", 
        "inspiron", "vostro", "aspire", "ideapad", "probook", "zenbook"
    ]
    if any(termo in modelo.lower() for termo in termos_notebook):
        return "Notebook"
        
    return "Desktop"


def obter_softwares_instalados():
    """Varre as chaves do Registro do Windows e retorna todos os softwares instalados."""
    caminhos_registro = [
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        r"SOFTWARE\Wow6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
    ]
    
    lista_softwares = []
    
    for caminho in caminhos_registro:
        try:
            chave_raiz = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, caminho)
            quantidade_subchaves = winreg.QueryInfoKey(chave_raiz)[0]
            
            for i in range(quantidade_subchaves):
                try:
                    nome_subchave = winreg.EnumKey(chave_raiz, i)
                    subchave = winreg.OpenKey(chave_raiz, nome_subchave)
                    
                    try:
                        nome_exibicao, _ = winreg.QueryValueEx(subchave, "DisplayName")
                        try:
                            versao_exibicao, _ = winreg.QueryValueEx(subchave, "DisplayVersion")
                        except FileNotFoundError:
                            versao_exibicao = "Desconhecida"
                        
                        if nome_exibicao:
                            lista_softwares.append({
                                "nome": nome_exibicao.strip(),
                                "versao": versao_exibicao.strip()
                            })
                            
                    except FileNotFoundError:
                        pass
                    finally:
                        subchave.Close()
                except Exception:
                    continue
            chave_raiz.Close()
        except Exception:
            continue
            
    softwares_unicos = {sw['nome']: sw for sw in lista_softwares if sw['nome']}.values()
    return sorted(list(softwares_unicos), key=lambda x: x['nome'])


def extrair_email_valido(texto):
    """Usa expressões regulares para localizar um formato de e-mail válido 
    e limpa sufixos residuais de arquivos de dados (.ost / .pst).
    """
    padrao_email = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
    match = re.findall(padrao_email, texto)
    if match:
        email = match[0].lower().strip()
        
        if email.endswith('.ost'):
            email = email[:-4]
        if email.endswith('.pst'):
            email = email[:-4]
            
        return email
    return None


def buscar_emails_registro_recursivo(chave_raiz, subkey_path, emails_set):
    """Varre recursivamente chaves do registro em busca de e-mails em strings ou binários (Profiles do Outlook)."""
    try:
        chave = winreg.OpenKey(chave_raiz, subkey_path)
    except Exception:
        return

    try:
        i = 0
        while True:
            nome, valor, tipo = winreg.EnumValue(chave, i)
            if isinstance(valor, str) and "@" in valor:
                email = extrair_email_valido(valor)
                if email:
                    emails_set.add(email)
            elif isinstance(valor, bytes):
                for codificacao in ['utf-16le', 'utf-8', 'ascii']:
                    try:
                        texto = valor.decode(codificacao, errors='ignore').strip()
                        if "@" in texto:
                            email = extrair_email_valido(texto)
                            if email:
                                emails_set.add(email)
                                break
                    except Exception:
                        continue
            i += 1
    except OSError:
        pass

    try:
        i = 0
        while True:
            nome_sub = winreg.EnumKey(chave, i)
            buscar_emails_registro_recursivo(chave_raiz, f"{subkey_path}\\{nome_sub}", emails_set)
            i += 1
    except OSError:
        pass

    winreg.CloseKey(chave)


def obter_email_office():
    """Varre o Registro do Windows em múltiplas camadas para localizar e-mails 
    do ecossistema Office/Outlook, aplicando pesos de prioridade corporativa.
    """
    emails_encontrados = set()

    caminhos_identity = [
        r"Software\Microsoft\IdentityCRL\UserExtendedProperties",
        r"Software\Microsoft\IdentityCRL\Users"
    ]
    for caminho in caminhos_identity:
        try:
            chave = winreg.OpenKey(winreg.HKEY_CURRENT_USER, caminho)
            qtd_subchaves = winreg.QueryInfoKey(chave)[0]
            for i in range(qtd_subchaves):
                nome_sub = winreg.EnumKey(chave, i)
                if "@" in nome_sub:
                    email = extrair_email_valido(nome_sub)
                    if email:
                        emails_encontrados.add(email)
            winreg.CloseKey(chave)
        except Exception:
            pass

    try:
        chave_pictures = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\AccountPictures")
        for i in range(winreg.QueryInfoKey(chave_pictures)[1]):
            nome_val, val, _ = winreg.EnumValue(chave_pictures, i)
            if isinstance(val, str) and "@" in val:
                email = extrair_email_valido(val)
                if email:
                    emails_encontrados.add(email)
        winreg.CloseKey(chave_pictures)
    except Exception:
        pass

    caminhos_office = [
        r"Software\Microsoft\Office\16.0\Common\Identity\Identities",
        r"Software\Microsoft\Office\15.0\Common\Identity\Identities"
    ]
    for caminho in caminhos_office:
        try:
            chave_raiz = winreg.OpenKey(winreg.HKEY_CURRENT_USER, caminho)
            for i in range(winreg.QueryInfoKey(chave_raiz)[0]):
                nome_subchave = winreg.EnumKey(chave_raiz, i)
                subchave = winreg.OpenKey(chave_raiz, nome_subchave)
                try:
                    email_raw, _ = winreg.QueryValueEx(subchave, "EmailAddress")
                    if email_raw:
                        email = extrair_email_valido(email_raw)
                        if email:
                            emails_encontrados.add(email)
                except FileNotFoundError:
                    pass
                finally:
                    subchave.Close()
            chave_raiz.Close()
        except Exception:
            continue

    perfis_caminhos = [
        r"Software\Microsoft\Office\16.0\Outlook\Profiles",
        r"Software\Microsoft\Office\15.0\Outlook\Profiles",
        r"Software\Microsoft\Office\14.0\Outlook\Profiles",
        r"Software\Microsoft\Windows NT\CurrentVersion\Windows Messaging Subsystem\Profiles"
    ]
    for caminho in perfis_caminhos:
        buscar_emails_registro_recursivo(winreg.HKEY_CURRENT_USER, caminho, emails_encontrados)

    try:
        resultado = subprocess.check_output("whoami /upn", shell=True, stderr=subprocess.DEVNULL).decode('utf-8', errors='ignore').strip()
        email = extrair_email_valido(resultado)
        if email:
            emails_encontrados.add(email)
    except Exception:
        pass

    EMAILS_GENERICOS = ["ti@", "suporte@", "comercial@", "contato@", "financeiro@", "vendas@", "admin@", "helpdesk@", "noreply@", "no-reply@"]

    if not emails_encontrados:
        return "Não identificado"

    lista_emails = list(emails_encontrados)

    def calcular_peso_email(email):
        peso = 0
        dominio_alvo = CONFIG.get("domain_prioritario", "local.com.br")
        if email.endswith(f"@{dominio_alvo}"):
            peso += 100
            
        if any(email.startswith(gen) for gen in EMAILS_GENERICOS):
            peso -= 50
            
        prefixo = email.split("@")[0]
        if "." in prefixo or "_" in prefixo:
            peso += 10
            
        try:
            usuario_windows = getpass.getuser().lower()
            if usuario_windows in prefixo or prefixo in usuario_windows:
                peso += 30
        except Exception:
            pass
            
        return peso

    lista_emails.sort(key=calcular_peso_email, reverse=True)
    return lista_emails[0]


def coletar_chave_windows():
    """Tenta coletar a chave do Windows usando múltiplos métodos isolados."""
    try:
        cmd_ps = "powershell -Command \"(Get-CimInstance -ClassName SoftwareLicensingService).OA3xOriginalProductKey\""
        chave = subprocess.check_output(cmd_ps, shell=True, text=True, errors='ignore').strip()
        if chave and len(chave) == 29:
            return chave
    except Exception:
        pass

    try:
        caminho_reg = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\SoftwareProtectionPlatform"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, caminho_reg) as chave_reg:
            valor, _ = winreg.QueryValueEx(chave_reg, "BackupProductKeyDefault")
            if valor and len(valor.strip()) == 29:
                return valor.strip()
    except Exception:
        pass

    try:
        cmd_bios = "wmic path softwarelicensingservice get OA3xOriginalProductKey"
        saida = subprocess.check_output(cmd_bios, shell=True, text=True, errors='ignore')
        chave = saida.replace("OA3xOriginalProductKey", "").strip()
        if chave and len(chave) == 29:
            return chave
    except Exception:
        pass

    return "Chave não localizada"

    
def coletar_status_office():
    """Varre as pastas do sistema procurando o script oficial para extrair a licença do Office."""
    caminhos_office = [
        r"C:\Program Files\Microsoft Office\root\Office16\ospp.vbs",
        r"C:\Program Files (x86)\Microsoft Office\root\Office16\ospp.vbs",
        r"C:\Program Files\Microsoft Office\Office16\ospp.vbs",
        r"C:\Program Files (x86)\Microsoft Office\Office16\ospp.vbs",
        r"C:\Program Files\Microsoft Office\Office15\ospp.vbs",
        r"C:\Program Files (x86)\Microsoft Office\Office15\ospp.vbs",
        r"C:\Program Files\Microsoft Office\Office14\ospp.vbs",
        r"C:\Program Files (x86)\Microsoft Office\Office14\ospp.vbs"
    ]
    
    script_encontrado = None
    for caminho in caminhos_office:
        if os.path.exists(caminho):
            script_encontrado = caminho
            break
            
    if not script_encontrado:
        return "Não instalado ou Versão não mapeada"
        
    try:
        comando = f'cscript "{script_encontrado}" /dstatus'
        resultado = subprocess.check_output(comando, shell=True, text=True, errors='ignore')
        
        padrao_status = re.search(r"LICENSE STATUS:\s+(.+)", resultado)
        padrao_chave = re.search(r"Last 5 characters of installed product key:\s+(\w{5})", resultado)
        
        status = padrao_status.group(1).strip() if padrao_status else "Desconhecido"
        parcial_chave = padrao_chave.group(1).strip() if padrao_chave else "N/A"
        
        if "LICENSED" in status.upper():
            return f"Ativado (Chave final: {parcial_chave})"
        elif "INITIAL GRACE" in status.upper():
            return f"Período de Graça (Chave final: {parcial_chave})"
        else:
            return f"Não Ativado / Expirado (Chave final: {parcial_chave})"
            
    except Exception:
        return "Erro ao rodar auditoria do Office"


def coletar_inventario_completo():
    """Centraliza todas as coletas em um único dicionário."""
    info = {
        "nome_maquina": socket.gethostname(),
        "sistema_operacional": platform.system(),
        "versao_so": platform.release(),
        "arquitetura": platform.machine(),
        "fabricante": "Desconhecido",
        "modelo": "Desconhecido",
        "tipo": "Desktop",
        "processador": "Desconhecido",
        "memoria_ram": obter_memoria_ram(),
        "usuario_email": "Não identificado",
        "chave_windows": coletar_chave_windows(),
        "licenca_office": coletar_status_office(),
        "softwares_instalados": []
    }
    
    if info["sistema_operacional"] == "Windows":
        dados_reg = obter_dados_registro()
        info["fabricante"] = dados_reg["fabricante"]
        info["modelo"] = dados_reg["modelo"]
        info["processador"] = dados_reg["processador"]
        info["tipo"] = obter_tipo_dispositivo(info["modelo"])
        info["usuario_email"] = obter_email_office()
        info["softwares_instalados"] = obter_softwares_instalados()
            
    return info


if __name__ == "__main__":
    print("Iniciando varredura rápida e mapeamento da máquina...")
    dados = coletar_inventario_completo()
    
    # 🎯 CORREÇÃO 1: Suporte robusto à chave 'servidor_url' (com fallback para 'server_url')
    url = CONFIG.get("servidor_url") or CONFIG.get("server_url") or "http://localhost:5000/api/inventario"
    timeout = CONFIG.get("timeout_requisicao", 10)
    api_key = CONFIG.get("api_key", "")
    
    payload = json.dumps(dados).encode('utf-8')
    
    # 🎯 CORREÇÃO 2: Envio do cabeçalho de autenticação X-API-Key
    headers = {
        'Content-Type': 'application/json'
    }
    if api_key:
        headers['X-API-Key'] = api_key
    
    requisicao = urllib.request.Request(
        url, 
        data=payload, 
        headers=headers,
        method='POST'
    )
    
    tentativas_maximas = 6
    intervalo_segundos = 15
    sucesso = False

    for tentativa in range(1, tentativas_maximas + 1):
        try:
            print(f"Enviando dados para o servidor (Tentativa {tentativa}/{tentativas_maximas})...")
            # 🎯 CORREÇÃO 3: Uso do timeout vindo do arquivo de configuração
            with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
                if resposta.status in [200, 201]:
                    print("Mapeamento enviado e registrado com sucesso!")
                    sucesso = True
                    break
        except Exception as e:
            print(f"Tentativa {tentativa} falhou: {e}")
            if tentativa < tentativas_maximas:
                print(f"Aguardando {intervalo_segundos} segundos para a rede estabilizar...")
                time.sleep(intervalo_segundos)
                
    if not sucesso:
        print("Erro: O agente não conseguiu se comunicar com o servidor Flask.")