"""
Script de test pour analyser la page de recherche TED
"""

import requests
from bs4 import BeautifulSoup
import re

BASE_URL = "https://ted.europa.eu"
SEARCH_URL = f"{BASE_URL}/en/search/result"

def test_search_page(cpv_code="72000000"):
    """Teste l'extraction des notice IDs depuis une page de recherche"""
    
    params = {
        'classification-cpv': cpv_code,
        'search-scope': 'ALL',
        'scope': 'ALL',
        'onlyLatestVersions': 'false',
        'sortColumn': 'publication-number',
        'sortOrder': 'DESC',
        'page': 1
    }
    
    print(f"🔍 Testing search for CPV: {cpv_code}")
    print(f"URL: {SEARCH_URL}")
    print(f"Params: {params}\n")
    
    try:
        response = requests.get(SEARCH_URL, params=params, timeout=30)
        response.raise_for_status()
        
        print(f"✅ Status: {response.status_code}")
        print(f"✅ Content-Type: {response.headers.get('Content-Type')}")
        print(f"✅ Content-Length: {len(response.text)} chars\n")
        
        # Sauvegarder le HTML pour analyse
        with open('data/search_page_debug.html', 'w', encoding='utf-8') as f:
            f.write(response.text)
        print("💾 HTML saved to: data/search_page_debug.html\n")
        
        # Parser avec BeautifulSoup
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Méthode 1: Chercher tous les liens
        print("="*70)
        print("METHOD 1: Search all links with /notice/")
        print("="*70)
        
        notice_ids = set()
        for link in soup.find_all('a', href=True):
            href = link['href']
            if '/notice/' in href:
                print(f"  Found link: {href}")
                # Extraire l'ID
                match = re.search(r'/notice/(?:-/detail/)?(\d{6}-\d{4})', href)
                if match:
                    notice_id = match.group(1)
                    notice_ids.add(notice_id)
                    print(f"    → Extracted ID: {notice_id}")
        
        print(f"\n📊 Total notice IDs found (Method 1): {len(notice_ids)}")
        print(f"IDs: {sorted(list(notice_ids)[:10])}...\n")
        
        # Méthode 2: Chercher les classes spécifiques
        print("="*70)
        print("METHOD 2: Search by class names")
        print("="*70)
        
        # Chercher les éléments qui pourraient contenir les notices
        result_items = soup.find_all(['div', 'article', 'li'], class_=re.compile(r'(result|notice|item|card)', re.I))
        print(f"  Found {len(result_items)} result items\n")
        
        for idx, item in enumerate(result_items[:3], 1):
            print(f"  Item {idx}:")
            print(f"    Classes: {item.get('class')}")
            # Chercher les liens dans cet item
            links = item.find_all('a', href=True)
            for link in links:
                if '/notice/' in link['href']:
                    print(f"    Link: {link['href']}")
        
        # Méthode 3: Regex dans tout le texte
        print("\n" + "="*70)
        print("METHOD 3: Regex in full text")
        print("="*70)
        
        text = soup.get_text()
        text_matches = re.findall(r'\b(\d{6}-\d{4})\b', text)
        text_ids = set(text_matches)
        print(f"  Found {len(text_ids)} IDs in text")
        print(f"  Sample: {list(text_ids)[:5]}\n")
        
        # Méthode 4: Chercher les data-attributes
        print("="*70)
        print("METHOD 4: Search data-* attributes")
        print("="*70)
        
        for elem in soup.find_all(attrs=lambda x: x and any('notice' in str(k).lower() for k in x.keys())):
            print(f"  Element: {elem.name}")
            print(f"    Attributes: {elem.attrs}")
        
        # Conclusion
        print("\n" + "="*70)
        print("SUMMARY")
        print("="*70)
        print(f"Total unique notice IDs found: {len(notice_ids)}")
        if notice_ids:
            print(f"Sample IDs: {list(notice_ids)[:5]}")
        else:
            print("⚠️ NO NOTICE IDs FOUND!")
            print("The HTML structure might be JavaScript-rendered.")
            print("Check data/search_page_debug.html manually.")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_search_page()