"""
Google Custom Search API - Motor de búsqueda avanzado para enriquecimiento de leads.
Usa la API gratuita de Google (100 queries/día).
Si no hay API key configurada, se omite silenciosamente.
"""
import asyncio
import logging
import re
import os
from typing import Optional, Dict, List, Any

logger = logging.getLogger(__name__)

try:
    import requests
except ImportError:
    requests = None


class GoogleSearchAPI:
    """
    Busca información de contacto usando Google Custom Search API.
    Mucho más preciso que DuckDuckGo para encontrar teléfonos y datos específicos.
    
    Config requerida en .env:
        GOOGLE_API_KEY=tu_api_key
        GOOGLE_CSE_ID=tu_custom_search_engine_id
    """
    
    def __init__(self):
        self.api_key = os.getenv("GOOGLE_API_KEY", "").strip()
        self.cse_id = os.getenv("GOOGLE_CSE_ID", "").strip()
        self.enabled = bool(self.api_key and self.cse_id)
        self.queries_used = 0
        self.MAX_DAILY_QUERIES = 95  # Dejamos margen de 5 del límite de 100
        
        # Regex para teléfonos argentinos
        self.phone_patterns = [
            # +54 9 351 123-4567
            re.compile(r'\+?54\s*9?\s*\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            # 0351-456-7890
            re.compile(r'0\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            # (351) 456-7890
            re.compile(r'\(\d{2,4}\)\s?\d{3,4}[\s\-]?\d{4}'),
            # 15-5678-1234
            re.compile(r'15[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            # Genérico: secuencia de 10+ dígitos con separadores
            re.compile(r'(?<!\d)[\+]?\d[\d\s\-\.]{8,15}\d(?!\d)'),
        ]
        
        self.email_pattern = re.compile(
            r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}',
            re.IGNORECASE
        )
        
        if self.enabled:
            logger.info("✅ Google Custom Search API configurada y activa")
        else:
            logger.info("ℹ️ Google Custom Search API no configurada (sin API key). Se omitirá esta capa.")
    
    async def enrich_leads(self, negocios: List[Any], ubicacion: str) -> List[Any]:
        """Enriquece leads que les falten datos usando Google Search API"""
        if not self.enabled:
            return negocios
        
        sem = asyncio.Semaphore(3)  # Max 3 búsquedas concurrentes
        
        async def _enrich_single(negocio):
            async with sem:
                if self.queries_used >= self.MAX_DAILY_QUERIES:
                    return negocio
                
                missing_phone = not negocio.telefono
                missing_email = not negocio.email
                missing_socials = not negocio.socials.get('instagram')
                
                if not (missing_phone or missing_email or missing_socials):
                    return negocio  # Ya tiene todo
                
                try:
                    data = await asyncio.to_thread(
                        self._search_business_info, 
                        negocio.nombre, 
                        ubicacion
                    )
                    
                    if missing_phone and data.get('phone'):
                        negocio.telefono = data['phone']
                        logger.info(f"      📞 Google API → Teléfono: {negocio.telefono} ({negocio.nombre})")
                    
                    if missing_email and data.get('email'):
                        negocio.email = data['email']
                        logger.info(f"      📧 Google API → Email: {negocio.email} ({negocio.nombre})")
                    
                    if data.get('socials'):
                        for platform, url in data['socials'].items():
                            if platform not in negocio.socials:
                                negocio.socials[platform] = url
                
                except Exception as e:
                    logger.warning(f"      ⚠️ Google API error para {negocio.nombre}: {e}")
                
                return negocio
        
        logger.info(f"🔍 Google Custom Search: Enriqueciendo {len(negocios)} leads...")
        tasks = [_enrich_single(n) for n in negocios]
        await asyncio.gather(*tasks)
        logger.info(f"   ✅ Google API: {self.queries_used} queries usadas de {self.MAX_DAILY_QUERIES} disponibles")
        
        return negocios
    
    def _search_business_info(self, nombre: str, ciudad: str) -> Dict[str, Any]:
        """Ejecuta búsqueda en Google Custom Search API"""
        data = {'phone': None, 'email': None, 'socials': {}}
        
        if not self.enabled or not requests:
            return data
        
        try:
            # Query optimizada para datos de contacto
            query = f'"{nombre}" {ciudad} teléfono contacto'
            
            params = {
                'key': self.api_key,
                'cx': self.cse_id,
                'q': query,
                'num': 5,  # 5 resultados
                'lr': 'lang_es',
                'gl': 'ar'  # Resultados de Argentina
            }
            
            response = requests.get(
                'https://www.googleapis.com/customsearch/v1',
                params=params,
                timeout=10
            )
            self.queries_used += 1
            
            if response.status_code == 200:
                results = response.json()
                items = results.get('items', [])
                
                for item in items:
                    snippet = item.get('snippet', '')
                    title = item.get('title', '')
                    link = item.get('link', '')
                    text = f"{title} {snippet}"
                    
                    # Buscar teléfono
                    if not data['phone']:
                        phone = self._extract_phone(text)
                        if phone:
                            data['phone'] = phone
                    
                    # Buscar email
                    if not data['email']:
                        email = self._extract_email(text)
                        if email:
                            data['email'] = email
                    
                    # Buscar redes sociales en los links
                    self._extract_social_from_link(link, data['socials'])
            
            elif response.status_code == 429:
                logger.warning("⚠️ Google API: Rate limit alcanzado")
                self.queries_used = self.MAX_DAILY_QUERIES  # Parar
            
            else:
                logger.warning(f"⚠️ Google API HTTP {response.status_code}")
                
        except Exception as e:
            logger.warning(f"⚠️ Google Search API error: {e}")
        
        return data
    
    def _extract_phone(self, text: str) -> Optional[str]:
        """Extrae el primer teléfono válido del texto"""
        for pattern in self.phone_patterns:
            matches = pattern.findall(text)
            for match in matches:
                # Limpiar
                clean = re.sub(r'[^\d+]', '', match)
                # Validar longitud razonable (teléfonos argentinos: 10-13 dígitos)
                digits_only = re.sub(r'\D', '', clean)
                if 7 <= len(digits_only) <= 15:
                    return match.strip()
        return None
    
    def _extract_email(self, text: str) -> Optional[str]:
        """Extrae email válido del texto"""
        matches = self.email_pattern.findall(text)
        for email in matches:
            email_lower = email.lower()
            # Filtrar basura
            if any(ext in email_lower for ext in ['.png', '.jpg', '.gif', '.svg', '.css', '.js']):
                continue
            if any(spam in email_lower for spam in ['example.com', 'wixpress', 'sentry', 'noreply']):
                continue
            return email_lower
        return None
    
    def _extract_social_from_link(self, link: str, socials: dict):
        """Detecta si un link es de red social"""
        social_domains = {
            'instagram': 'instagram.com',
            'facebook': 'facebook.com',
            'tiktok': 'tiktok.com',
        }
        for platform, domain in social_domains.items():
            if domain in link and platform not in socials:
                if 'share' not in link and 'intent' not in link:
                    socials[platform] = link
