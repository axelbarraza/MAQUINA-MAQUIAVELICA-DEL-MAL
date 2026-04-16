import aiohttp
import asyncio
from bs4 import BeautifulSoup
import re
import json
import logging
from typing import Dict, List, Optional, Set
from urllib.parse import urljoin, urlparse

logger = logging.getLogger(__name__)

class WebsiteCrawler:
    """
    Crawler asíncrono INTELIGENTE (Deep Crawl v2).
    Mejoras vs v1:
      - Extrae teléfonos de texto plano (regex argentino)
      - Parsea JSON-LD (schema.org structured data)
      - Parsea meta tags de Open Graph (og:phone, business:contact_data)
      - Visita hasta 4 subpáginas (contacto, reservas, nosotros, footer)
      - Extrae más tipos de redes sociales
    """
    
    def __init__(self, timeout: int = 20):
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'es-ES,es;q=0.9,en;q=0.8'
        }
        # Regex para teléfonos argentinos
        self.phone_patterns = [
            # +54 9 351 123-4567
            re.compile(r'\+54\s*9?\s*\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            # 0351-456-7890 o 011-4567-8901
            re.compile(r'0\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            # (351) 456-7890
            re.compile(r'\(\d{2,4}\)\s?\d{3,4}[\s\-]?\d{4}'),
            # 15-5678-1234 (celular local)
            re.compile(r'(?<!\d)15[\s\-]?\d{3,4}[\s\-]?\d{4}(?!\d)'),
        ]

    async def enrich_leads(self, negocios: List[any]) -> List[any]:
        """
        Toma una lista de objetos Negocio, visita sus sitios web (Deep Crawl)
        y completa los campos faltantes.
        """
        sem = asyncio.Semaphore(5)  # Máximo 5 sitios en paralelo
        
        async def semi_bounded_process(negocio):
            async with sem:
                await self._process_single_lead(negocio)

        tasks = []
        for negocio in negocios:
            if negocio.sitio_web:
                tasks.append(semi_bounded_process(negocio))
        
        if tasks:
            await asyncio.gather(*tasks)
            
        return negocios

    async def _process_single_lead(self, negocio):
        """Procesa un solo negocio actualizando sus datos in-place con Deep Crawl v2"""
        try:
            logger.info(f"   🕷️ Deep Crawl v2: {negocio.nombre} → {negocio.sitio_web}")
            data = await self.deep_crawl(negocio.sitio_web)
            
            if data.get('email') and not negocio.email:
                negocio.email = data['email']
                logger.info(f"      📧 Email: {negocio.email}")
            
            if data.get('whatsapp') and not negocio.whatsapp:
                negocio.whatsapp = data['whatsapp']
                logger.info(f"      💬 WhatsApp: {negocio.whatsapp}")
                
            if data.get('resumen') and not negocio.resumen:
                negocio.resumen = data['resumen']
                
            if data.get('socials'):
                for platform, url in data['socials'].items():
                    if platform not in negocio.socials:
                        negocio.socials[platform] = url
                        logger.info(f"      📱 {platform}: {url}")
            
            # Teléfonos: Priorizar tel: links, luego JSON-LD, luego regex
            if not negocio.telefono and data.get('phones'):
                negocio.telefono = data['phones'][0]
                logger.info(f"      📞 Teléfono (web): {negocio.telefono}")

        except Exception as e:
            logger.warning(f"      ❌ Falló crawl de {negocio.nombre}: {e}")

    async def deep_crawl(self, start_url: str) -> Dict[str, any]:
        """
        Estrategia Deep Crawl v2:
        1. Visitar Home
        2. Extraer structured data (JSON-LD)
        3. Extraer meta tags (OG, business)
        4. Extraer Contact Links
        5. Visitar hasta 4 subpáginas
        6. Agregar toda la data
        """
        if not start_url: return {}

        # Asegurar protocolo
        if not start_url.startswith(('http://', 'https://')):
            start_url = 'https://' + start_url
            
        base_domain = urlparse(start_url).netloc
        
        # Datos acumulados
        collected_data = {
            'emails': set(),
            'socials': {},
            'whatsapp': None,
            'resumen': None,
            'phones': set()  # Set para evitar duplicados
        }

        visited_urls = set()

        async with aiohttp.ClientSession(timeout=self.timeout) as session:
            # Fase 1: Visitar Home
            main_html, main_soup = await self._fetch(session, start_url)
            if not main_html:
                # Intentar con http si https falla
                if start_url.startswith('https://'):
                    alt_url = start_url.replace('https://', 'http://')
                    main_html, main_soup = await self._fetch(session, alt_url)
                    if main_html:
                        start_url = alt_url
                
                if not main_html:
                    return {}
            
            visited_urls.add(start_url)
            self._extract_from_page(main_html, main_soup, collected_data)
            
            # Fase 2: JSON-LD Structured Data (MUY valioso)
            self._extract_json_ld(main_soup, collected_data)
            
            # Fase 3: Meta tags especiales
            self._extract_meta_contact(main_soup, collected_data)
            
            # Fase 4: Encontrar subpáginas relevantes
            contact_links = self._find_contact_links(main_soup, start_url, base_domain)
            
            # Visitar hasta 4 subpáginas (vs 2 anterior)
            for link in contact_links[:4]:
                if link not in visited_urls:
                    sub_html, sub_soup = await self._fetch(session, link)
                    if sub_html:
                        self._extract_from_page(sub_html, sub_soup, collected_data)
                        self._extract_json_ld(sub_soup, collected_data)
                        visited_urls.add(link)

        # Procesar y limpiar resultados
        final_result = {
            'email': self._pick_best_email(collected_data['emails']),
            'socials': collected_data['socials'],
            'whatsapp': collected_data['whatsapp'],
            'resumen': collected_data['resumen'],
            'phones': list(collected_data['phones'])
        }
        return final_result

    async def _fetch(self, session, url):
        try:
            async with session.get(url, headers=self.headers, ssl=False, allow_redirects=True) as response:
                if response.status == 200:
                    text = await response.text()
                    return text, BeautifulSoup(text, 'html.parser')
        except Exception:
            pass
        return None, None

    def _extract_from_page(self, html: str, soup: BeautifulSoup, data: dict):
        # Emails
        found_emails = self._extract_emails_regex(html)
        data['emails'].update(found_emails)
        
        # Socials
        new_socials = self._extract_socials(soup)
        data['socials'].update(new_socials)
        
        # WhatsApp
        if not data['whatsapp']:
            data['whatsapp'] = self._extract_whatsapp(soup, html)
            
        # Resumen
        if not data['resumen']:
            data['resumen'] = self._extract_summary(soup)

        # Phones (tel: links)
        tel_phones = self._extract_phones_tel_links(soup)
        data['phones'].update(tel_phones)
        
        # Phones (texto plano con regex) — NUEVO
        text_phones = self._extract_phones_regex(html, soup)
        data['phones'].update(text_phones)

    # ═══════════════════════════════════════════════════════
    # NUEVOS EXTRACTORES
    # ═══════════════════════════════════════════════════════

    def _extract_json_ld(self, soup: BeautifulSoup, data: dict):
        """
        Extrae datos de schema.org JSON-LD.
        Muchos sitios web tienen structured data con teléfono, email, dirección.
        Es la fuente MÁS confiable después de Google Maps.
        """
        scripts = soup.find_all('script', type='application/ld+json')
        for script in scripts:
            try:
                content = script.string
                if not content:
                    continue
                ld_data = json.loads(content)
                
                # Puede ser una lista o un objeto
                if isinstance(ld_data, list):
                    for item in ld_data:
                        self._parse_ld_item(item, data)
                elif isinstance(ld_data, dict):
                    self._parse_ld_item(ld_data, data)
                    
            except (json.JSONDecodeError, Exception):
                continue
    
    def _parse_ld_item(self, item: dict, data: dict):
        """Parsea un item JSON-LD buscando datos de contacto"""
        if not isinstance(item, dict):
            return
        
        # Teléfono
        for key in ['telephone', 'phone', 'contactPoint']:
            val = item.get(key)
            if isinstance(val, str) and val.strip():
                data['phones'].add(val.strip())
            elif isinstance(val, dict):
                # contactPoint puede ser un objeto
                tel = val.get('telephone') or val.get('phone')
                if tel:
                    data['phones'].add(tel.strip())
            elif isinstance(val, list):
                for cp in val:
                    if isinstance(cp, dict):
                        tel = cp.get('telephone') or cp.get('phone')
                        if tel:
                            data['phones'].add(tel.strip())
        
        # Email
        for key in ['email', 'contactEmail']:
            val = item.get(key)
            if isinstance(val, str) and '@' in val:
                data['emails'].add(val.strip().lower())
        
        # Redes sociales (sameAs)
        same_as = item.get('sameAs', [])
        if isinstance(same_as, str):
            same_as = [same_as]
        for url in same_as:
            if isinstance(url, str):
                self._classify_social_url(url, data['socials'])
        
        # Recursión para sub-objetos
        for key in ['address', 'location', 'mainEntity', 'itemListElement']:
            sub = item.get(key)
            if isinstance(sub, dict):
                self._parse_ld_item(sub, data)
            elif isinstance(sub, list):
                for s in sub:
                    if isinstance(s, dict):
                        self._parse_ld_item(s, data)
    
    def _extract_meta_contact(self, soup: BeautifulSoup, data: dict):
        """
        Extrae datos de contacto de meta tags especiales:
        - og:phone_number
        - business:contact_data:phone_number 
        - business:contact_data:email
        """
        meta_phone_attrs = [
            {'property': 'og:phone_number'},
            {'property': 'business:contact_data:phone_number'},
            {'name': 'phone'},
            {'name': 'telephone'},
        ]
        
        for attrs in meta_phone_attrs:
            meta = soup.find('meta', attrs=attrs)
            if meta and meta.get('content'):
                phone = meta['content'].strip()
                if phone and len(phone) >= 7:
                    data['phones'].add(phone)
        
        meta_email_attrs = [
            {'property': 'business:contact_data:email'},
            {'name': 'email'},
        ]
        
        for attrs in meta_email_attrs:
            meta = soup.find('meta', attrs=attrs)
            if meta and meta.get('content') and '@' in meta.get('content', ''):
                data['emails'].add(meta['content'].strip().lower())
    
    def _extract_phones_regex(self, html: str, soup: BeautifulSoup) -> Set[str]:
        """
        Extrae teléfonos de TEXTO PLANO usando regex.
        Esto atrapa teléfonos que están escritos como texto sin link tel:
        Ejemplo: "Llámenos al 0351-456-7890" o "Tel: +54 9 351 123 4567"
        """
        phones = set()
        
        # Obtener solo el texto visible (sin scripts, styles, etc.)
        # Esto evita falsos positivos de números en CSS/JS
        for script in soup.find_all(['script', 'style', 'noscript']):
            script.decompose()
        
        visible_text = soup.get_text(separator=' ')
        
        for pattern in self.phone_patterns:
            matches = pattern.findall(visible_text)
            for match in matches:
                clean = match.strip()
                digits = re.sub(r'\D', '', clean)
                # Validar longitud razonable
                if 7 <= len(digits) <= 15:
                    phones.add(clean)
        
        # También buscar en atributos href="tel:" que no sean <a> tags
        for el in soup.find_all(attrs={'href': re.compile(r'^tel:', re.I)}):
            phone = el.get('href', '').replace('tel:', '').strip()
            if phone:
                phones.add(phone)
        
        return phones

    # ═══════════════════════════════════════════════════════
    # EXTRACTORES EXISTENTES (mejorados)
    # ═══════════════════════════════════════════════════════

    def _find_contact_links(self, soup: BeautifulSoup, base_url: str, base_domain: str) -> List[str]:
        """Busca enlaces internos que parezcan ser de contacto — AMPLIADO"""
        candidates = []
        keywords = [
            'contact', 'contacto', 'reserva', 'booking', 'nosotros', 
            'about', 'ubicacion', 'info', 'empresa', 'quienes-somos',
            'como-llegar', 'horarios', 'sucursal', 'local'
        ]
        
        for a in soup.find_all('a', href=True):
            href = a['href']
            full_url = urljoin(base_url, href)
            parsed = urlparse(full_url)
            
            # Solo enlaces internos del mismo dominio
            if parsed.netloc == base_domain:
                # Chequear keywords en URL o texto del link
                link_text = a.get_text(strip=True).lower()
                url_lower = full_url.lower()
                if any(k in url_lower or k in link_text for k in keywords):
                    candidates.append(full_url)
        
        return list(set(candidates))

    def _extract_emails_regex(self, html: str) -> Set[str]:
        """Busca correos electrónicos en el HTML."""
        email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        emails = re.findall(email_pattern, html)
        valid = set()
        for e in emails:
            e_lower = e.lower()
            if not e_lower.endswith(('.png', '.jpg', '.jpeg', '.gif', '.css', '.js', '.svg', '.webp', '.woff', '.woff2', '.ttf', '.eot')):
                if len(e) < 50 and not any(spam in e_lower for spam in ['example.com', 'wixpress', 'sentry', 'noreply', 'no-reply', 'wordpress', 'gravatar']):
                    valid.add(e_lower)
        return valid

    def _pick_best_email(self, emails: Set[str]) -> Optional[str]:
        if not emails: return None
        # Priorizar info, reservas, contacto, hola
        priority_keywords = ['info', 'contact', 'reserva', 'hola', 'admin', 'ventas', 'recepcion']
        prioritized = sorted(list(emails), key=lambda x: 0 if any(k in x for k in priority_keywords) else 1)
        return prioritized[0]

    def _extract_socials(self, soup: BeautifulSoup) -> Dict[str, str]:
        socials = {}
        social_domains = {
            'facebook': 'facebook.com',
            'instagram': 'instagram.com',
            'linkedin': 'linkedin.com',
            'twitter': 'twitter.com',
            'x': 'x.com',
            'tiktok': 'tiktok.com',
            'youtube': 'youtube.com',
        }
        for a in soup.find_all('a', href=True):
            href = a['href'].lower()
            for platform, domain in social_domains.items():
                if domain in href and platform not in socials:
                    if 'share' not in href and 'intent' not in href and 'sharer' not in href:
                         socials[platform] = a['href']
                         
        # Busca texto plano como @usuario cerca de palabras clave "instagram"
        visible_text = soup.get_text(separator=' ').lower()
        if 'instagram' in visible_text and 'instagram' not in socials:
            import re
            match = re.search(r'instagram.*?@([a-z0-9_.]+)', visible_text)
            if match:
                socials['instagram'] = f"https://instagram.com/{match.group(1)}"
                
        return socials
    
    def _classify_social_url(self, url: str, socials: dict):
        """Clasifica una URL como red social"""
        url_lower = url.lower()
        mapping = {
            'instagram.com': 'instagram',
            'facebook.com': 'facebook',
            'twitter.com': 'twitter',
            'x.com': 'twitter',
            'linkedin.com': 'linkedin',
            'tiktok.com': 'tiktok',
            'youtube.com': 'youtube',
        }
        for domain, platform in mapping.items():
            if domain in url_lower and platform not in socials:
                socials[platform] = url

    def _extract_whatsapp(self, soup: BeautifulSoup, html: str) -> Optional[str]:
        # 1. Links directos wa.me
        for a in soup.find_all('a', href=True):
            href = a['href']
            if 'wa.me' in href or 'api.whatsapp.com' in href:
                return href
        
        # 2. Buscar en onclick handlers
        for el in soup.find_all(attrs={'onclick': re.compile(r'wa\.me|whatsapp', re.I)}):
            onclick = el.get('onclick', '')
            wa_match = re.search(r'(https?://(?:wa\.me|api\.whatsapp\.com)/\S+)', onclick)
            if wa_match:
                return wa_match.group(1)
        
        # 3. Buscar en HTML directo (a veces están en data attributes)
        wa_pattern = re.compile(r'https?://(?:wa\.me|api\.whatsapp\.com)/[\d+]+')
        match = wa_pattern.search(html)
        if match:
            return match.group(0)
        
        return None

    def _extract_phones_tel_links(self, soup: BeautifulSoup) -> Set[str]:
        """Extrae teléfonos de links tel:"""
        phones = set()
        for a in soup.find_all('a', href=True):
            if a['href'].startswith('tel:'):
                phone = a['href'].replace('tel:', '').strip()
                if phone and len(re.sub(r'\D', '', phone)) >= 7:
                    phones.add(phone)
        return phones

    def _extract_summary(self, soup: BeautifulSoup) -> Optional[str]:
        # Meta description
        meta = soup.find('meta', attrs={'name': 'description'}) or soup.find('meta', attrs={'property': 'og:description'})
        if meta and meta.get('content'):
            return meta['content'].strip()
        
        # H1 + P
        h1 = soup.find('h1')
        p = soup.find('p')
        if h1 and p:
            return f"{h1.get_text().strip()} - {p.get_text().strip()}"[:300]
            
        return None
