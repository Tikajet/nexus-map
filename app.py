# -*- coding: utf-8 -*-
from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
import os
from datetime import datetime

app = Flask(__name__)
CORS(app)

# --- CONFIGURAÇÃO ---
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'nexus_map.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# --- MODELOS ---
class Usuario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    login = db.Column(db.String(50), unique=True, nullable=False)
    senha = db.Column(db.String(50), nullable=False)
    tipo = db.Column(db.String(20), default='consulta')

class Regiao(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(50), unique=True, nullable=False)

class Log(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    data = db.Column(db.DateTime, default=datetime.now)
    usuario = db.Column(db.String(50))
    acao = db.Column(db.String(200))
    regiao = db.Column(db.String(50), nullable=True)
    numero_dio = db.Column(db.Integer, nullable=True)
    porta_dio = db.Column(db.Integer, nullable=True)

class Conexao(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    regiao = db.Column(db.String(50))
    numero_dio = db.Column(db.Integer)
    porta_dio = db.Column(db.Integer)
    destino_rua = db.Column(db.String(200))
    data_cadastro = db.Column(db.DateTime, default=datetime.now)

# --- INICIALIZAÇÃO ---
with app.app_context():
    db.create_all()
    
    regioes_iniciais = ['Pinhais', 'Curitiba', 'Piraquara']
    for r in regioes_iniciais:
        if not Regiao.query.filter_by(nome=r).first():
            db.session.add(Regiao(nome=r.strip()))

    if not Usuario.query.filter_by(login='admin').first():
        db.session.add(Usuario(login='admin', senha='123', tipo='adm'))
    
    if not Usuario.query.filter_by(login='user').first():
        db.session.add(Usuario(login='user', senha='123', tipo='consulta'))
    
    db.session.commit()

# --- ROTAS DE INTERFACE ---
@app.route('/')
def login_page(): 
    return render_template('login.html')

@app.route('/dashboard')
def dashboard(): 
    return render_template('app.html')

@app.route('/edicao')
def edicao(): 
    return render_template('edicao.html')

@app.route('/consulta')
def consulta(): 
    return render_template('consulta.html')

# --- API DE GESTÃO E AUTH ---
@app.route('/auth', methods=['POST'])
def auth():
    data = request.json
    login_input = str(data.get('login', '')).strip()
    senha_input = str(data.get('senha', '')).strip()
    
    user = Usuario.query.filter_by(login=login_input, senha=senha_input).first()
    
    if user:
        return jsonify({"status": "sucesso", "tipo": user.tipo, "redirect": "/dashboard"})
    return jsonify({"status": "erro", "mensagem": "Incorreto"}), 401

# --- API DE DADOS E BUSCA ---
@app.route('/buscar')
def buscar():
    query = request.args.get('q', '').strip()
    if not query: return jsonify([])
    
    resultados = Conexao.query.filter(
        (Conexao.destino_rua.contains(query)) | 
        (Conexao.regiao.contains(query))
    ).all()
    
    return jsonify([{
        "regiao": c.regiao,
        "dio": c.numero_dio,
        "porta": c.porta_dio,
        "destino": c.destino_rua
    } for c in resultados])

@app.route('/get-regioes')
def get_regioes():
    regioes = Regiao.query.order_by(Regiao.nome.asc()).all()
    return jsonify([r.nome for r in regioes])

@app.route('/add-regiao', methods=['POST'])
def add_regiao():
    data = request.json
    nome_regiao = data.get('nome', '').strip()
    
    if not nome_regiao:
        return jsonify({"status": "erro", "mensagem": "Nome vazio"}), 400
        
    try:
        existente = Regiao.query.filter_by(nome=nome_regiao).first()
        if existente:
            return jsonify({"status": "sucesso", "mensagem": "Região já existe"})

        nova = Regiao(nome=nome_regiao)
        db.session.add(nova)
        
        novo_log = Log(usuario="Thiago", acao=f"Adicionou nova região: {nome_regiao}")
        db.session.add(novo_log)
        
        db.session.commit()
        return jsonify({"status": "sucesso"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"status": "erro", "msg": str(e)}), 500

@app.route('/portas-ocupadas/<string:regiao>/<int:dio>', methods=['GET'])
def get_portas_ocupadas(regiao, dio):
    conexoes = Conexao.query.filter_by(regiao=regiao, numero_dio=dio).all()
    return jsonify([c.porta_dio for c in conexoes])

@app.route('/detalhes-porta/<string:regiao>/<int:dio>/<int:porta>', methods=['GET'])
def detalhes_porta(regiao, dio, porta):
    c = Conexao.query.filter_by(regiao=regiao, numero_dio=dio, porta_dio=porta).first()
    if c:
        return jsonify({
            "encontrado": True, 
            "destino": c.destino_rua, 
            "data": c.data_cadastro.strftime('%d/%m/%Y')
        })
    return jsonify({"encontrado": False})

@app.route('/logs-porta/<string:regiao>/<int:dio>/<int:porta>', methods=['GET'])
def logs_porta(regiao, dio, porta):
    try:
        logs = Log.query.filter_by(regiao=regiao, numero_dio=dio, porta_dio=porta).order_by(Log.id.desc()).all()
        return jsonify([{"data": l.data.strftime('%d/%m %H:%M'), "usuario": l.usuario, "acao": l.acao} for l in logs])
    except:
        return jsonify([])

@app.route('/salvar-conexao', methods=['POST'])
def salvar_conexao():
    data = request.json
    try:
        reg_nome = data.get('regiao')
        n_dio = int(data.get('numero_dio'))
        p_dio = int(data.get('porta_dio'))
        destino = data.get('destino_rua')
        operador = data.get('usuario', 'Thiago')

        existente = Conexao.query.filter_by(regiao=reg_nome, numero_dio=n_dio, porta_dio=p_dio).first()
        
        if existente:
            existente.destino_rua = destino
            existente.data_cadastro = datetime.now()
            acao = f"Atualizou Porta {p_dio} no DIO {n_dio} de {reg_nome} -> {destino}"
        else:
            nova = Conexao(regiao=reg_nome, numero_dio=n_dio, porta_dio=p_dio, destino_rua=destino)
            db.session.add(nova)
            acao = f"Mapeou Porta {p_dio} no DIO {n_dio} de {reg_nome} -> {destino}"
        
        novo_log = Log(usuario=operador, acao=acao, regiao=reg_nome, numero_dio=n_dio, porta_dio=p_dio)
        db.session.add(novo_log)
        db.session.commit()
        return jsonify({"status": "sucesso"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"status": "erro", "msg": str(e)}), 500

@app.route('/ultimos-logs')
def get_logs():
    logs = Log.query.order_by(Log.id.desc()).limit(30).all()
    return jsonify([{"data": l.data.strftime('%d/%m %H:%M'), "usuario": l.usuario, "acao": l.acao} for l in logs])

if __name__ == '__main__':
    # O Render injeta a porta dinamicamente na variável de ambiente PORT
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)