#!/usr/bin/env python3
"""
Debug script to examine the actual property response structure
"""

import requests
import json
import time

def debug_property_response():
    base_url = "https://61fe4996-71ec-42cf-afa4-7fe14630e82f.preview.emergentagent.com"
    api_url = f"{base_url}/api"
    
    # Create test user and get token
    timestamp = int(time.time())
    test_email = f"debug{timestamp}@remax.com.br"
    
    user_data = {
        "nome": "Debug User",
        "email": test_email,
        "senha": "Debug@123",
        "creci": "CRECI-BA 99999"
    }
    
    try:
        # Register user
        response = requests.post(f"{api_url}/auth/registro", json=user_data, timeout=30)
        if response.status_code != 200:
            print(f"❌ Erro no registro: {response.status_code}")
            return
        
        token = response.json().get('access_token')
        print(f"✅ Token obtido: {token[:20]}...")
        
        # Search for properties
        headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
        search_data = {
            "regiao": "Pituba",
            "tipo_busca": "todos"
        }
        
        response = requests.post(f"{api_url}/buscar-imoveis", 
                               json=search_data, headers=headers, timeout=30)
        
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Busca realizada com sucesso")
            print(f"📊 Total encontrados: {data.get('total_encontrados', 0)}")
            
            if data.get('imoveis'):
                print("\n🔍 ESTRUTURA DO PRIMEIRO IMÓVEL:")
                first_property = data['imoveis'][0]
                print(json.dumps(first_property, indent=2, ensure_ascii=False))
                
                print(f"\n📋 CAMPOS DISPONÍVEIS:")
                for key, value in first_property.items():
                    print(f"   • {key}: {type(value).__name__} = {str(value)[:50]}...")
                
                print(f"\n🔍 VERIFICANDO CAMPO 'contato':")
                if 'contato' in first_property:
                    print(f"   ✅ Campo 'contato' existe: {first_property['contato']}")
                else:
                    print(f"   ❌ Campo 'contato' NÃO existe")
                    print(f"   📝 Campos disponíveis: {list(first_property.keys())}")
            else:
                print("❌ Nenhum imóvel encontrado")
        else:
            print(f"❌ Erro na busca: {response.status_code}")
            print(f"   Resposta: {response.text}")
            
    except Exception as e:
        print(f"❌ Erro: {str(e)}")

if __name__ == "__main__":
    debug_property_response()