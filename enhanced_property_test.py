#!/usr/bin/env python3
"""
Enhanced Property Search Testing for RE/MAX Silver
Tests specific functionality requested in the review:
1. Property Search with Salvador neighborhoods
2. Contact Generation verification
3. Property field validation
4. Authentication requirements
5. Error handling for invalid regions
"""

import requests
import sys
import json
import time
import random

class EnhancedPropertyTester:
    def __init__(self, base_url="https://61fe4996-71ec-42cf-afa4-7fe14630e82f.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.token = None
        self.test_results = []
        self.tests_run = 0
        self.tests_passed = 0

    def log_test(self, name, success, details=""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            status = "✅ PASSOU"
        else:
            status = "❌ FALHOU"
        
        result = {
            "test": name,
            "status": status,
            "details": details
        }
        self.test_results.append(result)
        print(f"{status} - {name}")
        if details:
            print(f"   Detalhes: {details}")

    def setup_authentication(self):
        """Setup authentication for testing"""
        print("🔐 CONFIGURANDO AUTENTICAÇÃO...")
        
        # Create test user
        timestamp = int(time.time())
        test_email = f"teste{timestamp}@remax.com.br"
        
        user_data = {
            "nome": "Teste Enhanced Property",
            "email": test_email,
            "senha": "TesteProp@123",
            "creci": "CRECI-BA 54321"
        }
        
        try:
            response = requests.post(f"{self.api_url}/auth/registro", json=user_data, timeout=30)
            if response.status_code == 200:
                data = response.json()
                self.token = data.get('access_token')
                self.log_test("Configuração de Autenticação", True, f"Token obtido para {test_email}")
                return True
            else:
                self.log_test("Configuração de Autenticação", False, f"Erro no registro: {response.status_code}")
                return False
        except Exception as e:
            self.log_test("Configuração de Autenticação", False, f"Erro de conexão: {str(e)}")
            return False

    def test_property_search_neighborhoods(self):
        """Test property search with specific Salvador neighborhoods"""
        print("\n🏠 TESTANDO BUSCA POR BAIRROS DE SALVADOR...")
        
        if not self.token:
            self.log_test("Busca por Bairros", False, "Token não disponível")
            return

        # Test specific neighborhoods mentioned in review
        neighborhoods = ["Pituba", "Barra", "Ondina", "Lauro de Freitas"]
        
        for neighborhood in neighborhoods:
            try:
                headers = {'Authorization': f'Bearer {self.token}', 'Content-Type': 'application/json'}
                search_data = {
                    "regiao": neighborhood,
                    "tipo_busca": "todos"
                }
                
                response = requests.post(f"{self.api_url}/buscar-imoveis", 
                                       json=search_data, headers=headers, timeout=30)
                
                if response.status_code == 200:
                    data = response.json()
                    if data.get('sucesso'):
                        properties = data.get('imoveis', [])
                        total = data.get('total_encontrados', 0)
                        
                        if total > 0:
                            # Verify property structure
                            sample_property = properties[0]
                            required_fields = ['titulo', 'descricao', 'regiao', 'tipo', 'preco', 'fonte', 'contato']
                            missing_fields = [field for field in required_fields if field not in sample_property]
                            
                            if not missing_fields:
                                self.log_test(f"Busca {neighborhood} - Estrutura", True, 
                                            f"{total} imóveis com todos os campos obrigatórios")
                            else:
                                self.log_test(f"Busca {neighborhood} - Estrutura", False, 
                                            f"Campos faltando: {missing_fields}")
                            
                            # Verify contact information
                            contacts_with_info = [p for p in properties if p.get('contato') and p['contato'].strip()]
                            if len(contacts_with_info) == len(properties):
                                self.log_test(f"Busca {neighborhood} - Contatos", True, 
                                            "Todos os imóveis têm informações de contato")
                            else:
                                self.log_test(f"Busca {neighborhood} - Contatos", False, 
                                            f"Apenas {len(contacts_with_info)}/{len(properties)} têm contato")
                        else:
                            self.log_test(f"Busca {neighborhood} - Resultados", True, 
                                        "Busca executada (nenhum imóvel encontrado)")
                    else:
                        self.log_test(f"Busca {neighborhood}", False, "Resposta indica falha")
                else:
                    self.log_test(f"Busca {neighborhood}", False, f"Status code: {response.status_code}")
                    
            except Exception as e:
                self.log_test(f"Busca {neighborhood}", False, f"Erro: {str(e)}")

    def test_contact_generation_variety(self):
        """Test contact generation variety and formats"""
        print("\n📞 TESTANDO VARIEDADE DE CONTATOS...")
        
        if not self.token:
            self.log_test("Geração de Contatos", False, "Token não disponível")
            return

        try:
            headers = {'Authorization': f'Bearer {self.token}', 'Content-Type': 'application/json'}
            search_data = {
                "regiao": "Pituba",
                "tipo_busca": "todos"
            }
            
            response = requests.post(f"{self.api_url}/buscar-imoveis", 
                                   json=search_data, headers=headers, timeout=30)
            
            if response.status_code == 200:
                data = response.json()
                properties = data.get('imoveis', [])
                
                if properties:
                    contacts = [p.get('contato', '') for p in properties]
                    unique_contacts = set(contacts)
                    
                    # Check for different contact types
                    contact_types = {
                        'CRECI': any('CRECI' in contact for contact in contacts),
                        'WhatsApp': any('WhatsApp' in contact for contact in contacts),
                        'Telefone': any('Telefone' in contact for contact in contacts),
                        'Portal': any(any(portal in contact for portal in ['OLX', 'ZAP', 'ImovelWeb', 'WImóveis', 'ChavesNaMao']) for contact in contacts),
                        'Corretor/Empresa': any(any(word in contact for word in ['Imobiliária', 'Negócios', 'Real Estate']) for contact in contacts)
                    }
                    
                    found_types = [k for k, v in contact_types.items() if v]
                    
                    if len(found_types) >= 3:
                        self.log_test("Variedade de Contatos", True, 
                                    f"Encontrados {len(found_types)} tipos: {found_types}")
                    else:
                        self.log_test("Variedade de Contatos", False, 
                                    f"Poucos tipos encontrados: {found_types}")
                    
                    # Check uniqueness
                    if len(unique_contacts) > len(contacts) * 0.7:  # At least 70% unique
                        self.log_test("Unicidade de Contatos", True, 
                                    f"{len(unique_contacts)}/{len(contacts)} contatos únicos")
                    else:
                        self.log_test("Unicidade de Contatos", False, 
                                    f"Muitos contatos duplicados: {len(unique_contacts)}/{len(contacts)}")
                else:
                    self.log_test("Geração de Contatos", False, "Nenhum imóvel encontrado para teste")
            else:
                self.log_test("Geração de Contatos", False, f"Erro na busca: {response.status_code}")
                
        except Exception as e:
            self.log_test("Geração de Contatos", False, f"Erro: {str(e)}")

    def test_property_types_variety(self):
        """Test that different portals return varied property types"""
        print("\n🏢 TESTANDO VARIEDADE DE TIPOS DE IMÓVEIS...")
        
        if not self.token:
            self.log_test("Variedade de Tipos", False, "Token não disponível")
            return

        try:
            headers = {'Authorization': f'Bearer {self.token}', 'Content-Type': 'application/json'}
            
            # Test multiple neighborhoods to get variety
            all_properties = []
            for neighborhood in ["Pituba", "Barra", "Ondina"]:
                search_data = {
                    "regiao": neighborhood,
                    "tipo_busca": "todos"
                }
                
                response = requests.post(f"{self.api_url}/buscar-imoveis", 
                                       json=search_data, headers=headers, timeout=30)
                
                if response.status_code == 200:
                    data = response.json()
                    properties = data.get('imoveis', [])
                    all_properties.extend(properties)
            
            if all_properties:
                # Check property types
                property_types = set(p.get('tipo', '').lower() for p in all_properties)
                property_types = {t for t in property_types if t}  # Remove empty strings
                
                expected_types = {'apartamento', 'casa', 'kitnet', 'studio', 'cobertura', 'terreno', 'comercial', 'loft', 'sobrado'}
                found_types = property_types.intersection(expected_types)
                
                if len(found_types) >= 5:
                    self.log_test("Variedade de Tipos de Imóveis", True, 
                                f"Encontrados {len(found_types)} tipos: {sorted(found_types)}")
                else:
                    self.log_test("Variedade de Tipos de Imóveis", False, 
                                f"Poucos tipos encontrados: {sorted(found_types)}")
                
                # Check source variety
                sources = set(p.get('fonte', '') for p in all_properties)
                sources = {s for s in sources if s}  # Remove empty strings
                
                if len(sources) >= 3:
                    self.log_test("Variedade de Fontes", True, 
                                f"Encontradas {len(sources)} fontes: {sorted(sources)}")
                else:
                    self.log_test("Variedade de Fontes", False, 
                                f"Poucas fontes encontradas: {sorted(sources)}")
            else:
                self.log_test("Variedade de Tipos", False, "Nenhum imóvel encontrado para análise")
                
        except Exception as e:
            self.log_test("Variedade de Tipos", False, f"Erro: {str(e)}")

    def test_invalid_region_handling(self):
        """Test error handling for invalid regions"""
        print("\n❌ TESTANDO TRATAMENTO DE REGIÕES INVÁLIDAS...")
        
        if not self.token:
            self.log_test("Regiões Inválidas", False, "Token não disponível")
            return

        invalid_regions = [
            "Região Inexistente XYZ",
            "São Paulo",  # Valid city but not in Salvador
            "Rio de Janeiro",
            "Bairro Fictício 123",
            ""  # Empty string
        ]
        
        for region in invalid_regions:
            try:
                headers = {'Authorization': f'Bearer {self.token}', 'Content-Type': 'application/json'}
                search_data = {
                    "regiao": region,
                    "tipo_busca": "todos"
                }
                
                response = requests.post(f"{self.api_url}/buscar-imoveis", 
                                       json=search_data, headers=headers, timeout=30)
                
                if response.status_code == 200:
                    data = response.json()
                    total = data.get('total_encontrados', 0)
                    
                    if total == 0:
                        self.log_test(f"Região Inválida: '{region}'", True, 
                                    "Retornou corretamente 0 imóveis")
                    else:
                        self.log_test(f"Região Inválida: '{region}'", False, 
                                    f"Deveria retornar 0, mas retornou {total}")
                else:
                    # Some invalid regions might return error codes, which is also acceptable
                    if response.status_code in [400, 404]:
                        self.log_test(f"Região Inválida: '{region}'", True, 
                                    f"Retornou erro apropriado: {response.status_code}")
                    else:
                        self.log_test(f"Região Inválida: '{region}'", False, 
                                    f"Status inesperado: {response.status_code}")
                        
            except Exception as e:
                self.log_test(f"Região Inválida: '{region}'", False, f"Erro: {str(e)}")

    def test_authentication_requirement(self):
        """Test that endpoints require proper JWT authentication"""
        print("\n🔒 TESTANDO REQUISITOS DE AUTENTICAÇÃO...")
        
        # Test without token
        try:
            search_data = {
                "regiao": "Pituba",
                "tipo_busca": "todos"
            }
            
            response = requests.post(f"{self.api_url}/buscar-imoveis", 
                                   json=search_data, timeout=30)
            
            if response.status_code == 401:
                self.log_test("Autenticação Obrigatória - Busca", True, 
                            "Endpoint rejeitou corretamente requisição sem token")
            else:
                self.log_test("Autenticação Obrigatória - Busca", False, 
                            f"Deveria retornar 401, mas retornou {response.status_code}")
                
        except Exception as e:
            self.log_test("Autenticação Obrigatória - Busca", False, f"Erro: {str(e)}")
        
        # Test chat endpoint without token
        try:
            chat_data = {"message": "Teste sem autenticação"}
            
            response = requests.post(f"{self.api_url}/chat", 
                                   json=chat_data, timeout=30)
            
            if response.status_code == 401:
                self.log_test("Autenticação Obrigatória - Chat", True, 
                            "Endpoint rejeitou corretamente requisição sem token")
            else:
                self.log_test("Autenticação Obrigatória - Chat", False, 
                            f"Deveria retornar 401, mas retornou {response.status_code}")
                
        except Exception as e:
            self.log_test("Autenticação Obrigatória - Chat", False, f"Erro: {str(e)}")

    def test_chat_functionality(self):
        """Test chat AI functionality"""
        print("\n🤖 TESTANDO FUNCIONALIDADE DO CHAT AI...")
        
        if not self.token:
            self.log_test("Chat AI", False, "Token não disponível")
            return

        test_messages = [
            "Olá, como você pode me ajudar?",
            "Quais documentos preciso para vender um imóvel?",
            "Como funciona o financiamento?",
            "Dicas de captação"
        ]
        
        for message in test_messages:
            try:
                headers = {'Authorization': f'Bearer {self.token}', 'Content-Type': 'application/json'}
                chat_data = {"message": message}
                
                response = requests.post(f"{self.api_url}/chat", 
                                       json=chat_data, headers=headers, timeout=30)
                
                if response.status_code == 200:
                    data = response.json()
                    if 'response' in data and data['response'].strip():
                        response_length = len(data['response'])
                        if response_length > 50:  # Meaningful response
                            self.log_test(f"Chat: '{message[:20]}...'", True, 
                                        f"Resposta de {response_length} caracteres")
                        else:
                            self.log_test(f"Chat: '{message[:20]}...'", False, 
                                        "Resposta muito curta")
                    else:
                        self.log_test(f"Chat: '{message[:20]}...'", False, 
                                    "Resposta vazia ou inválida")
                else:
                    self.log_test(f"Chat: '{message[:20]}...'", False, 
                                f"Status code: {response.status_code}")
                    
            except Exception as e:
                self.log_test(f"Chat: '{message[:20]}...'", False, f"Erro: {str(e)}")

    def run_enhanced_tests(self):
        """Run all enhanced property search tests"""
        print("🚀 INICIANDO TESTES APRIMORADOS DE BUSCA DE IMÓVEIS")
        print("=" * 80)
        
        start_time = time.time()
        
        # Setup authentication first
        if not self.setup_authentication():
            print("❌ Falha na configuração de autenticação. Abortando testes.")
            return False
        
        # Run all tests
        self.test_property_search_neighborhoods()
        self.test_contact_generation_variety()
        self.test_property_types_variety()
        self.test_invalid_region_handling()
        self.test_authentication_requirement()
        self.test_chat_functionality()
        
        end_time = time.time()
        duration = end_time - start_time
        
        # Final report
        print("\n" + "=" * 80)
        print("📊 RELATÓRIO FINAL DOS TESTES APRIMORADOS")
        print("=" * 80)
        print(f"⏱️  Tempo total: {duration:.2f} segundos")
        print(f"📝 Testes executados: {self.tests_run}")
        print(f"✅ Testes aprovados: {self.tests_passed}")
        print(f"❌ Testes falharam: {self.tests_run - self.tests_passed}")
        print(f"📊 Taxa de sucesso: {(self.tests_passed/self.tests_run*100):.1f}%")
        
        # Failed tests details
        failed_tests = [test for test in self.test_results if "❌" in test["status"]]
        if failed_tests:
            print(f"\n❌ TESTES QUE FALHARAM ({len(failed_tests)}):")
            for test in failed_tests:
                print(f"   • {test['test']}: {test['details']}")
        
        # Passed tests summary
        passed_tests = [test for test in self.test_results if "✅" in test["status"]]
        if passed_tests:
            print(f"\n✅ TESTES QUE PASSARAM ({len(passed_tests)}):")
            for test in passed_tests:
                print(f"   • {test['test']}: {test['details']}")
        
        return self.tests_passed == self.tests_run

def main():
    """Main function"""
    print("🏠 TESTES APRIMORADOS - RE/MAX SILVER PROPERTY SEARCH")
    print("Focado nas funcionalidades solicitadas na revisão")
    print()
    
    tester = EnhancedPropertyTester()
    success = tester.run_enhanced_tests()
    
    if success:
        print("\n🎉 TODOS OS TESTES APRIMORADOS PASSARAM!")
        return 0
    else:
        print("\n⚠️  ALGUNS TESTES FALHARAM. Verifique os detalhes acima.")
        return 1

if __name__ == "__main__":
    sys.exit(main())