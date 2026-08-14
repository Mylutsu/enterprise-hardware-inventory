import io
from datetime import datetime
from flask import Flask, request, jsonify, render_template, send_file, redirect # Importado 'redirect'!
from flask_sqlalchemy import SQLAlchemy
import pandas as pd
import json
import os
import logging

# Inicializa a aplicação Flask
app = Flask(__name__)

CONFIG_SERVER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_server.json")

# Padrões genéricos caso o arquivo não seja encontrado
CONFIG_SERVER = {
    "subredes_filiais": {},
    "softwares_proibidos": ["torrent", "hamachi"]
}

if os.path.exists(CONFIG_SERVER_PATH):
    try:
        with open(CONFIG_SERVER_PATH, "r", encoding="utf-8") as f:
            CONFIG_SERVER = json.load(f)
    except Exception as e:
        logging.info(f"Erro ao carregar config_server.json: {e}")

# Configura o banco de dados SQLite
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///inventario.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Inicializa a extensão SQLAlchemy
db = SQLAlchemy(app)

# ==========================================
# MODELOS DO BANCO DE DADOS (DATABASE MODELS)
# ==========================================

class Maquina(db.Model):
    __tablename__ = 'maquinas'
    
    id = db.Column(db.Integer, primary_key=True)
    nome_maquina = db.Column(db.String(100), unique=True, nullable=False)
    sistema_operacional = db.Column(db.String(50))
    versao_so = db.Column(db.String(50))
    arquitetura = db.Column(db.String(20))
    fabricante = db.Column(db.String(100))
    modelo = db.Column(db.String(100))
    tipo = db.Column(db.String(50))
    processador = db.Column(db.String(150))
    memoria_ram = db.Column(db.String(50))
    ultima_atualizacao = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    patrimonio = db.Column(db.String(50), unique=True, nullable=True)
    usuario_email = db.Column(db.String(150), nullable=True)
    departamento = db.Column(db.String(100), nullable=True)
    localizacao = db.Column(db.String(100), nullable=True)
    usuario_manual = db.Column(db.String(150), nullable=True)
    chave_windows = db.Column(db.String(100), nullable=True)
    licenca_office = db.Column(db.String(150), nullable=True)
    softwares = db.relationship('Software', backref='maquina', cascade="all, delete-orphan", lazy=True)

    # =========================================================================
    # PROPRIEDADES INTELIGENTES (GETTERS)
    # =========================================================================

    @property
    def usuario_nome(self):
        """Retorna o nome do usuário responsável. Se houver um nome definido
        manualmente pelo painel, ele será priorizado. Caso contrário, formata o e-mail.
        """
        # 1. Se o administrador definiu um nome manual, use-o imediatamente!
        if self.usuario_manual:
            return self.usuario_manual
            
        # 2. Fallback automático baseado no e-mail corporativo
        if not self.usuario_email or "@" not in self.usuario_email or self.usuario_email == "não identificado":
            return "Não identificado"
        
        usuario_parte = self.usuario_email.split('@')[0]
        nome_limpo = usuario_parte.replace('.', ' ').replace('_', ' ').title()
        return nome_limpo

    @property
    def texto_status(self):
        """Retorna o texto do status baseado na última atualização."""
        if not self.ultima_atualizacao:
            return "Offline"
        
        diferenca = datetime.utcnow() - self.ultima_atualizacao
        segundos = diferenca.total_seconds()
        
        if segundos < 86400:        # Menos de 24 horas
            return "Online"
        elif segundos < 259200:    # Entre 24h e 72h (3 dias)
            return "Ausente"
        else:                      # Mais de 72 horas (3 dias)
            return "Offline"

    @property
    def classe_status(self):
        """Retorna a classe CSS do Bootstrap ideal para pintar o badge do status."""
        status = self.texto_status
        if status == "Online":
            return "bg-success text-white"      # Verde
        elif status == "Ausente":
            return "bg-warning text-dark"       # Amarelo/Laranja
        else:
            return "bg-danger text-white"       # Vermelho
        
    #FUNÇÃO DE SOFTWARES CATEGORIZADOS COMO "NOCIVOS"
    @property
    def softwares_proibidos(self):
        """Varre a lista de softwares da máquina e retorna apenas os que
        são considerados não autorizados ou de risco pela configuração do servidor.
        """
        # 🚀 AGORA: Puxa a lista dinâmica do arquivo de configuração externa
        termos_proibidos = CONFIG_SERVER.get("softwares_proibidos", [])
        
        encontrados = []
        for sw in self.softwares:
            nome_lower = sw.nome.lower()
            for termo in termos_proibidos:
                if termo in nome_lower:
                    encontrados.append(sw.nome)
                    break
                    
        return encontrados

    @property
    def tempo_desde_atualizacao(self):
        """Retorna um texto amigável informando há quanto tempo a máquina atualizou."""
        if not self.ultima_atualizacao:
            return "Sem dados"
            
        diferenca = datetime.utcnow() - self.ultima_atualizacao
        total_segundos = diferenca.total_seconds()
        
        if total_segundos < 0:
            return "agora mesmo"
            
        dias = int(total_segundos // 86400)
        if dias > 0:
            return f"há {dias} dia(s)"
            
        horas = int((total_segundos % 86400) // 3600)
        if horas > 0:
            return f"há {horas} hora(s)"
            
        minutos = int((total_segundos % 3600) // 60)
        if minutos > 0:
            return f"há {minutos} minuto(s)"
            
        return "agora mesmo"


class Software(db.Model):
    __tablename__ = 'softwares'
    
    id = db.Column(db.Integer, primary_key=True)
    maquina_id = db.Column(db.Integer, db.ForeignKey('maquinas.id'), nullable=False)
    nome = db.Column(db.String(250), nullable=False)
    versao = db.Column(db.String(100))


# ==========================================
# FILTRO DE SOFTWARES - CONFIGURAÇÃO DO INVENTÁRIO
# ==========================================
TERMOS_IGNORADOS_SOFTWARE = [
    "redistributable", "microsoft visual c++", "windows desktop runtime",
    ".net host", ".net runtime", "host fx resolver", "proofing tools",
    "proofing", "language pack", "pacote de idiomas", "mui (portuguese",
    "mui (english", "outils de vérification", "ferramentas de verificação",
    "click-to-run", "nvidia display", "nvidia driver", "nvidia install",
    "painel de controle da nvidia", "nvidia corporation", "realtek high definition",
    "realtek card reader", "tap-windows", "maintenance service",
    "refresh manager", "update for", "atualização para", "security update",
    "atualização de segurança"
]    


# ==========================================
# ROTAS DA API (ENDPOINTS)
# ==========================================

def detectar_filial_por_ip(ip_cliente):
    """Analisa o IP de origem e determina a filial com base no terceiro octeto.
    Se necessária alteração, corrigir no arquivo 'config_server.json' na chave 'subredes_filiais'.
    
    NOTA DE CONFIGURAÇÃO: Esta função assume topologias de rede onde o 3º octeto
    identifica a unidade (ex: 192.168.10.X = Matriz). Caso sua infraestrutura
    não utilize este padrão, ajustar o mapeamento no arquivo 'config_server.json'.
    """
    if not ip_cliente:cadastrada
        return "-"
        
    mapeamento = CONFIG_SERVER.get("subredes_filiais", {})
        
    # 🔥 MELHORIA: Permite simular qualquer filial localmente usando chaves "0" ou "local" no JSON
    if ip_cliente in ["127.0.0.1", "::1"]:
        return mapeamento.get("0", mapeamento.get("local", "Desenvolvimento (Local)"))
        
    partes = ip_cliente.split('.')
    if len(partes) == 4:
        terceiro_octeto = partes[2]
        
        # O mapeamento é dinâmico. Se o 3º octeto existir no JSON, retorna o nome da filial
        if terceiro_octeto in mapeamento:
            return mapeamento[terceiro_octeto]
            
    return "Remoto / Home Office"

@app.route('/api/inventario', methods=['POST'])
def receber_inventario():
    # 0. Validação básica de token de segurança
    token_recebido = request.headers.get('X-API-Key')
    token_esperado = CONFIG_SERVER.get('api_key')
    
    if token_esperado and token_recebido != token_esperado:
        return jsonify({"erro": "Acesso não autorizado. Token inválido."}), 401
    
    dados = request.get_json()

    ip_compartilhado = request.headers.get('X-Forwarded-For')
    if ip_compartilhado:
        ip_origem = ip_compartilhado.split(',')[0].strip()
    else:
        ip_origem = request.remote_addr
    
    if not dados:
        return jsonify({"erro": "Nenhum dado recebido"}), 400
        
    nome_maquina = dados.get('nome_maquina')
    if not nome_maquina:
        return jsonify({"erro": "O campo 'nome_maquina' é obrigatório"}), 400

    # 1. Busca se a máquina já está cadastrada
    maquina = Maquina.query.filter_by(nome_maquina=nome_maquina).first()

    if not maquina:
        maquina = Maquina(nome_maquina=nome_maquina)
        db.session.add(maquina)
        logging.info(f"Nova máquina identificada: {nome_maquina}. Cadastrando...")
    else:
        logging.info(f"Máquina {nome_maquina} já existe. Atualizando dados de hardware e software...")

    # 2. Atualiza/Preenche as especificações físicas da máquina
    maquina.sistema_operacional = dados.get('sistema_operacional')
    maquina.versao_so = dados.get('versao_so')
    maquina.arquitetura = dados.get('arquitetura')
    maquina.fabricante = dados.get('fabricante')
    maquina.modelo = dados.get('modelo')
    maquina.tipo = dados.get('tipo')
    maquina.processador = dados.get('processador')
    maquina.memoria_ram = dados.get('memoria_ram')
    maquina.chave_windows = dados.get('chave_windows')
    maquina.licenca_office = dados.get('licenca_office')
    
    # Captura o e-mail que o agente descobriu!
    maquina.usuario_email = dados.get('usuario_email')

    # FORÇAR A ATUALIZAÇÃO DO TIMESTAMP MANUALMENTE (Evita otimização do SQLAlchemy)
    maquina.ultima_atualizacao = datetime.utcnow()

    db.session.flush() 

    # 3. Filtragem de Softwares
    lista_softwares_brutos = dados.get('softwares_instalados', [])
    softwares_filtrados = []
    
    for sw in lista_softwares_brutos:
        nome_sw = sw.get('nome', '')
        versao_sw = sw.get('versao', 'Desconhecida')
        
        if not nome_sw:
            continue
            
        nome_lower = nome_sw.lower()
        ignorar = False
        
        for termo in TERMOS_IGNORADOS_SOFTWARE:
            if termo in nome_lower:
                ignorar = True
                break
                
        if nome_sw.startswith("KB") or "update" in nome_lower:
            ignorar = True
            
        if not ignorar:
            softwares_filtrados.append({
                "nome": nome_sw,
                "versao": versao_sw
            })

    # 4. Atualizar no Banco de Dados (Deleta antigos e insere os novos filtrados)
    if maquina.id:
        Software.query.filter_by(maquina_id=maquina.id).delete()

    for sw in softwares_filtrados:
        novo_software = Software(
            nome=sw['nome'],
            versao=sw['versao'],
            maquina=maquina
        )
        db.session.add(novo_software)

    if not maquina.localizacao or maquina.localizacao.strip() in ["-", "", "Não identificado"]:
        maquina.localizacao = detectar_filial_por_ip(ip_origem)

    try:
        db.session.commit()
        return jsonify({"mensagem": f"Mapeamento recebido. {len(softwares_filtrados)} softwares registrados!"}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"erro": f"Erro interno ao salvar no banco: {str(e)}"}), 500


@app.route('/maquina/editar/<int:id>', methods=['POST'])
def editar_maquina(id):
    """Rota para salvar os dados administrativos preenchidos manualmente pelo painel."""
    maquina = Maquina.query.get(id)
    if not maquina:
        return "Máquina não encontrada", 404
        
    patrimonio_input = request.form.get('patrimonio')
    maquina.patrimonio = patrimonio_input.strip() if patrimonio_input else None
    
    maquina.departamento = request.form.get('departamento', '').strip() or None
    maquina.localizacao = request.form.get('localizacao', '').strip() or None
    
    # SALVA O NOME MANUAL DEFINIDO PELO ADM
    maquina.usuario_manual = request.form.get('usuario_manual', '').strip() or None 
    
    try:
        db.session.commit()
        return redirect('/')
    except Exception as e:
        db.session.rollback()
        return f"Erro ao atualizar o banco de dados: {str(e)}", 500


@app.route('/')
def index():
    maquinas_do_banco = Maquina.query.all()
    
    # 1. Contagem de tipos de dispositivos para o Gráfico 1
    total_notebooks = sum(1 for m in maquinas_do_banco if m.tipo == "Notebook")
    total_desktops = sum(1 for m in maquinas_do_banco if m.tipo != "Notebook")
    
    # 2. Agrupamento por Filial para o Gráfico 2
    contagem_filiais = {}
    for m in maquinas_do_banco:
        # Se a localização estiver vazia ou nula, agrupa como "Não identificado"
        filial = m.localizacao if m.localizacao else "Não identificado"
        contagem_filiais[filial] = contagem_filiais.get(filial, 0) + 1
        
    # Separamos as chaves (nomes das filiais) e valores (quantidades) para o Chart.js
    filiais_labels = list(contagem_filiais.keys())
    filiais_valores = list(contagem_filiais.values())
    
    return render_template(
        'index.html', 
        maquinas=maquinas_do_banco,
        total_notebooks=total_notebooks,
        total_desktops=total_desktops,
        filiais_labels=filiais_labels,
        filiais_valores=filiais_valores
    )


@app.route('/exportar/excel')
def exportar_excel():
    maquinas = Maquina.query.all()
    lista_maquinas_dados = []
    lista_softwares_dados = []
    lista_licencias_dados = [] # 1. Criamos a nova lista para agrupar as licenças
    
    for maq in maquinas:
        # Aba 1: Dados Gerais do Dispositivo
        lista_maquinas_dados.append({
            "Patrimônio": maq.patrimonio or "Não informado", 
            "Nome da Máquina": maq.nome_maquina,
            "Usuário Responsável": maq.usuario_nome,         
            "E-mail do Usuário": maq.usuario_email or "Não informado", 
            "Setor / Departamento": maq.departamento or "Não informado", 
            "Localização / Filial": maq.localizacao or "Não informado", 
            "Sistema Operacional": f"{maq.sistema_operacional} {maq.versao_so}",
            "Arquitetura": maq.arquitetura,
            "Fabricante": maq.fabricante,
            "Modelo": maq.modelo,
            "Tipo": maq.tipo,
            "Processador": maq.processador,
            "Memória RAM": maq.memoria_ram,
            "Total de Softwares": len(maq.softwares),
            "Última Atualização": maq.ultima_atualizacao.strftime('%d/%m/%Y %H:%M:%S')
        })
        
        # Aba 2: Inventário Geral de Softwares
        for sw in maq.softwares:
            lista_softwares_dados.append({
                "Dispositivo": maq.nome_maquina,
                "Patrimônio": maq.patrimonio or "Não informado",
                "Nome do Software": sw.nome,
                "Versão Instalada": sw.versao
            })
            
        # Aba 3: Construção dos dados de Licenciamento de Software
        lista_licencias_dados.append({
            "Dispositivo": maq.nome_maquina,
            "Patrimônio": maq.patrimonio or "Não informado",
            "Usuário Responsável": maq.usuario_nome,
            "Tipo do Windows": f"{maq.sistema_operacional or ''} {maq.versao_so or ''}".strip() or "Não identificado",
            "Chave do Windows": maq.chave_windows or "Não localizada",
            "Auditoria do Office": maq.licenca_office or "Não mapeado"
        })
            
    # Convertendo as listas de dicionários para DataFrames do Pandas
    df_maquinas = pd.DataFrame(lista_maquinas_dados)
    df_softwares = pd.DataFrame(lista_softwares_dados)
    df_licencias = pd.DataFrame(lista_licencias_dados) # 2. Transforma a lista em DataFrame
    
    buffer_memoria = io.BytesIO()
    
    # Montando o arquivo Excel final com múltiplas abas utilizando o openpyxl
    with pd.ExcelWriter(buffer_memoria, engine='openpyxl') as writer:
        df_maquinas.to_excel(writer, sheet_name='Dispositivos', index=False)
        
        if not df_softwares.empty:
            df_softwares.to_excel(writer, sheet_name='Softwares Cadastrados', index=False)
            
        if not df_licencias.empty:
            # 3. Grava a nova aba "Licenças" dentro do arquivo Excel
            df_licencias.to_excel(writer, sheet_name='Licenças', index=False)
            
    buffer_memoria.seek(0)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    return send_file(
        buffer_memoria,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name=f"inventario_ti_{timestamp}.xlsx"
    )


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        logging.info("Banco de dados SQLite inicializado com sucesso!")
        
    app.run(debug=True, host='0.0.0.0', port=5000)