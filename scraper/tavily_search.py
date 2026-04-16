"""
Tavily Search API - Motor de búsqueda optimizado para IA y Agentes.
Reemplaza a Google Custom Search debido a sus nuevas restricciones de 2026.
Tavily es mucho más potente para extraer datos "limpios" de negocios.
"""
import asyncio
import aiohttp
import logging
import re
import os
from typing import Optional, Dict, List, Any

logger = logging.getLogger(__name__)

class TavilySearch:
    """
    Busca información de contacto usando Tavily API.
    Configuración requerida en .env:
        TAVILY_API_KEY=tu_api_key
    """
    
    def __init__(self, timeout: int = 20):
        self.api_key = os.getenv("TAVILY_API_KEY", "").strip()
        self.enabled = bool(self.api_key)
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        
        # Regex para teléfonos argentinos (reforzado)
        self.phone_patterns = [
            re.compile(r'\+54\s*9?\s*\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'0\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'\(\d{2,4}\)\s?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'(?<!\d)15[\s\-]?\d{3,4}[\s\-]?\d{4}(?!\d)'),
        ]
        
        self.email_pattern = re.compile(
            r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}',
            re.IGNORECASE
        )
        
        if self.enabled:
            logger.info("🚀 Tavily Search API activa - Motor de IA detectado")
        else:
            logger.info("ℹ️ Tavily API no configurada. Saltando esta capa.")
    
    async def enrich_leads(self, negocios: List[Any], ubicacion: str) -> List[Any]:
        """Enriquece leads usando Tavily AI Search"""
        if not self.enabled:
            return negocios
            
        # Filtrar leads que REALMENTE necesiten datos para no gastar créditos
        leads_pendientes = [n for n in negocios if not (n.telefono and n.email and n.socials.get('instagram'))]
        
        if not leads_pendientes:
            logger.info("🤖 Tavily: Todos los leads ya están completos. Skip.")
            return negocios

        logger.info(f"🤖 Tavily AI Search: Enriqueciendo {len(leads_pendientes)} leads con inteligencia artificial...")
        
        sem = asyncio.Semaphore(5)  # Tavily aguanta buena concurrencia
        
        async def _enrich_single(negocio):
            async with sem:
                try:
                    # Query optimizada para Tavily ("AI search query")
                    query = f"datos de contacto {negocio.nombre} en {ubicacion} telefono email instagram whatsapp"
                    
                    data = await self._search_tavily(query)
                    
                    if not negocio.telefono and data.get('phone'):
                        negocio.telefono = data['phone']
                        logger.info(f"      📞 Tavily AI → {negocio.telefono} ({negocio.nombre})")
                    
                    if not negocio.email and data.get('email'):
                        negocio.email = data['email']
                        logger.info(f"      📧 Tavily AI → {negocio.email} ({negocio.nombre})")
                    
                    if data.get('socials'):
                        for platform, url in data['socials'].items():
                            if platform not in negocio.socials:
                                negocio.socials[platform] = url
                                logger.info(f"      📱 Tavily AI → {platform} ({negocio.nombre})")
                
                except Exception as e:
                    logger.debug(f"      Tavily error {negocio.nombre}: {e}")
                
                return negocio
        
        tasks = [_enrich_single(n) for n in leads_pendientes]
        await asyncio.gather(*tasks)
        
        return negocios
    
    async def _search_tavily(self, query: str) -> Dict[str, Any]:
        """Ejecuta búsqueda en Tavily API usando REST"""
        data = {'phone': None, 'email': None, 'socials': {}}
        
        url = "https://api.tavily.com/search"
        payload = {
            "api_key": self.api_key,
            "query": query,
            "search_depth": "advanced", # "advanced" para más precisión en datos de contacto
            "include_answer": False,
            "max_results": 5
        }
        
        try:
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.post(url, json=payload) as resp:
                    if resp.status == 200:
                        results = await resp.json()
                        raw_results = results.get('results', [])
                        
                        # Unir todo el texto de los snippets para buscar con regex
                        full_content = ""
                        for res in raw_results:
                            full_content += f" {res.get('title', '')} {res.get('content', '')}"
                            
                            # También chequear la URL si es de redes sociales
                            url_found = res.get('url', '').lower()
                            self._extract_social_from_url(url_found, data['socials'])
                        
                        # Extraer datos con regex del contenido total
                        if not data['phone']:
                            data['phone'] = self._extract_phone_regex(full_content)
                        
                        if not data['email']:
                            data['email'] = self._extract_email_regex(full_content)
                            
                    else:
                        logger.warning(f"⚠️ Tavily API Error: {resp.status}")
                        
        except Exception as e:
            logger.debug(f"Tavily REST error: {e}")
            
        return data

    def _extract_phone_regex(self, text: str) -> Optional[str]:
        for pattern in self.phone_patterns:
            matches = pattern.findall(text)
            for match in matches:
                clean = match.strip()
                digits = re.sub(r'\D', '', clean)
                if 7 <= len(digits) <= 15:
                    return clean
        return None

    def _extract_email_regex(self, text: str) -> Optional[str]:
        matches = self.email_pattern.findall(text)
        for email in matches:
            email_lower = email.lower()
            if any(spam in email_lower for spam in ['wixpress', 'sentry', 'example', 'noreply', 'wordpress']):
                continue
            return email_lower
        return None

    def _extract_social_from_url(self, url: str, socials: dict):
        mapping = {
            'instagram.com': 'instagram',
            'facebook.com': 'facebook',
            'tiktok.com': 'tiktok',
        }
        for domain, platform in mapping.items():
            if domain in url and platform not in socials:
                if not any(bad in url for bad in ['/p/', '/reel/', 'sharer', 'login', 'intent']):
                    socials[platform] = url
