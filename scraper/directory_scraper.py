"""
Directory Scraper - Busca teléfonos en directorios públicos argentinos.
Fuentes:
  - Páginas Amarillas Argentina (paginasamarillas.com.ar)
  - Guía Telefónica (telexplorer.com.ar)
  
No requiere API key. Funciona con aiohttp + BeautifulSoup.
"""
import asyncio
import aiohttp
import logging
import re
from typing import List, Any, Optional, Dict, Set
from bs4 import BeautifulSoup
from urllib.parse import quote_plus

logger = logging.getLogger(__name__)


class DirectoryScraper:
    """
    Busca datos de contacto en directorios públicos argentinos.
    Se usa como última capa de enriquecimiento para leads que aún
    no tienen teléfono después de Google Maps, website crawl, y OSINT.
    """
    
    def __init__(self, timeout: int = 15):
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml',
            'Accept-Language': 'es-AR,es;q=0.9'
        }
        # Regex para teléfonos argentinos
        self.phone_patterns = [
            re.compile(r'\+?54\s*9?\s*\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'0\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'\(\d{2,4}\)\s?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'15[\s\-]?\d{3,4}[\s\-]?\d{4}'),
        ]
    
    async def enrich_leads(self, negocios: List[Any], ubicacion: str) -> List[Any]:
        """
        Enriquece leads que NO tienen teléfono buscando en directorios públicos.
        Solo procesa leads a los que les falta el teléfono.
        """
        leads_sin_tel = [n for n in negocios if not n.telefono]
        
        if not leads_sin_tel:
            logger.info("📒 Directorios: Todos los leads ya tienen teléfono. Skip.")
            return negocios
        
        logger.info(f"📒 Directorios Públicos: Buscando teléfonos para {len(leads_sin_tel)} leads...")
        
        sem = asyncio.Semaphore(3)  # Max 3 requests concurrentes
        
        async def _search_single(negocio):
            async with sem:
                try:
                    phone = await self._search_directories(negocio.nombre, ubicacion)
                    if phone:
                        negocio.telefono = phone
                        logger.info(f"      📞 Directorio → {phone} ({negocio.nombre})")
                except Exception as e:
                    logger.debug(f"      Directorio error {negocio.nombre}: {e}")
                return negocio
        
        tasks = [_search_single(n) for n in leads_sin_tel]
        await asyncio.gather(*tasks)
        
        encontrados = sum(1 for n in leads_sin_tel if n.telefono)
        logger.info(f"   ✅ Directorios: {encontrados}/{len(leads_sin_tel)} teléfonos encontrados")
        
        return negocios
    
    async def _search_directories(self, nombre: str, ciudad: str) -> Optional[str]:
        """Busca en múltiples directorios. Retorna el primer teléfono encontrado."""
        
        async with aiohttp.ClientSession(timeout=self.timeout) as session:
            # Intentar Páginas Amarillas primero
            phone = await self._search_paginas_amarillas(session, nombre, ciudad)
            if phone:
                return phone
            
            # Fallback: TeleExplorer
            phone = await self._search_telexplorer(session, nombre, ciudad)
            if phone:
                return phone
            
            # Fallback: Buscar en Google directo con aiohttp
            phone = await self._search_google_direct(session, nombre, ciudad)
            if phone:
                return phone
        
        return None
    
    async def _search_paginas_amarillas(self, session: aiohttp.ClientSession, nombre: str, ciudad: str) -> Optional[str]:
        """Busca en Páginas Amarillas Argentina"""
        try:
            query = quote_plus(f"{nombre}")
            # Usar la búsqueda de Páginas Amarillas
            url = f"https://www.paginasamarillas.com.ar/buscar/q/{query}/loc/{quote_plus(ciudad)}"
            
            async with session.get(url, headers=self.headers, ssl=False) as resp:
                if resp.status == 200:
                    html = await resp.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Buscar teléfonos en la página de resultados
                    # Páginas Amarillas pone los teléfonos en spans con clase específica
                    phone_elements = soup.find_all(['span', 'a'], attrs={'class': re.compile(r'phone|tel|numero', re.I)})
                    for el in phone_elements:
                        text = el.get_text(strip=True)
                        phone = self._validate_phone(text)
                        if phone:
                            return phone
                    
                    # Fallback: buscar tel: links
                    for a in soup.find_all('a', href=True):
                        if a['href'].startswith('tel:'):
                            phone = a['href'].replace('tel:', '').strip()
                            if self._validate_phone(phone):
                                return phone
                    
                    # Fallback: regex en todo el HTML del primer resultado
                    phone = self._extract_phone_regex(html)
                    if phone:
                        return phone
                        
        except Exception as e:
            logger.debug(f"      Páginas Amarillas error: {e}")
        
        return None
    
    async def _search_telexplorer(self, session: aiohttp.ClientSession, nombre: str, ciudad: str) -> Optional[str]:
        """Busca en TeleExplorer"""
        try:
            query = quote_plus(f"{nombre} {ciudad}")
            url = f"https://www.telexplorer.com.ar/buscar/?txt={query}"
            
            async with session.get(url, headers=self.headers, ssl=False) as resp:
                if resp.status == 200:
                    html = await resp.text()
                    phone = self._extract_phone_regex(html)
                    if phone:
                        return phone
                        
        except Exception as e:
            logger.debug(f"      TeleExplorer error: {e}")
        
        return None
    
    async def _search_google_direct(self, session: aiohttp.ClientSession, nombre: str, ciudad: str) -> Optional[str]:
        """
        Busca en Google directamente (sin API) parseando el HTML.
        Google a menudo muestra el teléfono en el Knowledge Panel.
        """
        try:
            query = quote_plus(f"{nombre} {ciudad} teléfono")
            url = f"https://www.google.com/search?q={query}&hl=es&gl=ar"
            
            google_headers = {
                **self.headers,
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'
            }
            
            async with session.get(url, headers=google_headers, ssl=False) as resp:
                if resp.status == 200:
                    html = await resp.text()
                    soup = BeautifulSoup(html, 'html.parser')
                    
                    # Google Knowledge Panel: buscar data-attrid="kc:/collection/knowledge_panels/has_phone"
                    phone_panel = soup.find(attrs={'data-attrid': re.compile(r'phone', re.I)})
                    if phone_panel:
                        text = phone_panel.get_text()
                        phone = self._extract_phone_regex(text)
                        if phone:
                            return phone
                    
                    # Buscar en aria-labels
                    for el in soup.find_all(attrs={'aria-label': re.compile(r'teléfono|tel[eé]fono|phone|llamar', re.I)}):
                        text = el.get_text()
                        phone = self._extract_phone_regex(text)
                        if phone:
                            return phone
                    
                    # Regex general en snippets (los primeros 5000 chars para no parsear todo)
                    snippet_text = html[:8000]
                    phone = self._extract_phone_regex(snippet_text)
                    if phone:
                        return phone
                        
        except Exception as e:
            logger.debug(f"      Google Direct error: {e}")
        
        return None
    
    def _extract_phone_regex(self, text: str) -> Optional[str]:
        """Extrae teléfono usando regex de los patterns configurados"""
        for pattern in self.phone_patterns:
            matches = pattern.findall(text)
            for match in matches:
                if self._validate_phone(match):
                    return match.strip()
        return None
    
    def _validate_phone(self, phone: str) -> bool:
        """Valida que un string parece un teléfono real"""
        if not phone:
            return False
        digits = re.sub(r'\D', '', phone)
        # Teléfonos argentinos: entre 7 y 15 dígitos
        if len(digits) < 7 or len(digits) > 15:
            return False
        # No puede ser solo ceros o unos
        if digits == '0' * len(digits) or digits == '1' * len(digits):
            return False
        # No puede ser un año (2020, 2021, etc.)
        if len(digits) == 4 and digits.startswith('20'):
            return False
        return True
