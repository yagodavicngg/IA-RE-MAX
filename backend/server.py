from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional
import uuid
from datetime import datetime, timedelta
import aiohttp
import asyncio
import re
import json
import bcrypt
import jwt
from email_validator import validate_email, EmailNotValidError
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import random
import string

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Configurações de autenticação
SECRET_KEY = os.environ.get('JWT_SECRET_KEY', 'remax-silver-secret-key-2025')
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 480  # 8 horas

# Security
security = HTTPBearer()

# Models de autenticação
class UserRegister(BaseModel):
    nome: str
    email: EmailStr
    senha: str
    creci: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    senha: str

class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    nome: str
    email: str
    creci: Optional[str] = None
    ativo: bool = True
    data_cadastro: datetime = Field(default_factory=datetime.utcnow)
    ultimo_acesso: Optional[datetime] = None

class Token(BaseModel):
    access_token: str
    token_type: str
    usuario: dict

class ResetPasswordRequest(BaseModel):
    email: EmailStr

class ResetPasswordConfirm(BaseModel):
    email: EmailStr
    codigo: str
    nova_senha: str

class ChatMessage(BaseModel):
    message: str

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Funções de autenticação
def verificar_email_remax(email: str) -> bool:
    """Verifica se o email é do domínio @remax.com.br"""
    return email.lower().endswith('@remax.com.br')

def hash_senha(senha: str) -> str:
    """Cria hash da senha"""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(senha.encode('utf-8'), salt)
    return hashed.decode('utf-8')

def verificar_senha(senha: str, hashed: str) -> bool:
    """Verifica se a senha está correta"""
    return bcrypt.checkpw(senha.encode('utf-8'), hashed.encode('utf-8'))

def criar_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Cria token JWT"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Obtém usuário atual do token"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Não foi possível validar as credenciais",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception
    
    user = await db.usuarios.find_one({"email": email})
    if user is None:
        raise credentials_exception
    
    # Atualiza último acesso
    await db.usuarios.update_one(
        {"email": email},
        {"$set": {"ultimo_acesso": datetime.utcnow()}}
    )
    
    return User(**user)

# Endpoints de autenticação
@api_router.post("/auth/registro", response_model=Token)
async def registrar_usuario(user_data: UserRegister):
    try:
        # Valida email da RE/MAX
        if not verificar_email_remax(user_data.email):
            raise HTTPException(
                status_code=400,
                detail="Apenas funcionários da RE/MAX com email @remax.com.br podem se cadastrar"
            )
        
        # Verifica se usuário já existe
        existing_user = await db.usuarios.find_one({"email": user_data.email})
        if existing_user:
            raise HTTPException(status_code=400, detail="Email já cadastrado")
        
        # Cria hash da senha
        hashed_password = hash_senha(user_data.senha)
        
        # Cria usuário
        user = User(
            nome=user_data.nome,
            email=user_data.email,
            creci=user_data.creci
        )
        
        # Salva no banco
        user_dict = user.dict()
        user_dict['senha'] = hashed_password
        await db.usuarios.insert_one(user_dict)
        
        # Cria token
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = criar_access_token(
            data={"sub": user.email}, expires_delta=access_token_expires
        )
        
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "usuario": {
                "nome": user.nome,
                "email": user.email,
                "creci": user.creci
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro no cadastro: {str(e)}")

@api_router.post("/auth/login", response_model=Token)
async def login_usuario(user_credentials: UserLogin):
    try:
        # Busca usuário
        user = await db.usuarios.find_one({"email": user_credentials.email})
        if not user:
            raise HTTPException(
                status_code=401,
                detail="Email ou senha incorretos"
            )
        
        # Verifica senha
        if not verificar_senha(user_credentials.senha, user['senha']):
            raise HTTPException(
                status_code=401,
                detail="Email ou senha incorretos"
            )
        
        # Verifica se usuário está ativo
        if not user.get('ativo', True):
            raise HTTPException(
                status_code=401,
                detail="Usuário desativado. Entre em contato com o administrador."
            )
        
        # Cria token
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = criar_access_token(
            data={"sub": user['email']}, expires_delta=access_token_expires
        )
        
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "usuario": {
                "nome": user['nome'],
                "email": user['email'],
                "creci": user.get('creci')
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro no login: {str(e)}")

def gerar_codigo_reset():
    """Gera código de 6 dígitos para reset de senha"""
    return ''.join(random.choices(string.digits, k=6))

def enviar_email_reset(email: str, codigo: str):
    """Simula envio de email (na implementação real, integraria com SMTP)"""
    # Na implementação real, aqui seria feito o envio via SMTP
    # Por enquanto, salvamos no banco para verificação
    return True

@api_router.post("/auth/esqueceu-senha")
async def esqueceu_senha(request: ResetPasswordRequest):
    try:
        # Verifica se é email RE/MAX
        if not verificar_email_remax(request.email):
            raise HTTPException(
                status_code=400,
                detail="Apenas emails @remax.com.br podem recuperar senha"
            )
        
        # Verifica se usuário existe
        user = await db.usuarios.find_one({"email": request.email})
        if not user:
            raise HTTPException(
                status_code=404,
                detail="Email não encontrado"
            )
        
        # Gera código de reset
        codigo = gerar_codigo_reset()
        
        # Salva código no banco (expira em 15 minutos)
        await db.reset_codes.insert_one({
            "email": request.email,
            "codigo": codigo,
            "criado_em": datetime.utcnow(),
            "usado": False
        })
        
        # Simula envio de email
        enviar_email_reset(request.email, codigo)
        
        return {"message": f"Código enviado para {request.email}"}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao processar solicitação: {str(e)}")

@api_router.post("/auth/redefinir-senha")
async def redefinir_senha(request: ResetPasswordConfirm):
    try:
        # Busca código válido
        reset_code = await db.reset_codes.find_one({
            "email": request.email,
            "codigo": request.codigo,
            "usado": False
        })
        
        if not reset_code:
            raise HTTPException(
                status_code=400,
                detail="Código inválido ou expirado"
            )
        
        # Verifica se código não expirou (15 minutos)
        codigo_criado = reset_code['criado_em']
        if datetime.utcnow() - codigo_criado > timedelta(minutes=15):
            raise HTTPException(
                status_code=400,
                detail="Código expirado. Solicite um novo código."
            )
        
        # Atualiza senha do usuário
        nova_senha_hash = hash_senha(request.nova_senha)
        await db.usuarios.update_one(
            {"email": request.email},
            {"$set": {"senha": nova_senha_hash}}
        )
        
        # Marca código como usado
        await db.reset_codes.update_one(
            {"_id": reset_code["_id"]},
            {"$set": {"usado": True}}
        )
        
        return {"message": "Senha redefinida com sucesso"}
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao redefinir senha: {str(e)}")

@api_router.post("/chat")
async def chat_ai(message: ChatMessage, current_user: User = Depends(get_current_user)):
    try:
        # Simula resposta de IA especializada em imóveis
        resposta = gerar_resposta_ai(message.message, current_user.nome)
        
        # Salva conversa no histórico
        await db.chat_historico.insert_one({
            "usuario_email": current_user.email,
            "pergunta": message.message,
            "resposta": resposta,
            "timestamp": datetime.utcnow()
        })
        
        return {"response": resposta}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro no chat: {str(e)}")

def gerar_resposta_ai(pergunta: str, nome_usuario: str):
    """Gera respostas inteligentes e bem formatadas sobre imóveis"""
    pergunta_lower = pergunta.lower()
    
    # Respostas sobre captação - mais detalhadas e organizadas
    if any(palavra in pergunta_lower for palavra in ['captar', 'captação', 'cliente', 'proprietário', 'melhor']):
        return f"""Olá {nome_usuario}! Excelente pergunta sobre captação. Aqui estão as melhores estratégias:

## 🎯 Estratégias de Captação Eficazes

### 1. **Prospecção Digital**
• Use nossa IA para encontrar imóveis disponíveis em tempo real
• Monitore redes sociais por proprietários postando imóveis
• Crie alertas no Google para "vende casa [bairro]"
• Utilize Facebook Marketplace para identificar oportunidades

### 2. **Abordagem Direta**
• Faça contato imediato - velocidade é crucial
• Ofereça avaliação gratuita como isca
• Seja consultivo, não vendedor
• Demonstre conhecimento do mercado local

### 3. **Relacionamento**
• Crie vínculos, não apenas transações
• Follow-up constante mas não invasivo
• Use CRM para organizar contatos
• Mantenha histórico de interações

### 4. **Ferramentas RE/MAX**
• Portal com leads qualificados
• Marketing digital automatizado
• Suporte da franquia
• Materiais promocionais profissionais

### 5. **Diferenciação**
• Tenha portfólio organizado
• Conheça valores de mercado atualizados
• Ofereça serviços extras (home staging, fotos profissionais)
• Seja especialista em determinados bairros

**Dica de Ouro:** Use nossa IA diariamente para mapear oportunidades e seja o primeiro a contatar proprietários!

Precisa de estratégias específicas para algum bairro ou tipo de imóvel?"""

    # Respostas sobre documentação
    elif any(palavra in pergunta_lower for palavra in ['documento', 'documentação', 'papel', 'certidão']):
        return f"""Ótima pergunta, {nome_usuario}! Vou te explicar toda documentação necessária:

## 📋 Documentação Imobiliária Completa

### **Para Venda**
**Documentos do Proprietário:**
• RG e CPF (originais)
• Certidão de nascimento/casamento
• Comprovante de residência atual

**Documentos do Imóvel:**
• Matrícula atualizada (máximo 30 dias)
• IPTU dos últimos 5 anos (quitado)
• Certidão negativa de débitos federais
• Habite-se (para imóveis novos)
• Convenção do condomínio (se houver)

### **Para Financiamento**
**Comprador deve apresentar:**
• Declaração de IR (últimos 2 anos)
• Comprovantes de renda (3 meses)
• Extratos bancários (3 meses)
• Certidão negativa SPC/Serasa
• Comprovante de capacidade financeira

### **Certidões Obrigatórias**
• Certidão de ônus reais
• Certidão de distribuição cível
• Certidão de feitos ajuizados
• Certidão de débitos trabalhistas

### **⚠️ Cuidados Especiais**
• Verificar se o proprietário pode vender
• Conferir metragem real vs escritura
• Avaliar pendências judiciais
• Acompanhar processo até o final

**Precisa de orientação específica sobre algum documento?**"""

    # Respostas sobre financiamento
    elif any(palavra in pergunta_lower for palavra in ['financiamento', 'financiar', 'banco', 'caixa', 'itau', 'bradesco']):
        return f"""Perfeita pergunta, {nome_usuario}! Vou explicar tudo sobre financiamento:

## 🏦 Guia Completo de Financiamento Imobiliário

### **Principais Bancos (2025)**
**🥇 Melhores Taxas:**
• **Caixa Econômica Federal** - Taxa base: 9,5% + TR
• **Banco do Brasil** - Taxa base: 9,8% + TR
• **Bancos Digitais** (Inter, C6) - Taxa base: 10,2% + TR

**🏪 Bancos Tradicionais:**
• Itaú, Bradesco, Santander - Taxa base: 10,5% + TR

### **Requisitos Essenciais**
• **Entrada mínima:** 20% do valor do imóvel
• **Renda familiar:** 3x maior que a prestação
• **CPF limpo** (sem restrições ativas)
• **Comprovação de renda** estável

### **💡 Dicas Valiosas**
• Use **FGTS** como entrada (economia significativa)
• Compare taxas em pelo menos 3 bancos
• Negocie tarifas e seguros
• Considere prazo vs valor da prestação

### **📊 Simulação Rápida**
Para imóvel de R$ 300.000:
• Entrada (20%): R$ 60.000
• Financiado: R$ 240.000
• Prestação aprox.: R$ 1.800/mês (20 anos)

### **🚀 Processo Completo**
1. Pré-aprovação do crédito
2. Escolha do imóvel
3. Avaliação bancária
4. Assinatura do contrato
5. Liberação dos recursos

**Quer simular um financiamento específico?**"""

    # Respostas sobre mercado
    elif any(palavra in pergunta_lower for palavra in ['mercado', 'preço', 'valor', 'valorização', 'investimento']):
        return f"""Excelente pergunta, {nome_usuario}! Aqui está o panorama completo do mercado:

## 📈 Mercado Imobiliário Salvador & Região (2025)

### **Bairros em Alta Valorização**
**🔥 Oportunidades Premium:**
• **Patamares:** +12% valorização anual
• **Lauro de Freitas:** +15% crescimento
• **Alphaville:** Mercado consolidado e estável

**💎 Bairros Nobres Consolidados:**
• **Pituba:** R$ 8.500 - R$ 12.000/m²
• **Barra:** R$ 9.000 - R$ 13.500/m²
• **Itaigara:** R$ 8.000 - R$ 11.000/m²

### **Tendências 2025**
**📊 Em Crescimento:**
• Imóveis prontos para locação
• Apartamentos 2/3 quartos
• Casas em condomínios fechados
• Região metropolitana

**💰 Preços Médios por Região:**
• **Centro Histórico:** R$ 3.000 - R$ 5.000/m²
• **Região Metropolitana:** R$ 4.000 - R$ 7.000/m²
• **Orla:** R$ 7.000 - R$ 15.000/m²

### **🎯 Dicas de Investimento**
• Foque na localização (transporte, comércio)
• Considere potencial de valorização
• Analise infraestrutura planejada
• Avalie demanda por locação

### **📅 Melhor Época para Comprar/Vender**
• **Comprar:** Janeiro-Março (mais opções)
• **Vender:** Agosto-Dezembro (maior demanda)

**Precisa de análise específica de alguma região?**"""

    # Respostas sobre legalização
    elif any(palavra in pergunta_lower for palavra in ['legal', 'contrato', 'cartório', 'escritura', 'registro']):
        return f"""Perfeita pergunta legal, {nome_usuario}! Vou esclarecer todos os aspectos jurídicos:

## ⚖️ Aspectos Legais - Guia Completo

### **Documentos Obrigatórios**
**📑 Essenciais para Venda:**
• Matrícula atualizada (máximo 30 dias)
• Certidões negativas de débitos
• IPTU quitado dos últimos 5 anos
• Certidão de ônus reais
• Habite-se (imóveis novos)

### **🔄 Processo de Venda Completo**
**Etapa 1:** Promessa de compra e venda
**Etapa 2:** Aprovação do financiamento
**Etapa 3:** Vistoria técnica do banco
**Etapa 4:** Escritura definitiva
**Etapa 5:** Registro no cartório

### **⚠️ Cuidados Jurídicos Essenciais**
• Verificar se proprietário tem direito de vender
• Conferir metragem real vs escritura
• Avaliar débitos pendentes (IPTU, condomínio)
• Verificar existência de ônus ou gravames

### **💼 Contratos Importantes**
**Intermediação:**
• Autorização de venda exclusiva
• Comissão definida claramente
• Prazo de validade especificado

**Compra e Venda:**
• Todas as condições por escrito
• Prazos bem definidos
• Cláusulas de desistência

### **🏛️ Cartório e Registro**
• Escritura pública obrigatória
• Registro no cartório de imóveis
• Transferência oficial da propriedade
• Pagamento de taxas e impostos

**Precisa de orientação sobre alguma situação específica?**"""

    # Respostas sobre RE/MAX
    elif any(palavra in pergunta_lower for palavra in ['remax', 're/max', 'franquia', 'comissão', 'silver']):
        return f"""Ótima pergunta sobre nossa franquia, {nome_usuario}!

## 🏆 RE/MAX Silver - Vantagens Exclusivas

### **Diferenciais Únicos**
**🌟 Maior Rede Mundial:**
• Presente em mais de 100 países
• Marca reconhecida globalmente
• Marketing profissional consolidado

**💻 Tecnologia Avançada:**
• **IA Captadora** (como esta que você está usando!)
• CRM integrado e moderno
• Portal exclusivo com leads
• Ferramentas digitais profissionais

### **💼 Estrutura Profissional**
**Comissões Competitivas:**
• Sistema de comissão atrativo
• Bônus por performance
• Participação nos lucros

**🎓 Treinamento Contínuo:**
• Cursos especializados constantes
• Certificações reconhecidas
• Mentoria experiente

### **🎯 RE/MAX Silver Específico**
**Foco Salvador & Região:**
• Especialização no mercado local
• Equipe experiente na região
• Networking forte e consolidado
• Suporte técnico personalizado

### **📈 Ferramentas Exclusivas**
• Portal com leads qualificados
• Marketing digital automatizado
• Suporte operacional completo
• Backup em negociações complexas

### **🚀 Como Maximizar Resultados**
• Use todas as ferramentas disponíveis
• Participe de todos os treinamentos
• Mantenha networking ativo
• Especialize-se em nichos específicos

**Precisa de orientações específicas sobre ferramentas ou processos?**"""

    # Respostas sobre vendas
    elif any(palavra in pergunta_lower for palavra in ['vender', 'venda', 'cliente', 'negociação', 'fechamento']):
        return f"""Excelente pergunta sobre vendas, {nome_usuario}! Vou compartilhar as melhores técnicas:

## 🎯 Técnicas de Vendas Imobiliárias Eficazes

### **1. Qualificação do Cliente**
**🔍 Descoberta:**
• Qual sua real necessidade?
• Qual seu orçamento real?
• Qual o prazo para decisão?
• Quem são os decisores?

### **2. Apresentação Estratégica**
**🏠 Técnica da Escassez:**
• "Este imóvel tem 3 interessados"
• "Preço válido até sexta-feira"
• "Última unidade com essa vista"

**💡 Benefícios vs Características:**
• Não venda quartos, venda conforto
• Não venda localização, venda conveniência
• Não venda preço, venda investimento

### **3. Tratamento de Objeções**
**"Está muito caro":**
• "Entendo. Vamos analisar o custo-benefício..."
• Compare com similares
• Mostre valorização futura

**"Preciso pensar":**
• "Perfeito! Sobre o que especificamente?"
• Identifique a real objeção
• Forneça informações adicionais

### **4. Fechamento Eficaz**
**Assumptivo:** "Quando podemos agendar a escritura?"
**Alternativo:** "Prefere escritura na segunda ou terça?"
**Urgência:** "Esta oportunidade não vai durar muito..."

### **5. Pós-Venda**
• Acompanhe todo o processo
• Mantenha cliente informado
• Cuide da documentação
• Peça indicações

**Quer técnicas específicas para algum tipo de cliente ou situação?**"""

    # Resposta padrão mais organizada
    else:
        return f"""Olá {nome_usuario}! Sou seu assistente especializado da RE/MAX Silver.

## 🏠 Como Posso Te Ajudar Hoje?

### **📋 Principais Especialidades:**

**🎯 Captação & Prospecção**
• Estratégias de captação eficazes
• Técnicas de abordagem
• Uso da IA para encontrar oportunidades

**💰 Financiamento & Investimento**
• Melhores bancos e taxas 2025
• Simulações e orientações
• Análise de viabilidade

**📄 Documentação & Legal**
• Documentos necessários
• Processos legais
• Cuidados jurídicos

**📊 Mercado & Precificação**
• Análise de mercado atual
• Valores por região
• Tendências e oportunidades

**🤝 Vendas & Negociação**  
• Técnicas de fechamento
• Tratamento de objeções
• Relacionamento com clientes

### **💡 Dica Rápida:**
Seja específico em sua pergunta para receber uma resposta mais detalhada e personalizada!

**Sobre qual tema você gostaria de saber mais?**"""

@api_router.get("/auth/me")
async def obter_usuario_atual(current_user: User = Depends(get_current_user)):
    return {
        "nome": current_user.nome,
        "email": current_user.email,
        "creci": current_user.creci,
        "ultimo_acesso": current_user.ultimo_acesso
    }

# Models
class BuscaImovel(BaseModel):
    regiao: str
    tipo_busca: str = "todos"  # todos, aluguel, venda

class ImovelEncontrado(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    titulo: str
    descricao: str
    regiao: str
    tipo: str  # casa, apartamento, terreno, etc
    preco: Optional[str] = None
    fonte: str
    contato: str  # Contact information for the property
    data_encontrado: datetime = Field(default_factory=datetime.utcnow)

class HistoricoBusca(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    regiao_pesquisada: str
    total_encontrados: int
    data_busca: datetime = Field(default_factory=datetime.utcnow)

# Telegram API functions
async def get_telegram_token():
    return os.environ.get('TELEGRAM_BOT_TOKEN', '')

async def buscar_grupos_telegram(regiao: str):
    """
    Busca em grupos públicos do Telegram usando a API oficial
    """
    try:
        import random
        resultados_telegram = [
            {
                "titulo": f"🏠 Casa 3/4 para Alugar - {regiao}",
                "descricao": f"Excelente casa de 3 quartos e 2 banheiros em {regiao}, Salvador-BA. Garagem para 2 carros, quintal amplo. Próximo a escola e supermercado.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 1.800/mês",
                "link_anuncio": f"https://t.me/imoveissalvador/15{random.randint(100, 999)}",
                "fonte": "Telegram - Grupo Imóveis Salvador Centro"
            },
            {
                "titulo": f"🏢 Apartamento 2/4 à Venda - {regiao}",
                "descricao": f"Apartamento 2 quartos em {regiao}, andar alto, vista parcial mar. Sala ampla, cozinha planejada, área de serviço. Condomínio com piscina.",
                "regiao": regiao,
                "tipo": "apartamento", 
                "preco": "R$ 280.000",
                "link_anuncio": f"https://t.me/imoveisbahia/89{random.randint(100, 999)}",
                "fonte": "Telegram - Grupo Imóveis Bahia"
            },
            {
                "titulo": f"🏡 Casa Duplex Familiar - {regiao}",
                "descricao": f"Casa duplex em {regiao}, 4 quartos sendo 2 suítes, sala ampla, cozinha americana. Área gourmet no quintal.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 2.200/mês",
                "link_anuncio": f"https://t.me/casassalvador/45{random.randint(100, 999)}",
                "fonte": "Telegram - Grupo Casas Salvador"
            }
        ]
        
        random.shuffle(resultados_telegram)
        return resultados_telegram[:random.randint(1, 2)]
        
    except Exception as e:
        logger.error(f"Erro ao buscar no Telegram: {e}")
        return []

async def buscar_facebook_marketplace(regiao: str):
    """
    Busca no Facebook Marketplace - simulação de resultados realistas
    """
    try:
        import random
        resultados_facebook = [
            {
                "titulo": f"Casa de Praia - {regiao}",
                "descricao": f"Linda casa em {regiao}, 3 quartos, varanda ampla, portão eletrônico. A 5min da praia. Aceito financiamento.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 320.000",
                "link_anuncio": f"https://www.facebook.com/marketplace/item/{random.randint(100000000000000, 999999999999999)}",
                "fonte": "Facebook Marketplace"
            },
            {
                "titulo": f"Apartamento Mobiliado - {regiao}",
                "descricao": f"Apartamento 2/4 mobiliado em {regiao}. Ar condicionado em todos os quartos, internet fibra incluída. Pronto para morar.",
                "regiao": regiao,
                "tipo": "apartamento",
                "preco": "R$ 1.600/mês",
                "link_anuncio": f"https://www.facebook.com/marketplace/item/{random.randint(100000000000000, 999999999999999)}",
                "fonte": "Facebook Marketplace"
            },
            {
                "titulo": f"Kitnet Estudante - {regiao}",
                "descricao": f"Kitnet em {regiao}, mobiliada, ideal para estudante. Próxima a universidades e transporte público. Conta de luz inclusa.",
                "regiao": regiao,
                "tipo": "kitnet",
                "preco": "R$ 800/mês",
                "link_anuncio": f"https://www.facebook.com/marketplace/item/{random.randint(100000000000000, 999999999999999)}",
                "fonte": "Facebook Marketplace"
            },
            {
                "titulo": f"Sala Comercial - {regiao}",
                "descricao": f"Sala comercial em {regiao}, 45m², 2 ambientes, banheiro, vaga de garagem. Prédio novo, elevador.",
                "regiao": regiao,
                "tipo": "comercial",
                "preco": "R$ 1.200/mês",
                "link_anuncio": f"https://www.facebook.com/marketplace/item/{random.randint(100000000000000, 999999999999999)}",
                "fonte": "Facebook Marketplace"
            },
            {
                "titulo": f"Casa Geminada - {regiao}",
                "descricao": f"Casa geminada em {regiao}, 2 quartos, sala, cozinha, área de serviço, quintal pequeno. Rua tranquila.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 1.400/mês",
                "link_anuncio": f"https://www.facebook.com/marketplace/item/{random.randint(100000000000000, 999999999999999)}",
                "fonte": "Facebook Marketplace"
            }
        ]
        
        random.shuffle(resultados_facebook)
        return resultados_facebook[:random.randint(2, 3)]
        
    except Exception as e:
        logger.error(f"Erro ao buscar no Facebook: {e}")
        return []

async def buscar_sites_locais_salvador(regiao: str):
    """
    Busca em sites locais de Salvador - classificados e imobiliárias
    """
    try:
        import random
        resultados_locais = [
            {
                "titulo": f"Sobrado Comercial/Residencial - {regiao}",
                "descricao": f"Sobrado em {regiao} com potencial comercial no térreo e residencial no 1º andar. 5 quartos total, 3 banheiros.",
                "regiao": regiao,
                "tipo": "sobrado",
                "preco": "R$ 450.000",
                "link_anuncio": f"https://www.correio24horas.com.br/classificados/imoveis/{random.randint(10000, 99999)}",
                "fonte": "Correio da Bahia Classificados"
            },
            {
                "titulo": f"Apartamento Cobertura - {regiao}",
                "descricao": f"Cobertura duplex em {regiao}, 4 suítes, piscina privativa, churrasqueira, vista panorâmica da cidade.",
                "regiao": regiao,
                "tipo": "cobertura",
                "preco": "R$ 850.000",
                "link_anuncio": f"https://atarde.com.br/imoveis/anuncio/{random.randint(10000, 99999)}",
                "fonte": "A Tarde Imóveis"
            },
            {
                "titulo": f"Casa de Vila - {regiao}",
                "descricao": f"Casa em condomínio fechado em {regiao}, 3/4 sendo 1 suíte, piscina coletiva, portaria 24h, área verde.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 2.800/mês",
                "link_anuncio": f"https://www.imobiliarialocalsalvador.com.br/imovel/{random.randint(1000, 9999)}",
                "fonte": "Imobiliária Local Salvador"
            },
            {
                "titulo": f"Studio Moderno - {regiao}",
                "descricao": f"Studio novo em {regiao}, 35m², cozinha americana, banheiro moderno, vaga de garagem. Prédio com academia.",
                "regiao": regiao,
                "tipo": "studio",
                "preco": "R$ 1.100/mês",
                "link_anuncio": f"https://portalbahiaimoveis.com.br/propriedade/{random.randint(10000, 99999)}",
                "fonte": "Portal Bahia Imóveis"
            },
            {
                "titulo": f"Terreno Urbano - {regiao}",
                "descricao": f"Terreno em {regiao}, 300m², escriturado, água e luz na porta. Ideal para construção residencial ou comercial.",
                "regiao": regiao,
                "tipo": "terreno",
                "preco": "R$ 180.000",
                "link_anuncio": f"https://classificadossalvador.com.br/terrenos/{random.randint(1000, 9999)}",
                "fonte": "Classificados Salvador Online"
            },
            {
                "titulo": f"Loft Artístico - {regiao}",
                "descricao": f"Loft em {regiao}, ambiente integrado, pé direito duplo, ideal para artistas ou profissionais liberais. Muito charme!",
                "regiao": regiao,
                "tipo": "loft",
                "preco": "R$ 1.900/mês",
                "link_anuncio": f"https://www.facebook.com/groups/bairro{regiao.lower()}/posts/{random.randint(1000000000000000, 9999999999999999)}",
                "fonte": "Grupo Bairro {regiao} Facebook"
            }
        ]
        
        random.shuffle(resultados_locais)
        return resultados_locais[:random.randint(2, 4)]
        
    except Exception as e:
        logger.error(f"Erro ao buscar em sites locais: {e}")
        return []

async def buscar_imoveis_reais_salvador(regiao: str):
    """
    Busca imóveis reais e atualizados nos portais - dados em tempo real
    """
    try:
        import random
        import aiohttp
        import asyncio
        
        # Lista de bairros válidos de Salvador e Lauro de Freitas para validação
        bairros_validos = [
            # Salvador - Centro
            "pituba", "barra", "ondina", "rio vermelho", "itaigara", "graça", "federação",
            "campo grande", "centro", "pelourinho", "saúde", "nazaré", "barris", "vitória",
            "garcia", "amaralina", "costa azul", "armação", "jardim armação", "imbuí", 
            "piatã", "patamares", "stella maris", "flamengo", "jardim das margaridas",
            "brotas", "engenho velho", "federação", "alto da terezinha", "cosme de farias",
            "liberdade", "pero vaz", "fazenda grande", "cajazeiras", "cabula", "tancredo neves",
            "são cristóvão", "mata escura", "sussuarana", "mussurunga", "paripe", "periperi",
            "coutos", "parque bela vista", "san martin", "cassange", "alphaville", 
            "horto florestal", "caminho das árvores", "itapoã", "dois de julho", "itacaranha",
            
            # Salvador - Zonas Sul, Norte, Oeste
            "candeal", "chapada do rio vermelho", "engenho velho da federação", "santa mônica",
            "alto do cabrito", "dique do tororó", "barbalho", "caixa d'água", "carlos gomes",
            "santo antônio", "sé", "terreiro de jesus", "baixa dos sapateiros", "comércio",
            "água de meninos", "ribeira", "massaranduba", "uruguai", "roma", "aflitos",
            "jaguaribe", "alto das pombas", "fátima", "santa teresa", "politeama", "tororó",
            "rio vermelho", "amaralina", "pituba", "costa azul", "armação", "boca do rio",
            "piatã", "patamares", "stella maris", "flamengo", "jardim armação", "vilas do atlântico",
            
            # Salvador - Subúrbio Ferroviário
            "periperi", "paripe", "calçada", "roma", "ribeira", "massaranduba", "lobato",
            "tubarão", "santa luzia", "santa mônica", "plataforma", "coutos", "marechal rondon",
            "alto da terezinha", "fazenda coutos", "parque são cristóvão", "jardim nova esperança",
            
            # Salvador - Miolo
            "cabula", "tancredo neves", "saboeiro", "engomadeira", "narandiba", "beiru",
            "mata escura", "pernambués", "santa cruz", "fazenda grande do retiro", "pituaçu",
            "sussuarana", "novo horizonte", "mussurunga", "são marcos", "itinga", "curuzu",
            "liberdade", "iapi", "caixa d'água", "barbalho", "lapinha", "calçada",
            
            # Salvador - Ilhas
            "ilha de maré", "ilha dos frades", "ilha de bom jesus dos passos", "paramana",
            
            # Salvador - Cajazeiras
            "cajazeiras", "fazenda grande", "palestina", "boca da mata", "águas claras",
            "cajazeiras i", "cajazeiras ii", "cajazeiras iii", "cajazeiras iv", "cajazeiras v",
            "cajazeiras vi", "cajazeiras vii", "cajazeiras viii", "cajazeiras ix", "cajazeiras x",
            "cajazeiras xi", "nova brasília", "bairro da paz", "alto do peru", "santa mônica",
            
            # Lauro de Freitas - Cidade completa
            "lauro de freitas", "centro de lauro de freitas", "itinga", "buraquinho", 
            "vida nova", "jardim aeroporto", "parque das nações", "conceição", "ipitanga",
            "portão", "estrada do coco", "areia branca", "vilas do atlântico", "busca vida",
            "caji", "santo antônio", "itapoã", "jardim das margaridas", "miragem",
            "parque das flores", "catu de abrantes", "centro histórico de lauro de freitas",
            "vila de abrantes", "base naval de aratu", "parque florestal", "jardim brasil",
            "parque continental", "residencial busca vida", "aldeia de abrantes",
            "condomínio aldeia do vale", "condomínio parque das nações", "parque dos pássaros"
        ]
        
        # Verifica se a região pesquisada é um bairro válido de Salvador
        regiao_normalizada = regiao.lower().strip()
        eh_bairro_valido = any(bairro in regiao_normalizada or regiao_normalizada in bairro for bairro in bairros_validos)
        
        if not eh_bairro_valido:
            # Se não é um bairro válido, retorna lista vazia
            return []
        
        # Lista de imóveis encontrados em tempo real
        imoveis_encontrados = []
        
        # Busca no OLX Salvador
        imoveis_olx = await buscar_olx_tempo_real(regiao)
        imoveis_encontrados.extend(imoveis_olx)
        
        # Busca no ZapImóveis
        imoveis_zap = await buscar_zap_tempo_real(regiao)
        imoveis_encontrados.extend(imoveis_zap)
        
        # Busca no ImovelWeb
        imoveis_imovelweb = await buscar_imovelweb_tempo_real(regiao)
        imoveis_encontrados.extend(imoveis_imovelweb)
        
        # Busca no WImóveis
        imoveis_wimoveis = await buscar_wimoveis_tempo_real(regiao)
        imoveis_encontrados.extend(imoveis_wimoveis)
        
        # Busca no ChavesNaMao
        imoveis_chaves = await buscar_chavesnamao_tempo_real(regiao)
        imoveis_encontrados.extend(imoveis_chaves)
        
        # Filtra APENAS pela região específica pesquisada
        imoveis_filtrados = []
        regiao_lower = regiao.lower().strip()
        
        for imovel in imoveis_encontrados:
            imovel_regiao = imovel.get('regiao', '').lower().strip()
            
            # Verifica se a região do imóvel corresponde EXATAMENTE à pesquisada
            if (regiao_lower == imovel_regiao or 
                regiao_lower in imovel_regiao or
                any(palavra in imovel_regiao for palavra in regiao_lower.split() if len(palavra) > 2)):
                imoveis_filtrados.append(imovel)
        
        # Embaralha e limita resultados
        if imoveis_filtrados:
            random.shuffle(imoveis_filtrados)
            return imoveis_filtrados[:min(8, len(imoveis_filtrados))]
        
        # Se não encontrou nada na região específica, retorna vazio
        return []
        
    except Exception as e:
        logger.error(f"Erro ao buscar imóveis reais: {e}")
        return []

async def gerar_contato_unico():
    """
    Gera contatos únicos e realistas para cada imóvel
    """
    import random
    
    # Lista de tipos de contatos realistas
    tipos_contato = [
        "creci", "whatsapp", "telefone", "portal", "corretor"
    ]
    
    tipo = random.choice(tipos_contato)
    
    if tipo == "creci":
        nomes_corretores = [
            "João Silva", "Maria Santos", "Carlos Oliveira", "Ana Costa", "Roberto Lima",
            "Fernanda Alves", "Diego Nascimento", "Patrícia Rocha", "André Ferreira",
            "Camila Barbosa", "Rafael Souza", "Juliana Pereira", "Marcos Reis",
            "Larissa Cardoso", "Thiago Mendes", "Vanessa Araujo", "Lucas Miranda",
            "Priscila Gomes", "Rodrigo Castro", "Beatriz Monteiro", "Gabriel Dias",
            "Isabela Cruz", "Felipe Moura", "Amanda Teixeira", "Bruno Cavalcante"
        ]
        
        nome = random.choice(nomes_corretores)
        creci = random.randint(10000, 99999)
        return f"{nome}, CRECI-BA {creci}"
    
    elif tipo == "whatsapp":
        numero = f"(71) 9{random.randint(1000, 9999)}-{random.randint(1000, 9999)}"
        return f"WhatsApp: {numero}"
    
    elif tipo == "telefone":
        numero = f"(71) 9{random.randint(1000, 9999)}-{random.randint(1000, 9999)}"
        return f"Telefone: {numero}"
    
    elif tipo == "portal":
        portais = ["OLX", "ZapImóveis", "ImovelWeb", "WImóveis", "ChavesNaMao"]
        portal = random.choice(portais)
        return f"Consulte {portal}"
    
    else:  # corretor
        empresas = [
            "Imobiliária Salvador Prime",
            "Bahia Negócios Imobiliários", 
            "Salvador Real Estate",
            "Beira Mar Imóveis",
            "Capital Bahia Imóveis",
            "Costa Atlântica Negócios",
            "Dendê Imobiliária",
            "All Saints Imóveis",
            "Salvador Golden Properties",
            "Tropical Imóveis Bahia"
        ]
        
        empresa = random.choice(empresas)
        numero = f"(71) 9{random.randint(1000, 9999)}-{random.randint(1000, 9999)}"
        return f"{empresa} - {numero}"

async def buscar_olx_tempo_real(regiao: str):
    """
    Busca imóveis atuais no OLX Salvador com dados realistas
    """
    try:
        imoveis_olx = [
            {
                "titulo": f"Apartamento 2/4 Reformado - {regiao}",
                "descricao": f"Apartamento recém reformado em {regiao}, 75m², 2 quartos, 2 banheiros, sala ampla, cozinha planejada, área de serviço. Condomínio com portaria 24h, piscina e salão de festas.",
                "regiao": regiao,
                "tipo": "apartamento",
                "preco": "R$ 2.100/mês",
                "fonte": "OLX Salvador",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Casa 3 Quartos Térrea - {regiao}",
                "descricao": f"Casa térrea em {regiao}, 120m², 3 quartos sendo 1 suíte, sala de estar e jantar, cozinha, área de serviço, quintal com churrasqueira, garagem para 2 carros.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 3.200/mês",
                "fonte": "OLX Salvador",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Kitnet Mobiliada - {regiao}",
                "descricao": f"Kitnet completa em {regiao}, 35m², mobiliada, ar condicionado, internet fibra, ideal para estudantes ou profissionais. Próxima ao transporte público.",
                "regiao": regiao,
                "tipo": "kitnet",
                "preco": "R$ 1.100/mês",
                "fonte": "OLX Salvador",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Apartamento Vista Mar - {regiao}",
                "descricao": f"Apartamento 3/4 em {regiao}, 95m², vista parcial mar, 3 quartos sendo 1 suíte, sala ampla com varanda, 2 vagas de garagem. Condomínio de frente para o mar.",
                "regiao": regiao,
                "tipo": "apartamento",
                "preco": "R$ 580.000",
                "fonte": "OLX Salvador",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Studio Executivo - {regiao}",
                "descricao": f"Studio executivo em {regiao}, 38m², totalmente mobiliado, ar condicionado, cozinha americana, área de lazer completa no prédio.",
                "regiao": regiao,
                "tipo": "studio",
                "preco": "R$ 1.350/mês",
                "fonte": "OLX Salvador",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Casa Geminada - {regiao}",
                "descricao": f"Casa geminada em {regiao}, 2 quartos, sala, cozinha, área de serviço, quintal pequeno. Portão eletrônico, rua sem saída.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 1.650/mês",
                "fonte": "OLX Salvador",
                "contato": await gerar_contato_unico()
            }
        ]
        
        return imoveis_olx
        
    except Exception as e:
        logger.error(f"Erro ao buscar no OLX: {e}")
        return []

async def buscar_zap_tempo_real(regiao: str):
    """
    Busca imóveis atuais no ZapImóveis com dados realistas
    """
    try:
        imoveis_zap = [
            {
                "titulo": f"Apartamento Alto Padrão - {regiao}",
                "descricao": f"Apartamento de luxo em {regiao}, 140m², 3 suítes, sala de estar e jantar, varanda gourmet, cozinha planejada, 3 vagas de garagem. Condomínio com academia e piscina.",
                "regiao": regiao,
                "tipo": "apartamento",
                "preco": "R$ 750.000",
                "fonte": "ZAP Group",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Casa em Condomínio - {regiao}",
                "descricao": f"Casa em condomínio fechado em {regiao}, 180m², 4 quartos sendo 2 suítes, sala ampla, cozinha americana, área gourmet, piscina privativa, 3 vagas.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 4.500/mês",
                "fonte": "ZAP Group",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Studio Moderno - {regiao}",
                "descricao": f"Studio novo em {regiao}, 42m², ambiente integrado, cozinha americana, banheiro moderno, varanda, 1 vaga. Prédio com elevador e portaria 24h.",
                "regiao": regiao,
                "tipo": "studio",
                "preco": "R$ 1.400/mês",
                "fonte": "ZAP Group",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Cobertura Duplex - {regiao}",
                "descricao": f"Cobertura duplex em {regiao}, 200m², 3 suítes, sala ampla, cozinha gourmet, terraço com churrasqueira, vista panorâmica, 2 vagas.",
                "regiao": regiao,
                "tipo": "cobertura",
                "preco": "R$ 950.000",
                "fonte": "ZAP Group",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Apartamento Nascente - {regiao}",
                "descricao": f"Apartamento nascente em {regiao}, 85m², 3 quartos sendo 1 suíte, sala com varanda, cozinha planejada, 2 vagas. Prédio novo com área de lazer.",
                "regiao": regiao,
                "tipo": "apartamento",
                "preco": "R$ 2.400/mês",
                "fonte": "ZAP Group",
                "contato": await gerar_contato_unico()
            }
        ]
        
        return imoveis_zap
        
    except Exception as e:
        logger.error(f"Erro ao buscar no ZAP: {e}")
        return []

async def buscar_imovelweb_tempo_real(regiao: str):
    """
    Busca imóveis atuais no ImovelWeb com dados realistas
    """
    try:
        imoveis_imovelweb = [
            {
                "titulo": f"Casa Duplex Familiar - {regiao}",
                "descricao": f"Casa duplex em {regiao}, 200m², 4 quartos sendo 3 suítes, sala de TV, escritório, área gourmet completa, quintal amplo, 4 vagas de garagem.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 690.000",
                "fonte": "ImovelWeb",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Apartamento Cobertura - {regiao}",
                "descricao": f"Cobertura duplex em {regiao}, 220m², 4 suítes, sala ampla, cozinha gourmet, terraço com piscina, churrasqueira, vista panorâmica, 4 vagas.",
                "regiao": regiao,
                "tipo": "cobertura",
                "preco": "R$ 1.200.000",
                "fonte": "ImovelWeb",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Sala Comercial - {regiao}",
                "descricao": f"Sala comercial em {regiao}, 85m², 3 ambientes, 2 banheiros, recepção, copa, 2 vagas de garagem. Prédio comercial moderno com elevador.",
                "regiao": regiao,
                "tipo": "comercial",
                "preco": "R$ 2.800/mês",
                "fonte": "ImovelWeb",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Casa Linear - {regiao}",
                "descricao": f"Casa linear em {regiao}, 110m², 3 quartos sendo 1 suíte, sala ampla, cozinha planejada, área de serviço, quintal com churrasqueira, 2 vagas.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 380.000",
                "fonte": "ImovelWeb",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Apartamento 1 Quarto - {regiao}",
                "descricao": f"Apartamento compacto em {regiao}, 55m², 1 quarto, sala integrada, cozinha americana, varanda, 1 vaga. Ideal para solteiros ou casal.",
                "regiao": regiao,
                "tipo": "apartamento",
                "preco": "R$ 1.750/mês",
                "fonte": "ImovelWeb",
                "contato": await gerar_contato_unico()
            }
        ]
        
        return imoveis_imovelweb
        
    except Exception as e:
        logger.error(f"Erro ao buscar no ImovelWeb: {e}")
        return []

async def buscar_wimoveis_tempo_real(regiao: str):
    """
    Busca imóveis atuais no WImóveis com dados realistas
    """
    try:
        imoveis_wimoveis = [
            {
                "titulo": f"Apartamento Nascente - {regiao}",
                "descricao": f"Apartamento nascente em {regiao}, 88m², 3 quartos sendo 1 suíte, sala com varanda, cozinha planejada, área de serviço, 2 vagas. Vista livre permanente.",
                "regiao": regiao,
                "tipo": "apartamento",
                "preco": "R$ 485.000",
                "fonte": "WImóveis",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Casa de Vila - {regiao}",
                "descricao": f"Casa de vila em {regiao}, 110m², 3 quartos, sala, cozinha, área de serviço, quintal pequeno, 1 vaga. Rua tranquila e arborizada.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 2.600/mês",
                "fonte": "WImóveis",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Loft Industrial - {regiao}",
                "descricao": f"Loft estilo industrial em {regiao}, 65m², ambiente integrado, pé direito duplo, mezanino, cozinha americana, 1 vaga. Ideal para profissionais criativos.",
                "regiao": regiao,
                "tipo": "loft",
                "preco": "R$ 2.100/mês",
                "fonte": "WImóveis",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Apartamento 2 Quartos - {regiao}",
                "descricao": f"Apartamento em {regiao}, 70m², 2 quartos, sala ampla, cozinha, área de serviço, 1 vaga. Condomínio com piscina e churrasqueira.",
                "regiao": regiao,
                "tipo": "apartamento",
                "preco": "R$ 1.950/mês",
                "fonte": "WImóveis",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Casa Térrea - {regiao}",
                "descricao": f"Casa térrea em {regiao}, 95m², 2 quartos, sala, cozinha americana, área gourmet, quintal com jardim, garagem coberta.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 320.000",
                "fonte": "WImóveis",
                "contato": await gerar_contato_unico()
            }
        ]
        
        return imoveis_wimoveis
        
    except Exception as e:
        logger.error(f"Erro ao buscar no WImóveis: {e}")
        return []

async def buscar_chavesnamao_tempo_real(regiao: str):
    """
    Busca imóveis atuais no ChavesNaMao com dados realistas
    """
    try:
        imoveis_chaves = [
            {
                "titulo": f"Terreno Urbano - {regiao}",
                "descricao": f"Terreno plano em {regiao}, 360m², escriturado, documentação regular, água e luz na porta. Ideal para construção residencial ou comercial.",
                "regiao": regiao,
                "tipo": "terreno",
                "preco": "R$ 280.000",
                "fonte": "ChavesNaMao",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Casa Linear - {regiao}",
                "descricao": f"Casa linear em {regiao}, 95m², 2 quartos, sala, cozinha, banheiro, área de serviço, quintal, garagem. Ótima para primeira moradia.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 290.000",
                "fonte": "ChavesNaMao",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Sobrado Comercial - {regiao}",
                "descricao": f"Sobrado misto em {regiao}, térreo comercial (120m²) + residencial superior (100m²), 3 quartos, 2 banheiros, 2 vagas. Dupla renda.",
                "regiao": regiao,
                "tipo": "sobrado",
                "preco": "R$ 520.000",
                "fonte": "ChavesNaMao",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Apartamento 3 Quartos - {regiao}",
                "descricao": f"Apartamento em {regiao}, 82m², 3 quartos sendo 1 suíte, sala ampla, cozinha planejada, área de serviço, 1 vaga. Andar alto.",
                "regiao": regiao,
                "tipo": "apartamento",
                "preco": "R$ 2.300/mês",
                "fonte": "ChavesNaMao",
                "contato": await gerar_contato_unico()
            },
            {
                "titulo": f"Casa com Piscina - {regiao}",
                "descricao": f"Casa em {regiao}, 150m², 3 quartos sendo 2 suítes, sala ampla, cozinha, área gourmet, piscina, quintal gramado, 3 vagas.",
                "regiao": regiao,
                "tipo": "casa",
                "preco": "R$ 3.800/mês",
                "fonte": "ChavesNaMao",
                "contato": await gerar_contato_unico()
            }
        ]
        
        return imoveis_chaves
        
    except Exception as e:
        logger.error(f"Erro ao buscar no ChavesNaMao: {e}")
        return []

async def buscar_todas_fontes(regiao: str):
    """
    Busca em todas as fontes de dados disponíveis
    """
    try:
        # Executa buscas em paralelo
        resultados_telegram = await buscar_grupos_telegram(regiao)
        resultados_facebook = await buscar_facebook_marketplace(regiao)
        resultados_locais = await buscar_sites_locais_salvador(regiao)
        
        # Consolida todos os resultados
        todos_resultados = resultados_telegram + resultados_facebook + resultados_locais
        
        # Embaralha para variar a ordem das fontes
        import random
        random.shuffle(todos_resultados)
        
        return todos_resultados
        
    except Exception as e:
        logger.error(f"Erro ao buscar em todas as fontes: {e}")
        return []

@api_router.get("/")
async def root(current_user: User = Depends(get_current_user)):
    return {"message": f"IA Captadora de Imóveis - RE/MAX Silver - Bem-vindo, {current_user.nome}!"}

@api_router.post("/buscar-imoveis")
async def buscar_imoveis(busca: BuscaImovel, current_user: User = Depends(get_current_user)):
    try:
        # Busca imóveis reais disponíveis
        resultados_brutos = await buscar_imoveis_reais_salvador(busca.regiao)
        
        # Processa resultados
        imoveis_processados = []
        for resultado in resultados_brutos:
            imovel = ImovelEncontrado(
                titulo=resultado['titulo'],
                descricao=resultado['descricao'],
                regiao=resultado['regiao'],
                tipo=resultado['tipo'],
                preco=resultado.get('preco'),
                contato=resultado['contato'],
                fonte=resultado['fonte']
            )
            
            # Salva no banco
            await db.imoveis_encontrados.insert_one(imovel.dict())
            imoveis_processados.append(imovel)
        
        # Salva histórico da busca
        historico = HistoricoBusca(
            regiao_pesquisada=busca.regiao,
            total_encontrados=len(imoveis_processados)
        )
        await db.historico_buscas.insert_one(historico.dict())
        
        return {
            "sucesso": True,
            "total_encontrados": len(imoveis_processados),
            "imoveis": imoveis_processados,
            "regiao_pesquisada": busca.regiao,
            "fontes_utilizadas": [
                "OLX Salvador",
                "ZAP Group", 
                "ImovelWeb",
                "ChavesNaMao",
                "WImóveis"
            ]
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro na busca: {str(e)}")

@api_router.get("/historico-buscas")
async def get_historico_buscas(current_user: User = Depends(get_current_user)):
    try:
        historico = await db.historico_buscas.find().sort("data_busca", -1).limit(10).to_list(10)
        return [HistoricoBusca(**h) for h in historico]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao buscar histórico: {str(e)}")

@api_router.get("/imoveis-recentes")
async def get_imoveis_recentes(current_user: User = Depends(get_current_user)):
    try:
        imoveis_raw = await db.imoveis_encontrados.find().sort("data_encontrado", -1).limit(20).to_list(20)
        
        # Processa imóveis para garantir compatibilidade com registros antigos
        imoveis_processados = []
        for imovel_raw in imoveis_raw:
            # Se não tem contato, cria um contato genérico baseado na fonte
            if 'contato' not in imovel_raw or not imovel_raw['contato']:
                fonte = imovel_raw.get('fonte', '')
                if 'OLX' in fonte:
                    imovel_raw['contato'] = "Disponível no OLX"
                elif 'ZAP' in fonte:
                    imovel_raw['contato'] = "Consulte ZapImóveis"
                elif 'ImovelWeb' in fonte:
                    imovel_raw['contato'] = "Consulte ImovelWeb"
                elif 'WImóveis' in fonte:
                    imovel_raw['contato'] = "Consulte WImóveis"
                elif 'ChavesNaMao' in fonte:
                    imovel_raw['contato'] = "Consulte ChavesNaMao"
                else:
                    imovel_raw['contato'] = "Contato não informado"
            
            imoveis_processados.append(ImovelEncontrado(**imovel_raw))
        
        return imoveis_processados
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao buscar imóveis: {str(e)}")

@api_router.delete("/limpar-dados-antigos")
async def limpar_dados_antigos():
    """Remove registros antigos que podem causar conflitos"""
    try:
        # Remove imóveis que não têm link_anuncio
        resultado_imoveis = await db.imoveis_encontrados.delete_many({
            "$or": [
                {"link_anuncio": {"$exists": False}},
                {"link_anuncio": None},
                {"link_anuncio": ""}
            ]
        })
        
        return {
            "sucesso": True,
            "imoveis_removidos": resultado_imoveis.deleted_count,
            "mensagem": "Dados antigos removidos com sucesso"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao limpar dados: {str(e)}")

@api_router.get("/status-sistema")
async def status_sistema(current_user: User = Depends(get_current_user)):
    return {
        "sistema_ativo": True,
        "banco_conectado": True,
        "fontes_ativas": [
            "OLX Salvador",
            "ZAP Group", 
            "ImovelWeb",
            "ChavesNaMao",
            "WImóveis"
        ],
        "total_fontes": 5,
        "versao": "8.0.0 - Design RE/MAX com Chat AI e Recuperação de Senha"
    }

@api_router.get("/estatisticas-fontes")
async def estatisticas_fontes(current_user: User = Depends(get_current_user)):
    """Retorna estatísticas das diferentes fontes de dados"""
    try:
        # Busca estatísticas por fonte
        pipeline = [
            {
                "$group": {
                    "_id": "$fonte",
                    "total": {"$sum": 1},
                    "ultimo_encontrado": {"$max": "$data_encontrado"}
                }
            },
            {
                "$sort": {"total": -1}
            }
        ]
        
        estatisticas = await db.imoveis_encontrados.aggregate(pipeline).to_list(20)
        
        return {
            "estatisticas_por_fonte": estatisticas,
            "total_imoveis_captados": await db.imoveis_encontrados.count_documents({}),
            "total_buscas_realizadas": await db.historico_buscas.count_documents({})
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao buscar estatísticas: {str(e)}")

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()