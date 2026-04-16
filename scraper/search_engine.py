"""
Search Engine Fallback (DuckDuckGo OSINT) v2.
Mejoras:
  - Ahora busca TELÉFONOS además de emails y redes
  - Búsqueda de WhatsApp directo
  - Mejor filtrado de resultados basura
"""
import logging
import re
from typing import Optional, Dict
from duckduckgo_search import DDGS

logger = logging.getLogger(__name__)

class SearchEngineFallback:
    """
    Busca información de contacto usando DuckDuckGo (OSINT)
    cuando el scraping directo falla.
    """
    
    def __init__(self):
        self.ddgs = DDGS()
        
        # Regex para teléfonos argentinos
        self.phone_patterns = [
            re.compile(r'\+?54\s*9?\s*\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'0\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'\(\d{2,4}\)\s?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'15[\s\-]?\d{3,4}[\s\-]?\d{4}'),
        ]

    def find_missing_data(self, nombre: str, ciudad: str) -> Dict[str, Optional[str]]:
        """Busca email, teléfono y redes sociales usando queries avanzadas"""
        data = {'email': None, 'phone': None, 'socials': {}}
        
        try:
            # 1. Buscar Teléfono + Email (query combinada)
            phone, email = self._find_phone_and_email(nombre, ciudad)
            if phone:
                data['phone'] = phone
            if email:
                data['email'] = email

            # 2. Buscar Instagram
            instagram = self._find_social(nombre, ciudad, "instagram.com")
            if instagram:
                data['socials']['instagram'] = instagram

            # 3. Buscar Facebook
            facebook = self._find_social(nombre, ciudad, "facebook.com")
            if facebook:
                data['socials']['facebook'] = facebook
            
            # 4. Buscar WhatsApp directo
            if not data['phone']:
                whatsapp_num = self._find_whatsapp(nombre, ciudad)
                if whatsapp_num:
                    data['phone'] = whatsapp_num

        except Exception as e:
            logger.warning(f"      ⚠️ Error OSINT General: {e}")
            
        return data
    
    def _find_phone_and_email(self, nombre: str, ciudad: str) -> tuple:
        """Busca teléfono y email en una sola query para ahorrar requests"""
        phone = None
        email = None
        
        try:
            # Query que maximiza la chance de encontrar datos de contacto
            query = f'"{nombre}" {ciudad} teléfono email contacto'
            results = self.ddgs.text(query, max_results=5)
            
            for res in results:
                body = res.get('body', '') + " " + res.get('title', '')
                
                # Extraer teléfono
                if not phone:
                    phone = self._extract_phone_regex(body)
                
                # Extraer email
                if not email:
                    email = self._extract_email_regex(body)
                
                # Si ya tenemos ambos, no seguir
                if phone and email:
                    break
            
            if phone:
                logger.info(f"      📞 OSINT Teléfono: {phone}")
            if email:
                logger.info(f"      📧 OSINT Email: {email}")
                
        except Exception as e:
            logger.debug(f"      DDG phone+email error: {e}")
        
        return phone, email

    def _find_social(self, nombre, ciudad, site):
        try:
            query = f'site:{site} "{nombre}" {ciudad}'
            results = self.ddgs.text(query, max_results=2)
            for res in results:
                href = res.get('href', '')
                if site in href:
                    # Filtrar links de login, share, etc.
                    if not any(bad in href.lower() for bad in ['share', 'intent', 'login', 'signup', 'sharer', '/p/', '/reel/']):
                        logger.info(f"      📱 OSINT Social: {href}")
                        return href
        except Exception:
            pass
        return None
    
    def _find_whatsapp(self, nombre: str, ciudad: str) -> Optional[str]:
        """Busca número de WhatsApp específicamente"""
        try:
            query = f'"{nombre}" {ciudad} whatsapp wa.me'
            results = self.ddgs.text(query, max_results=3)
            
            for res in results:
                body = res.get('body', '') + " " + res.get('href', '')
                
                # Buscar wa.me links
                wa_match = re.search(r'wa\.me/(\d+)', body)
                if wa_match:
                    phone = wa_match.group(1)
                    logger.info(f"      💬 OSINT WhatsApp: {phone}")
                    return phone
                
                # Buscar teléfono en contexto de WhatsApp
                if 'whatsapp' in body.lower():
                    phone = self._extract_phone_regex(body)
                    if phone:
                        return phone
                        
        except Exception:
            pass
        return None

    def _extract_phone_regex(self, text: str) -> Optional[str]:
        """Extrae el primer teléfono argentino válido del texto"""
        for pattern in self.phone_patterns:
            matches = pattern.findall(text)
            for match in matches:
                clean = match.strip()
                digits = re.sub(r'\D', '', clean)
                if 7 <= len(digits) <= 15:
                    return clean
        return None

    def _extract_email_regex(self, text: str) -> Optional[str]:
        """Extrae email válido del texto"""
        email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        matches = re.findall(email_pattern, text, re.IGNORECASE)
        
        for email in matches:
            email_lower = email.lower()
            # Filtros de basura
            if any(ext in email_lower for ext in ['.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp']):
                continue
            if any(spam in email_lower for spam in ['wixpress', 'sentry', 'example', 'noreply', 'no-reply', 'wordpress']):
                continue
            return email_lower
            
        return None
