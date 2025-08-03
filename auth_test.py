import requests
import sys
from datetime import datetime
import json
import re

class REMAXAuthTester:
    def __init__(self, base_url="https://61fe4996-71ec-42cf-afa4-7fe14630e82f.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.token = None
        self.tests_run = 0
        self.tests_passed = 0
        self.test_user_email = "teste@remax.com.br"
        self.test_user_password = "TestPass123!"
        self.test_user_name = "João Corretor"
        self.test_user_creci = "CRECI-BA 12345"

    def run_test(self, name, method, endpoint, expected_status, data=None, headers=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint}" if not endpoint.startswith('http') else endpoint
        test_headers = {'Content-Type': 'application/json'}
        
        if headers:
            test_headers.update(headers)
        
        if self.token and 'Authorization' not in test_headers:
            test_headers['Authorization'] = f'Bearer {self.token}'

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        print(f"   URL: {url}")
        print(f"   Method: {method}")
        print(f"   Expected Status: {expected_status}")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=test_headers)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=test_headers)
            elif method == 'DELETE':
                response = requests.delete(url, headers=test_headers)

            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ PASSED - Status: {response.status_code}")
                try:
                    response_data = response.json()
                    if 'detail' in response_data:
                        print(f"   Response: {response_data['detail']}")
                    return True, response_data
                except:
                    return True, {}
            else:
                print(f"❌ FAILED - Expected {expected_status}, got {response.status_code}")
                try:
                    error_data = response.json()
                    print(f"   Error: {error_data}")
                    return False, error_data
                except:
                    print(f"   Raw Response: {response.text}")
                    return False, {}

        except Exception as e:
            print(f"❌ FAILED - Exception: {str(e)}")
            return False, {}

    def test_invalid_email_registration(self):
        """Test registration with non-RE/MAX emails"""
        print("\n" + "="*60)
        print("TESTING: Invalid Email Domain Registration")
        print("="*60)
        
        invalid_emails = [
            "test@gmail.com",
            "user@yahoo.com", 
            "corretor@hotmail.com",
            "agent@outlook.com"
        ]
        
        all_passed = True
        for email in invalid_emails:
            success, response = self.run_test(
                f"Register with {email}",
                "POST",
                "auth/registro",
                400,
                data={
                    "nome": "Test User",
                    "email": email,
                    "senha": "TestPass123!",
                    "creci": "CRECI-BA 12345"
                }
            )
            
            if success and 'detail' in response:
                expected_message = "Apenas funcionários da RE/MAX com email @remax.com.br podem se cadastrar"
                if expected_message in response['detail']:
                    print(f"✅ Correct error message received")
                else:
                    print(f"❌ Wrong error message: {response['detail']}")
                    all_passed = False
            else:
                all_passed = False
        
        return all_passed

    def test_valid_remax_registration(self):
        """Test registration with valid RE/MAX email"""
        print("\n" + "="*60)
        print("TESTING: Valid RE/MAX Email Registration")
        print("="*60)
        
        success, response = self.run_test(
            "Register with RE/MAX email",
            "POST", 
            "auth/registro",
            200,
            data={
                "nome": self.test_user_name,
                "email": self.test_user_email,
                "senha": self.test_user_password,
                "creci": self.test_user_creci
            }
        )
        
        if success and 'access_token' in response:
            self.token = response['access_token']
            print(f"✅ Registration successful, token received")
            print(f"   User: {response.get('usuario', {}).get('nome', 'Unknown')}")
            print(f"   Email: {response.get('usuario', {}).get('email', 'Unknown')}")
            print(f"   CRECI: {response.get('usuario', {}).get('creci', 'Not provided')}")
            return True
        else:
            print(f"❌ Registration failed or no token received")
            return False

    def test_duplicate_registration(self):
        """Test duplicate email registration"""
        print("\n" + "="*60)
        print("TESTING: Duplicate Email Registration")
        print("="*60)
        
        success, response = self.run_test(
            "Duplicate registration attempt",
            "POST",
            "auth/registro", 
            400,
            data={
                "nome": "Another User",
                "email": self.test_user_email,
                "senha": "AnotherPass123!",
                "creci": "CRECI-BA 54321"
            }
        )
        
        if success and 'detail' in response:
            if "já cadastrado" in response['detail']:
                print(f"✅ Correct duplicate email error message")
                return True
            else:
                print(f"❌ Wrong error message: {response['detail']}")
                return False
        return False

    def test_login_system(self):
        """Test login with valid credentials"""
        print("\n" + "="*60)
        print("TESTING: Login System")
        print("="*60)
        
        # Clear token to test fresh login
        self.token = None
        
        success, response = self.run_test(
            "Login with valid credentials",
            "POST",
            "auth/login",
            200,
            data={
                "email": self.test_user_email,
                "senha": self.test_user_password
            }
        )
        
        if success and 'access_token' in response:
            self.token = response['access_token']
            print(f"✅ Login successful, new token received")
            print(f"   User: {response.get('usuario', {}).get('nome', 'Unknown')}")
            return True
        else:
            print(f"❌ Login failed")
            return False

    def test_invalid_login(self):
        """Test login with invalid credentials"""
        print("\n" + "="*60)
        print("TESTING: Invalid Login Attempts")
        print("="*60)
        
        # Test wrong password
        success, response = self.run_test(
            "Login with wrong password",
            "POST",
            "auth/login",
            401,
            data={
                "email": self.test_user_email,
                "senha": "WrongPassword123!"
            }
        )
        
        # Test non-existent user
        success2, response2 = self.run_test(
            "Login with non-existent email",
            "POST", 
            "auth/login",
            401,
            data={
                "email": "nonexistent@remax.com.br",
                "senha": "SomePassword123!"
            }
        )
        
        return success and success2

    def test_protected_routes_without_token(self):
        """Test protected routes without authentication"""
        print("\n" + "="*60)
        print("TESTING: Protected Routes Without Token")
        print("="*60)
        
        # Clear token
        original_token = self.token
        self.token = None
        
        protected_endpoints = [
            "buscar-imoveis",
            "status-sistema", 
            "historico-buscas",
            "imoveis-recentes",
            "auth/me"
        ]
        
        all_passed = True
        for endpoint in protected_endpoints:
            if endpoint == "buscar-imoveis":
                success, _ = self.run_test(
                    f"Access {endpoint} without token",
                    "POST",
                    endpoint,
                    401,
                    data={"regiao": "Pituba", "tipo_busca": "todos"}
                )
            else:
                success, _ = self.run_test(
                    f"Access {endpoint} without token",
                    "GET", 
                    endpoint,
                    401
                )
            
            if not success:
                all_passed = False
        
        # Restore token
        self.token = original_token
        return all_passed

    def test_protected_routes_with_token(self):
        """Test protected routes with valid token"""
        print("\n" + "="*60)
        print("TESTING: Protected Routes With Valid Token")
        print("="*60)
        
        if not self.token:
            print("❌ No token available for testing")
            return False
        
        # Test status-sistema
        success1, response1 = self.run_test(
            "Access status-sistema with token",
            "GET",
            "status-sistema", 
            200
        )
        
        if success1:
            # Verify version is 7.0.0 - Acesso Corporativo RE/MAX
            expected_version = "7.0.0 - Acesso Corporativo RE/MAX"
            if response1.get('versao') == expected_version:
                print(f"✅ Correct system version: {expected_version}")
            else:
                print(f"❌ Wrong system version: {response1.get('versao')}")
        
        # Test auth/me
        success2, _ = self.run_test(
            "Access auth/me with token",
            "GET",
            "auth/me",
            200
        )
        
        # Test historico-buscas
        success3, _ = self.run_test(
            "Access historico-buscas with token",
            "GET",
            "historico-buscas",
            200
        )
        
        # Test buscar-imoveis
        success4, response4 = self.run_test(
            "Search properties with token",
            "POST",
            "buscar-imoveis",
            200,
            data={"regiao": "Pituba", "tipo_busca": "todos"}
        )
        
        if success4:
            print(f"   Properties found: {response4.get('total_encontrados', 0)}")
            if 'imoveis' in response4:
                print(f"   Sample properties: {len(response4['imoveis'])} items")
        
        return success1 and success2 and success3 and success4

    def test_token_validation(self):
        """Test token validation and user info"""
        print("\n" + "="*60)
        print("TESTING: Token Validation and User Info")
        print("="*60)
        
        if not self.token:
            print("❌ No token available for testing")
            return False
        
        success, response = self.run_test(
            "Get current user info",
            "GET",
            "auth/me",
            200
        )
        
        if success:
            print(f"✅ User info retrieved successfully:")
            print(f"   Nome: {response.get('nome', 'Not found')}")
            print(f"   Email: {response.get('email', 'Not found')}")
            print(f"   CRECI: {response.get('creci', 'Not provided')}")
            
            # Verify user data matches registration
            if (response.get('nome') == self.test_user_name and 
                response.get('email') == self.test_user_email and
                response.get('creci') == self.test_user_creci):
                print(f"✅ User data matches registration data")
                return True
            else:
                print(f"❌ User data doesn't match registration data")
                return False
        
        return False

    def test_pituba_search(self):
        """Test search for Pituba properties"""
        print("\n" + "="*60)
        print("TESTING: Pituba Property Search")
        print("="*60)
        
        if not self.token:
            print("❌ No token available for testing")
            return False
        
        success, response = self.run_test(
            "Search for Pituba properties",
            "POST",
            "buscar-imoveis",
            200,
            data={"regiao": "Pituba", "tipo_busca": "todos"}
        )
        
        if success:
            total_found = response.get('total_encontrados', 0)
            print(f"✅ Pituba search successful - Found {total_found} properties")
            
            if total_found > 0:
                properties = response.get('imoveis', [])
                print(f"   Sample property: {properties[0].get('titulo', 'No title')}")
                print(f"   Property type: {properties[0].get('tipo', 'No type')}")
                print(f"   Price: {properties[0].get('preco', 'No price')}")
                return True
            else:
                print("⚠️  No properties found in Pituba (may be legitimate)")
                return True
        
        return False

    def run_all_tests(self):
        """Run all authentication tests"""
        print("🚀 Starting RE/MAX Silver Authentication System Tests")
        print(f"🌐 Testing against: {self.base_url}")
        print(f"📅 Test started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        test_results = []
        
        # Test 1: Invalid email registration
        test_results.append(("Invalid Email Registration", self.test_invalid_email_registration()))
        
        # Test 2: Valid RE/MAX registration  
        test_results.append(("Valid RE/MAX Registration", self.test_valid_remax_registration()))
        
        # Test 3: Duplicate registration
        test_results.append(("Duplicate Registration Prevention", self.test_duplicate_registration()))
        
        # Test 4: Login system
        test_results.append(("Login System", self.test_login_system()))
        
        # Test 5: Invalid login attempts
        test_results.append(("Invalid Login Prevention", self.test_invalid_login()))
        
        # Test 6: Protected routes without token
        test_results.append(("Route Protection (No Token)", self.test_protected_routes_without_token()))
        
        # Test 7: Protected routes with token
        test_results.append(("Route Access (With Token)", self.test_protected_routes_with_token()))
        
        # Test 8: Token validation
        test_results.append(("Token Validation", self.test_token_validation()))
        
        # Test 9: Pituba search functionality
        test_results.append(("Pituba Property Search", self.test_pituba_search()))
        
        # Print final results
        print("\n" + "="*80)
        print("🏁 FINAL TEST RESULTS")
        print("="*80)
        
        passed_tests = 0
        for test_name, result in test_results:
            status = "✅ PASSED" if result else "❌ FAILED"
            print(f"{status} - {test_name}")
            if result:
                passed_tests += 1
        
        print(f"\n📊 SUMMARY:")
        print(f"   Total API calls: {self.tests_run}")
        print(f"   Successful API calls: {self.tests_passed}")
        print(f"   Test suites passed: {passed_tests}/{len(test_results)}")
        print(f"   Overall success rate: {(passed_tests/len(test_results)*100):.1f}%")
        
        if passed_tests == len(test_results):
            print(f"\n🎉 ALL TESTS PASSED! RE/MAX authentication system is working correctly.")
            return 0
        else:
            print(f"\n⚠️  Some tests failed. Please check the implementation.")
            return 1

def main():
    tester = REMAXAuthTester()
    return tester.run_all_tests()

if __name__ == "__main__":
    sys.exit(main())