"""
Script de téléchargement des PDF avec Selenium (JavaScript support)
Usage: python scripts/download_pdfs_selenium.py

VERSION DE TEST AVEC LIMITE DE 50 PDFs
"""

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import time
import json
import requests
from pathlib import Path
from datetime import datetime
from typing import List, Set
import sys

# Configuration
CPV_CODES = [
    "72000000",
    "72200000",
    "72300000",
    "72500000",
    "79411000"
]

BASE_URL = "https://ted.europa.eu"
SEARCH_URL_TEMPLATE = f"{BASE_URL}/en/search/result?classification-cpv={{cpv}}&search-scope=ALL&scope=ALL&onlyLatestVersions=false&sortColumn=publication-number&sortOrder=DESC&page={{page}}"

# Paramètres
TIMEOUT = 30
RATE_LIMIT = 2
MAX_PAGES_PER_CPV = 10
PDF_DIR = Path("data/pdfs")
METADATA_FILE = Path("data/download_metadata.json")
MAX_PDFS_LIMIT = 50  # ⚠️ LIMITE POUR PHASE DE TEST - Augmentez en production

class TEDSeleniumDownloader:
    """Téléchargeur avec Selenium pour support JavaScript"""
    
    def __init__(self):
        self.driver = self._setup_driver()
        self.session = requests.Session()
        
        PDF_DIR.mkdir(parents=True, exist_ok=True)
        
        self.stats = {
            "total_searches": 0,
            "total_notice_ids_found": 0,
            "total_pdfs_downloaded": 0,
            "total_skipped": 0,
            "errors": 0,
            "start_time": datetime.now().isoformat()
        }
        
        self.downloaded_ids: Set[str] = self._load_downloaded_ids()
        self.pdfs_downloaded_this_run = 0  # Compteur pour cette exécution
    
    def _setup_driver(self):
        """Configure Chrome en mode headless"""
        print("🔧 Setting up Chrome WebDriver...")
        
        chrome_options = Options()
        chrome_options.add_argument("--headless")  # Mode sans interface
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        
        print("✅ Chrome WebDriver ready\n")
        return driver
    
    def _load_downloaded_ids(self) -> Set[str]:
        if METADATA_FILE.exists():
            with open(METADATA_FILE, 'r') as f:
                metadata = json.load(f)
                return set(metadata.get("downloaded_ids", []))
        return set()
    
    def _save_metadata(self):
        metadata = {
            "stats": self.stats,
            "downloaded_ids": list(self.downloaded_ids),
            "last_update": datetime.now().isoformat()
        }
        with open(METADATA_FILE, 'w') as f:
            json.dump(metadata, f, indent=2)
    
    def extract_notice_ids_from_page(self, cpv_code: str, page: int) -> List[str]:
        """Extrait les 5 premiers notice IDs d'une page de recherche avec Selenium"""
        url = SEARCH_URL_TEMPLATE.format(cpv=cpv_code, page=page)
        MAX_NOTICES_PER_PAGE = 5  # Limiter à 5 notices par page
        
        try:
            print(f"  🔍 Page {page}...", end=' ', flush=True)
            
            self.driver.get(url)
            
            # Attendre que les résultats se chargent (max 10s)
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Attendre un peu pour que le JavaScript s'exécute
            time.sleep(3)
            
            # Méthode 1: Chercher les liens vers les notices
            notice_ids = set()
            
            links = self.driver.find_elements(By.CSS_SELECTOR, "a[href*='/notice/']")
            
            for link in links:
                # Arrêter si on a 5 notices
                if len(notice_ids) >= MAX_NOTICES_PER_PAGE:
                    break
                
                href = link.get_attribute("href")
                if href and "/notice/" in href:
                    # Extraire l'ID (format: 117121-2026)
                    parts = href.split("/")
                    for part in parts:
                        if "-" in part and len(part) >= 11:  # Format XXXXXX-YYYY
                            notice_id = part
                            if notice_id.count("-") == 1:
                                num, year = notice_id.split("-")
                                if num.isdigit() and year.isdigit() and len(year) == 4:
                                    notice_ids.add(notice_id)
                                    break
            
            print(f"Found {len(notice_ids)} notices")
            return list(notice_ids)
            
        except Exception as e:
            print(f"❌ Error: {e}")
            self.stats["errors"] += 1
            return []
    
    def download_pdf(self, notice_id: str) -> bool:
        """Télécharge un PDF"""
        # Vérifier si la limite est atteinte
        if self.pdfs_downloaded_this_run >= MAX_PDFS_LIMIT:
            print(f"    ⛔ Limite de {MAX_PDFS_LIMIT} PDFs atteinte - ARRÊT")
            return None  # Signal pour arrêter
        
        pdf_path = PDF_DIR / f"{notice_id}.pdf"
        
        if notice_id in self.downloaded_ids or pdf_path.exists():
            print(f"    ⏭️  {notice_id}")
            self.stats["total_skipped"] += 1
            return True
        
        # URL en français au lieu d'anglais
        pdf_url = f"{BASE_URL}/fr/notice/{notice_id}/pdf"
        
        try:
            print(f"    📥 {notice_id}...", end=' ', flush=True)
            
            response = self.session.get(pdf_url, timeout=TIMEOUT, stream=True)
            response.raise_for_status()
            
            content_type = response.headers.get('Content-Type', '').lower()
            if 'pdf' not in content_type and 'octet-stream' not in content_type:
                print(f"⚠️ Not PDF")
                return False
            
            with open(pdf_path, 'wb') as f:
                for chunk in response.iter_content(8192):
                    f.write(chunk)
            
            size_kb = pdf_path.stat().st_size / 1024
            
            if size_kb < 5:
                print(f"⚠️ Too small")
                pdf_path.unlink()
                return False
            
            print(f"✅ {size_kb:.0f} KB")
            
            self.downloaded_ids.add(notice_id)
            self.stats["total_pdfs_downloaded"] += 1
            self.pdfs_downloaded_this_run += 1  # Incrémenter le compteur
            
            time.sleep(RATE_LIMIT)
            return True
            
        except Exception as e:
            print(f"❌ {type(e).__name__}")
            self.stats["errors"] += 1
            return False
    
    def download_all_for_cpv(self, cpv_code: str) -> bool:
        """Télécharge tous les PDF pour un CPV
        Retourne False si la limite est atteinte"""
        print(f"\n{'='*70}")
        print(f"📦 CPV {cpv_code}")
        print(f"{'='*70}")
        
        self.stats["total_searches"] += 1
        all_notice_ids = []
        
        for page in range(1, MAX_PAGES_PER_CPV + 1):
            notice_ids = self.extract_notice_ids_from_page(cpv_code, page)
            
            if not notice_ids:
                print(f"  ℹ️  No more results")
                break
            
            all_notice_ids.extend(notice_ids)
        
        all_notice_ids = list(set(all_notice_ids))
        self.stats["total_notice_ids_found"] += len(all_notice_ids)
        
        if not all_notice_ids:
            print(f"  ⚠️  No notices found")
            return True
        
        print(f"\n  📊 Found {len(all_notice_ids)} notices")
        print(f"  📥 Downloading PDFs... (Limite: {MAX_PDFS_LIMIT})\n")
        
        for idx, notice_id in enumerate(all_notice_ids, 1):
            if idx % 10 == 0:
                print(f"    [{idx}/{len(all_notice_ids)}]")
            
            result = self.download_pdf(notice_id)
            if result is None:  # Limite atteinte
                self._save_metadata()
                return False
        
        self._save_metadata()
        return True
    
    def download_all_talan_cpv(self):
        """Télécharge tous les PDFs"""
        print("\n" + "="*70)
        print("🚀 TED EUROPA PDF DOWNLOADER (SELENIUM)")
        print("="*70)
        print(f"📂 Output: {PDF_DIR.absolute()}")
        print(f"⏱️  Rate: {RATE_LIMIT}s")
        print(f"📄 Pages: {MAX_PAGES_PER_CPV}/CPV")
        print(f"🔢 CPVs: {len(CPV_CODES)}")
        print(f"⚠️  LIMITE TEST: {MAX_PDFS_LIMIT} PDFs max")
        print("="*70)
        
        try:
            for i, cpv_code in enumerate(CPV_CODES, 1):
                print(f"\n[{i}/{len(CPV_CODES)}]", end=' ')
                
                should_continue = self.download_all_for_cpv(cpv_code)
                if not should_continue:
                    print(f"\n⛔ Limite atteinte - Arrêt du scraping")
                    break
        finally:
            self.driver.quit()
            print("\n🔧 Browser closed")
        
        self._print_final_stats()
    
    def _print_final_stats(self):
        self.stats["end_time"] = datetime.now().isoformat()
        
        print("\n" + "="*70)
        print("📊 STATISTICS")
        print("="*70)
        print(f"  CPV searches: {self.stats['total_searches']}")
        print(f"  Notice IDs: {self.stats['total_notice_ids_found']}")
        print(f"  PDFs downloaded: {self.stats['total_pdfs_downloaded']}")
        print(f"  Skipped: {self.stats['total_skipped']}")
        print(f"  Errors: {self.stats['errors']}")
        print(f"  Total on disk: {len(list(PDF_DIR.glob('*.pdf')))}")
        print(f"  ⚠️  LIMITE TEST: {MAX_PDFS_LIMIT} PDFs")
        print("="*70)
        print(f"✅ Complete!")
        print(f"📂 {PDF_DIR.absolute()}")
        print("="*70)

def main():
    try:
        downloader = TEDSeleniumDownloader()
        downloader.download_all_talan_cpv()
    except KeyboardInterrupt:
        print("\n⚠️  Interrupted")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()