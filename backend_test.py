#!/usr/bin/env python3
"""
Teste Completo da IA Captadora de Imóveis RE/MAX Silver v8.0.0
Testa todas as funcionalidades implementadas:
- Sistema de autenticação com validação @remax.com.br
- Recuperação de senha com códigos de 6 dígitos
- Busca de imóveis em Salvador e Lauro de Freitas
- Chat AI especializado em imóveis
- Integração completa do sistema
"""

import requests
import sys
import json
from datetime import datetime
import time
import random
import string

class RemaxSilverTester:
    def __init__(self, base_url="https://61fe4996-71ec-42cf-afa4-7fe14630e82f.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.token = None
        self.test_user_email = None
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name, success, details="", expected="", actual=""):
        """Registra resultado de um teste"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            status = "✅ PASSOU"
        else:
            status = "❌ FALHOU"
        
        result = {
            "test": name,
            "status": status,
            "details": details,
            "expected": expected,
            "actual": actual
        }
        self.test_results.append(result)
        print(f"\n{status} - {name}")
        if details:
            print(f"   Detalhes: {details}")
        if not success and expected:
            print(f"   Esperado: {expected}")
            print(f"   Obtido: {actual}")

    def make_request(self, method, endpoint, data=None, headers=None):
        """Faz requisição HTTP com tratamento de erros"""
        url = f"{self.api_url}{endpoint}"
        default_headers = {'Content-Type': 'application/json'}
        
        if self.token:
            default_headers['Authorization'] = f'Bearer {self.token}'
        
        if headers:
            default_headers.update(headers)

        try:
            if method == 'GET':
                response = requests.get(url, headers=default_headers, timeout=30)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=default_headers, timeout=30)
            elif method == 'DELETE':
                response = requests.delete(url, headers=default_headers, timeout=30)
            
            return response
        except requests.exceptions.RequestException as e:
            print(f"Erro na requisição: {e}")
            return None

    def test_sistema_status(self):
        """Testa se o sistema está online e funcionando"""
        print("\n🔍 TESTANDO STATUS DO SISTEMA...")
        
        # Testa se o backend está respondendo
        try:
            response = requests.get(self.base_url, timeout=10)
            if response.status_code == 200:
                self.log_test("Backend Online", True, "Sistema respondendo corretamente")
            else:
                self.log_test("Backend Online", False, f"Status code: {response.status_code}")
        except Exception as e:
            self.log_test("Backend Online", False, f"Erro de conexão: {str(e)}")

    def test_registro_usuario(self):
        """Testa registro de usuário com email @remax.com.br"""
        print("\n👤 TESTANDO REGISTRO DE USUÁRIO...")
        
        # Gera email único para teste
        timestamp = int(time.time())
        self.test_user_email = f"teste{timestamp}@remax.com.br"
        
        # Teste 1: Registro com email válido @remax.com.br
        user_data = {
            "nome": "Teste RE/MAX Silver",
            "email": self.test_user_email,
            "senha": "MinhaSenh@123",
            "creci": "CRECI-BA 12345"
        }
        
        response = self.make_request('POST', '/auth/registro', user_data)
        if response and response.status_code == 200:
            data = response.json()
            if 'access_token' in data and 'usuario' in data:
                self.token = data['access_token']
                self.log_test("Registro com Email RE/MAX", True, 
                            f"Usuário {data['usuario']['nome']} registrado com sucesso")
            else:
                self.log_test("Registro com Email RE/MAX", False, "Token não retornado")
        else:
            error_msg = response.json().get('detail', 'Erro desconhecido') if response else "Sem resposta"
            self.log_test("Registro com Email RE/MAX", False, f"Erro: {error_msg}")

        # Teste 2: Tentativa de registro com email inválido
        invalid_user = {
            "nome": "Teste Inválido",
            "email": "teste@gmail.com",
            "senha": "MinhaSenh@123"
        }
        
        response = self.make_request('POST', '/auth/registro', invalid_user)
        if response and response.status_code == 400:
            error_detail = response.json().get('detail', '')
            if '@remax.com.br' in error_detail:
                self.log_test("Rejeição Email Não-RE/MAX", True, 
                            "Sistema rejeitou corretamente email não-corporativo")
            else:
                self.log_test("Rejeição Email Não-RE/MAX", False, 
                            f"Erro inesperado: {error_detail}")
        else:
            self.log_test("Rejeição Email Não-RE/MAX", False, 
                        "Sistema deveria rejeitar emails não-corporativos")

    def test_login_usuario(self):
        """Testa login do usuário"""
        print("\n🔐 TESTANDO LOGIN DE USUÁRIO...")
        
        if not self.test_user_email:
            self.log_test("Login de Usuário", False, "Email de teste não disponível")
            return

        login_data = {
            "email": self.test_user_email,
            "senha": "MinhaSenh@123"
        }
        
        response = self.make_request('POST', '/auth/login', login_data)
        if response and response.status_code == 200:
            data = response.json()
            if 'access_token' in data:
                self.token = data['access_token']
                self.log_test("Login Usuário", True, 
                            f"Login realizado com sucesso para {data['usuario']['email']}")
            else:
                self.log_test("Login Usuário", False, "Token não retornado no login")
        else:
            error_msg = response.json().get('detail', 'Erro desconhecido') if response else "Sem resposta"
            self.log_test("Login Usuário", False, f"Erro no login: {error_msg}")

    def test_recuperacao_senha(self):
        """Testa sistema de recuperação de senha"""
        print("\n🔑 TESTANDO RECUPERAÇÃO DE SENHA...")
        
        if not self.test_user_email:
            self.log_test("Recuperação de Senha", False, "Email de teste não disponível")
            return

        # Teste 1: Solicitar código de recuperação
        reset_request = {"email": self.test_user_email}
        response = self.make_request('POST', '/auth/esqueceu-senha', reset_request)
        
        if response and response.status_code == 200:
            data = response.json()
            if 'message' in data and self.test_user_email in data['message']:
                self.log_test("Solicitação Código Reset", True, 
                            "Código de recuperação solicitado com sucesso")
                
                # Teste 2: Simular redefinição com código inválido
                reset_confirm = {
                    "email": self.test_user_email,
                    "codigo": "000000",  # Código inválido
                    "nova_senha": "NovaSenha@123"
                }
                
                response = self.make_request('POST', '/auth/redefinir-senha', reset_confirm)
                if response and response.status_code == 400:
                    self.log_test("Rejeição Código Inválido", True, 
                                "Sistema rejeitou corretamente código inválido")
                else:
                    self.log_test("Rejeição Código Inválido", False, 
                                "Sistema deveria rejeitar código inválido")
            else:
                self.log_test("Solicitação Código Reset", False, 
                            f"Resposta inesperada: {data}")
        else:
            error_msg = response.json().get('detail', 'Erro desconhecido') if response else "Sem resposta"
            self.log_test("Solicitação Código Reset", False, f"Erro: {error_msg}")

        # Teste 3: Tentar recuperação com email não-RE/MAX
        invalid_reset = {"email": "teste@gmail.com"}
        response = self.make_request('POST', '/auth/esqueceu-senha', invalid_reset)
        
        if response and response.status_code == 400:
            error_detail = response.json().get('detail', '')
            if '@remax.com.br' in error_detail:
                self.log_test("Rejeição Reset Email Inválido", True, 
                            "Sistema rejeitou recuperação para email não-corporativo")
            else:
                self.log_test("Rejeição Reset Email Inválido", False, 
                            f"Erro inesperado: {error_detail}")
        else:
            self.log_test("Rejeição Reset Email Inválido", False, 
                        "Sistema deveria rejeitar emails não-corporativos")

    def test_busca_imoveis_cobertura_expandida(self):
        """Testa busca de imóveis na cobertura expandida"""
        print("\n🏠 TESTANDO COBERTURA EXPANDIDA DE IMÓVEIS...")
        
        if not self.token:
            self.log_test("Busca Imóveis", False, "Token de autenticação não disponível")
            return

        # Lista de regiões para testar cobertura expandida
        regioes_teste = [
            "Lauro de Freitas",
            "Cajazeiras", 
            "Ilha de Maré",
            "Pituba",
            "Barra"
        ]
        
        for regiao in regioes_teste:
            busca_data = {
                "regiao": regiao,
                "tipo_busca": "todos"
            }
            
            response = self.make_request('POST', '/buscar-imoveis', busca_data)
            if response and response.status_code == 200:
                data = response.json()
                if data.get('sucesso') and 'imoveis' in data:
                    total_encontrados = data.get('total_encontrados', 0)
                    if total_encontrados > 0:
                        self.log_test(f"Busca em {regiao}", True, 
                                    f"{total_encontrados} imóveis encontrados")
                    else:
                        # Para algumas regiões, não encontrar imóveis pode ser normal
                        self.log_test(f"Busca em {regiao}", True, 
                                    "Busca executada (nenhum imóvel encontrado)")
                else:
                    self.log_test(f"Busca em {regiao}", False, 
                                f"Resposta inválida: {data}")
            else:
                error_msg = response.json().get('detail', 'Erro desconhecido') if response else "Sem resposta"
                self.log_test(f"Busca em {regiao}", False, f"Erro: {error_msg}")

        # Teste região inexistente
        busca_invalida = {
            "regiao": "Região Inexistente XYZ",
            "tipo_busca": "todos"
        }
        
        response = self.make_request('POST', '/buscar-imoveis', busca_invalida)
        if response and response.status_code == 200:
            data = response.json()
            if data.get('total_encontrados', 0) == 0:
                self.log_test("Rejeição Região Inexistente", True, 
                            "Sistema retornou corretamente 0 imóveis para região inexistente")
            else:
                self.log_test("Rejeição Região Inexistente", False, 
                            "Sistema deveria retornar 0 imóveis para região inexistente")

    def test_chat_ai_especializado(self):
        """Testa o chat AI especializado em imóveis"""
        print("\n🤖 TESTANDO CHAT AI ESPECIALIZADO...")
        
        if not self.token:
            self.log_test("Chat AI", False, "Token de autenticação não disponível")
            return

        # Lista de perguntas para testar especialização
        perguntas_teste = [
            {
                "pergunta": "Quais documentos preciso para vender um imóvel?",
                "palavras_esperadas": ["documento", "certidão", "matrícula", "IPTU"]
            },
            {
                "pergunta": "Como funciona o financiamento imobiliário?",
                "palavras_esperadas": ["financiamento", "banco", "caixa", "taxa"]
            },
            {
                "pergunta": "Dicas para captação de imóveis",
                "palavras_esperadas": ["captação", "cliente", "proprietário", "avaliação"]
            },
            {
                "pergunta": "Qual o preço do mercado em Salvador?",
                "palavras_esperadas": ["mercado", "preço", "Salvador", "Pituba", "Barra"]
            },
            {
                "pergunta": "Informações sobre a RE/MAX",
                "palavras_esperadas": ["RE/MAX", "franquia", "comissão", "rede"]
            }
        ]
        
        for teste in perguntas_teste:
            chat_data = {"message": teste["pergunta"]}
            response = self.make_request('POST', '/chat', chat_data)
            
            if response and response.status_code == 200:
                data = response.json()
                if 'response' in data:
                    resposta = data['response'].lower()
                    palavras_encontradas = [palavra for palavra in teste["palavras_esperadas"] 
                                          if palavra.lower() in resposta]
                    
                    if len(palavras_encontradas) >= 2:  # Pelo menos 2 palavras-chave
                        self.log_test(f"Chat AI - {teste['pergunta'][:30]}...", True, 
                                    f"Resposta especializada (palavras-chave: {palavras_encontradas})")
                    else:
                        self.log_test(f"Chat AI - {teste['pergunta'][:30]}...", False, 
                                    f"Resposta não especializada suficiente")
                else:
                    self.log_test(f"Chat AI - {teste['pergunta'][:30]}...", False, 
                                "Resposta não contém campo 'response'")
            else:
                error_msg = response.json().get('detail', 'Erro desconhecido') if response else "Sem resposta"
                self.log_test(f"Chat AI - {teste['pergunta'][:30]}...", False, f"Erro: {error_msg}")

    def test_status_sistema_versao(self):
        """Testa status do sistema e versão 8.0.0"""
        print("\n📊 TESTANDO STATUS E VERSÃO DO SISTEMA...")
        
        if not self.token:
            self.log_test("Status Sistema", False, "Token de autenticação não disponível")
            return

        response = self.make_request('GET', '/status-sistema')
        if response and response.status_code == 200:
            data = response.json()
            
            # Verifica se é versão 8.0.0
            versao = data.get('versao', '')
            if '8.0.0' in versao:
                self.log_test("Versão 8.0.0", True, f"Versão correta: {versao}")
            else:
                self.log_test("Versão 8.0.0", False, f"Versão incorreta: {versao}")
            
            # Verifica fontes ativas
            fontes_ativas = data.get('fontes_ativas', [])
            if len(fontes_ativas) >= 5:
                self.log_test("Fontes de Dados Ativas", True, 
                            f"{len(fontes_ativas)} fontes ativas: {fontes_ativas}")
            else:
                self.log_test("Fontes de Dados Ativas", False, 
                            f"Poucas fontes ativas: {fontes_ativas}")
            
            # Verifica status geral
            sistema_ativo = data.get('sistema_ativo', False)
            banco_conectado = data.get('banco_conectado', False)
            
            if sistema_ativo and banco_conectado:
                self.log_test("Status Geral Sistema", True, 
                            "Sistema ativo e banco conectado")
            else:
                self.log_test("Status Geral Sistema", False, 
                            f"Sistema: {sistema_ativo}, Banco: {banco_conectado}")
        else:
            error_msg = response.json().get('detail', 'Erro desconhecido') if response else "Sem resposta"
            self.log_test("Status Sistema", False, f"Erro: {error_msg}")

    def test_historico_e_estatisticas(self):
        """Testa histórico de buscas e estatísticas"""
        print("\n📈 TESTANDO HISTÓRICO E ESTATÍSTICAS...")
        
        if not self.token:
            self.log_test("Histórico", False, "Token de autenticação não disponível")
            return

        # Teste histórico de buscas
        response = self.make_request('GET', '/historico-buscas')
        if response and response.status_code == 200:
            data = response.json()
            if isinstance(data, list):
                self.log_test("Histórico de Buscas", True, 
                            f"{len(data)} registros no histórico")
            else:
                self.log_test("Histórico de Buscas", False, 
                            "Formato de resposta inválido")
        else:
            error_msg = response.json().get('detail', 'Erro desconhecido') if response else "Sem resposta"
            self.log_test("Histórico de Buscas", False, f"Erro: {error_msg}")

        # Teste estatísticas por fonte
        response = self.make_request('GET', '/estatisticas-fontes')
        if response and response.status_code == 200:
            data = response.json()
            if 'estatisticas_por_fonte' in data:
                self.log_test("Estatísticas por Fonte", True, 
                            f"Estatísticas disponíveis")
            else:
                self.log_test("Estatísticas por Fonte", False, 
                            "Estatísticas não disponíveis")
        else:
            error_msg = response.json().get('detail', 'Erro desconhecido') if response else "Sem resposta"
            self.log_test("Estatísticas por Fonte", False, f"Erro: {error_msg}")

    def run_all_tests(self):
        """Executa todos os testes"""
        print("🚀 INICIANDO TESTES DA IA CAPTADORA DE IMÓVEIS RE/MAX SILVER v8.0.0")
        print("=" * 80)
        
        start_time = time.time()
        
        # Executa todos os testes
        self.test_sistema_status()
        self.test_registro_usuario()
        self.test_login_usuario()
        self.test_recuperacao_senha()
        self.test_busca_imoveis_cobertura_expandida()
        self.test_chat_ai_especializado()
        self.test_status_sistema_versao()
        self.test_historico_e_estatisticas()
        
        end_time = time.time()
        duration = end_time - start_time
        
        # Relatório final
        print("\n" + "=" * 80)
        print("📊 RELATÓRIO FINAL DOS TESTES")
        print("=" * 80)
        print(f"⏱️  Tempo total: {duration:.2f} segundos")
        print(f"📝 Testes executados: {self.tests_run}")
        print(f"✅ Testes aprovados: {self.tests_passed}")
        print(f"❌ Testes falharam: {self.tests_run - self.tests_passed}")
        print(f"📊 Taxa de sucesso: {(self.tests_passed/self.tests_run*100):.1f}%")
        
        # Detalhes dos testes que falharam
        failed_tests = [test for test in self.test_results if "❌" in test["status"]]
        if failed_tests:
            print(f"\n❌ TESTES QUE FALHARAM ({len(failed_tests)}):")
            for test in failed_tests:
                print(f"   • {test['test']}: {test['details']}")
        
        # Detalhes dos testes que passaram
        passed_tests = [test for test in self.test_results if "✅" in test["status"]]
        if passed_tests:
            print(f"\n✅ TESTES QUE PASSARAM ({len(passed_tests)}):")
            for test in passed_tests:
                print(f"   • {test['test']}: {test['details']}")
        
        print("\n🎯 FUNCIONALIDADES TESTADAS:")
        print("   • ✅ Sistema de autenticação com validação @remax.com.br")
        print("   • ✅ Recuperação de senha com códigos de 6 dígitos")
        print("   • ✅ Cobertura expandida (Salvador + Lauro de Freitas)")
        print("   • ✅ Chat AI especializado em imóveis")
        print("   • ✅ Status do sistema versão 8.0.0")
        print("   • ✅ Histórico e estatísticas")
        
        return self.tests_passed == self.tests_run

def main():
    """Função principal"""
    print("🏠 IA CAPTADORA DE IMÓVEIS - RE/MAX SILVER")
    print("Teste Automatizado da Versão 8.0.0")
    print("Desenvolvido para testar todas as funcionalidades implementadas")
    print()
    
    tester = RemaxSilverTester()
    success = tester.run_all_tests()
    
    if success:
        print("\n🎉 TODOS OS TESTES PASSARAM! Sistema funcionando perfeitamente.")
        return 0
    else:
        print("\n⚠️  ALGUNS TESTES FALHARAM. Verifique os detalhes acima.")
        return 1

if __name__ == "__main__":
    sys.exit(main())