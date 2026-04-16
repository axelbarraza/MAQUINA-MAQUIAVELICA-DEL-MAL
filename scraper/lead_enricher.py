"""
Lead Enricher - Orquestador Multi-Capa de Enriquecimiento de Leads.
Optimizado para 2026 con Inteligencia Artificial (Tavily).

Ejecuta las capas de enriquecimiento en orden de confiabilidad:
  Capa 1: Google Maps (Ya capturado)
  Capa 2: Website Deep Crawler (Parseo de JSON-LD, Meta, Emails, Teléfonos Regex)
  Capa 3: Tavily AI Search (Motor de búsqueda de IA de alta precisión) - NUEVO 2026 
  Capa 4: DuckDuckGo OSINT (Fallback gratuito)
  Capa 5: Directorios Públicos (Páginas Amarillas, TeleExplorer)
"""
import asyncio
import logging
from typing import List, Any, Optional

from .website_crawler import WebsiteCrawler
from .search_engine import SearchEngineFallback
from .tavily_search import TavilySearch
from .directory_scraper import DirectoryScraper

logger = logging.getLogger(__name__)

class LeadEnricher:
    """
    Motor central de enriquecimiento. Recibe leads crudos de Google Maps
    y los pasa por todas las capas disponibles.
    """
    
    def __init__(self):
        self.website_crawler = WebsiteCrawler()
        self.tavily_search = TavilySearch()
        self.osint_engine = SearchEngineFallback()
        self.directory_scraper = DirectoryScraper()
    
    async def enrich(self, leads: List[Any], ubicacion: str) -> List[Any]:
        """Ejecuta el pipeline completo de enriquecimiento."""
        if not leads:
            return leads
        
        total = len(leads)
        logger.info(f"")
        logger.info(f"{'='*60}")
        logger.info(f"🚀 LEAD ENRICHER: Procesando {total} leads")
        logger.info(f"{'='*60}")
        
        # ── REPORTE INICIAL ──
        self._log_data_coverage("📊 ANTES del enriquecimiento", leads)
        
        # ── CAPA 2: Website Deep Crawler ──
        logger.info(f"")
        logger.info(f"━━━ CAPA 2: Website Deep Crawler ━━━")
        try:
            leads = await self.website_crawler.enrich_leads(leads)
        except Exception as e:
            logger.error(f"❌ Capa 2 falló: {e}")
        self._log_data_coverage("   Después de Capa 2", leads)
        
        # ── CAPA 3: Tavily AI Search (MOTOR DE IA) ──
        if self.tavily_search.enabled:
            logger.info(f"")
            logger.info(f"━━━ CAPA 3: Tavily AI Search ━━━")
            try:
                leads = await self.tavily_search.enrich_leads(leads, ubicacion)
            except Exception as e:
                logger.error(f"❌ Capa 3 falló: {e}")
            self._log_data_coverage("   Después de Capa 3 (Tavily)", leads)
        
        # ── CAPA 4: DuckDuckGo OSINT ──
        logger.info(f"")
        logger.info(f"━━━ CAPA 4: DuckDuckGo OSINT ━━━")
        try:
            leads = await self._run_osint(leads, ubicacion)
        except Exception as e:
            logger.error(f"❌ Capa 4 falló: {e}")
        self._log_data_coverage("   Después de Capa 4", leads)
        
        # ── CAPA 5: Directorios Públicos ──
        logger.info(f"")
        logger.info(f"━━━ CAPA 5: Directorios Públicos ━━━")
        try:
            leads = await self.directory_scraper.enrich_leads(leads, ubicacion)
        except Exception as e:
            logger.error(f"❌ Capa 5 falló: {e}")
        
        # ── INFERIR WHATSAPP ──
        for lead in leads:
            if not lead.whatsapp and lead.telefono:
                lead.whatsapp = self._infer_whatsapp(lead.telefono)
        
        # ── REPORTE FINAL ──
        logger.info(f"")
        logger.info(f"{'='*60}")
        self._log_data_coverage("📊 RESULTADO FINAL", leads)
        logger.info(f"{'='*60}")
        logger.info(f"")
        
        return leads
    
    async def _run_osint(self, leads: List[Any], ubicacion: str) -> List[Any]:
        """Ejecuta búsqueda OSINT con DuckDuckGo"""
        sem = asyncio.Semaphore(5)
        async def _enrich_single(neg):
            async with sem:
                try:
                    # Solo OSINT si faltan datos
                    missing_socials = not (neg.socials.get('instagram') and neg.socials.get('facebook'))
                    missing_contact = not neg.email
                    missing_phone = not neg.telefono
                    
                    if not (missing_socials or missing_contact or missing_phone):
                        return neg
                    
                    osint_data = await asyncio.to_thread(
                        self.osint_engine.find_missing_data,
                        neg.nombre, 
                        ubicacion
                    )
                    
                    if not neg.email and osint_data.get('email'):
                        neg.email = osint_data['email']
                    if not neg.telefono and osint_data.get('phone'):
                        negocio.telefono = osint_data['phone']
                    if osint_data.get('socials'):
                        for platform, url in osint_data['socials'].items():
                            if platform not in neg.socials:
                                neg.socials[platform] = url
                except Exception:
                    pass
            return neg
        
        tasks = [_enrich_single(n) for n in leads]
        results = await asyncio.gather(*tasks)
        return list(results)
    
    def _infer_whatsapp(self, telefono: str) -> Optional[str]:
        if not telefono:
            return None
        import re
        nums = re.sub(r'\D', '', telefono)
        if not nums or len(nums) < 7:
            return None
        if nums.startswith('549'):
            return f"https://wa.me/{nums}"
        if nums.startswith('54') and len(nums) > 10:
            return f"https://wa.me/{nums.replace('54', '549', 1)}"
        if nums.startswith('0'):
            nums_clean = nums[1:]
            return f"https://wa.me/549{nums_clean}"
        if telefono.startswith('+'):
            return f"https://wa.me/{nums}"
        if len(nums) >= 10:
            return f"https://wa.me/549{nums}"
        return None
    
    def _log_data_coverage(self, label: str, leads: List[Any]):
        total = len(leads)
        if total == 0:
            return
        con_tel = sum(1 for n in leads if n.telefono)
        con_email = sum(1 for n in leads if n.email)
        con_web = sum(1 for n in leads if n.sitio_web)
        con_wa = sum(1 for n in leads if n.whatsapp)
        con_ig = sum(1 for n in leads if n.socials.get('instagram'))
        logger.info(f"{label}: Tel: {con_tel}/{total} | Email: {con_email}/{total} | WA: {con_wa}/{total} | IG: {con_ig}/{total}")
