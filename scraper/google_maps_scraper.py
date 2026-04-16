import time
import asyncio
import logging
import re
from typing import List, Optional, Dict, Set
from dataclasses import dataclass, field
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from fake_useragent import UserAgent

from .lead_enricher import LeadEnricher

logger = logging.getLogger(__name__)

@dataclass
class Negocio:
    nombre: str
    telefono: Optional[str] = None
    email: Optional[str] = None
    direccion: Optional[str] = None
    calificacion: Optional[float] = None
    sitio_web: Optional[str] = None
    tipo: Optional[str] = "negocio"
    socials: Dict[str, str] = field(default_factory=dict)
    whatsapp: Optional[str] = None
    resumen: Optional[str] = None
    categoria: str = ""

class GoogleMapsScraper:
    def __init__(self):
        self.driver = None
        self.wait = None
        # ══════════════════════════════════════════════════════════════
        # KEYWORDS MAP — Multi-Industry Search Engine
        # Cada categoría tiene múltiples keywords para maximizar cobertura
        # ══════════════════════════════════════════════════════════════
        self.keywords_map = {
            # ⚡ DEPORTES
            "futbol_sintetico": [
                "alquiler de canchas", "futbol 5", "futbol 7", "cancha sintetica",
                "complejo deportivo futbol", "predio de futbol", "cancha futbol 5",
                "alquiler cancha futbol", "futbol 11 sintetico"
            ],
            "gimnasio": [
                "gimnasio", "crossfit", "centro de entrenamiento", "gym fitness",
                "musculacion", "funcional", "entrenamiento personal", "box gimnasio"
            ],

            # 💇 BELLEZA Y ESTÉTICA
            "barberia": [
                "barberia", "barber shop", "corte degradado", "barberia clasica",
                "barber premium", "barberia moderna", "peluqueria masculina"
            ],
            "peluqueria": [
                "peluqueria", "salon de belleza", "estilista", "peluqueria unisex",
                "coloracion capilar", "alisado", "tratamiento capilar",
                "peluqueria mujer", "hair salon"
            ],
            "manicuria": [
                "manicuria", "uñas esculpidas", "nail art", "belleza de manos",
                "spa de uñas", "manicure", "pedicure", "uñas semipermanentes"
            ],

            # 🏥 SALUD
            "clinica": [
                "clinica", "consultorio medico", "centro medico", "clinica privada",
                "consultorio", "medico clinico", "centro de salud", "policlinica"
            ],
            "dentista": [
                "dentista", "odontologo", "clinica dental", "consultorio odontologico",
                "ortodoncia", "implantes dentales", "odontologia estetica",
                "blanqueamiento dental"
            ],
            "psicologo": [
                "psicologo", "psicologa", "terapia", "consultorio psicologico",
                "psicoterapia", "terapia cognitiva", "salud mental",
                "psicoanalisis", "terapia de pareja"
            ],
            "veterinaria": [
                "veterinaria", "pet shop", "consultorio veterinario",
                "clinica veterinaria", "tienda de mascotas", "peluqueria canina",
                "alimento para mascotas", "veterinario"
            ],

            # 🍴 GASTRONOMÍA
            "restaurante": [
                "restaurante", "parrilla", "bodegon", "pizzeria", "comida casera",
                "gourmet", "trattoria", "comedor", "resto bar", "brunch"
            ],
            "fast_food": [
                "hamburgueseria", "pancheria", "comida rapida", "fast food",
                "delivery comida", "rotiseria", "empanadas delivery",
                "lomiteria", "sandwich", "food truck"
            ],
            "bar": [
                "bar", "cerveceria artesanal", "pub", "cocteleria", "wine bar",
                "cerveceria", "bar de tragos", "cocktail bar", "bar nocturno",
                "after office"
            ],

            # 🛒 COMERCIO
            "supermercado": [
                "supermercado", "almacen", "mayorista", "minimercado",
                "autoservicio", "despensa", "supermercado chino",
                "mercado", "dietica", "distribuidor"
            ],
            "ropa": [
                "tienda de ropa", "boutique", "indumentaria", "ropa hombre",
                "ropa mujer", "showroom", "marca de ropa", "local de ropa",
                "moda", "fashion store"
            ],
            "ferreteria": [
                "ferreteria", "materiales de construccion", "ferreteria industrial",
                "herramientas", "bulonera", "pintureria", "corralon",
                "casa de electricidad"
            ],

            # 🔨 OFICIOS Y SERVICIOS
            "carpinteria": [
                "carpinteria", "muebleria", "muebles a medida", "carpintero",
                "fabrica de muebles", "carpinteria artesanal", "amoblamientos",
                "muebles de cocina", "placard a medida"
            ],
            "taller": [
                "taller mecanico", "service oficial", "frenos y suspension",
                "mecanica ligera", "gomeria", "taller de chapa y pintura",
                "electricidad del automotor", "mecanico"
            ],
            "lavadero": [
                "lavadero de autos", "car wash", "estetica vehicular",
                "lavadero express", "limpieza de tapizados", "detailing automotor"
            ],
            "fotografia": [
                "fotografo", "estudio fotografico", "fotografia profesional",
                "fotografo de bodas", "sesion de fotos", "fotografo de eventos",
                "estudio de foto", "fotografia comercial"
            ],
            "academia": [
                "academia", "instituto", "centro de capacitacion", "cursos",
                "escuela de idiomas", "academia de ingles", "clases particulares",
                "apoyo escolar", "instituto de formacion"
            ],

            # 🏨 ALOJAMIENTO
            "hotel": [
                "hotel", "cabañas", "hostel", "posada", "camping",
                "alojamiento turistico", "apart hotel", "motel",
                "lodge", "hosteria", "complejo de cabañas"
            ],

            # 🤝 SOCIAL Y POLÍTICO
            "ong": [
                "ong", "fundacion", "asociacion civil", "organizacion sin fines de lucro",
                "ong social", "fundacion solidaria", "centro comunitario",
                "cooperativa", "voluntariado"
            ],
            "partido_politico": [
                "partido politico", "comite", "unidad basica", "sede partidaria",
                "local partidario", "agrupacion politica", "centro politico"
            ],
            "gremio": [
                "sindicato", "gremio", "delegacion gremial", "union obrera",
                "sindicato de trabajadores", "sede gremial", "camara empresarial",
                "asociacion gremial", "federacion"
            ],
        }

        # ══════════════════════════════════════════════════════════════
        # BLACKLISTS POR CATEGORÍA — Filtrado inteligente
        # Solo se aplica la blacklist de la categoría buscada
        # ══════════════════════════════════════════════════════════════
        self._blacklist_map = {
            "futbol_sintetico": ["club", "asociacion", "c.a.", "atletico", "padel", "tenis", "liga", "torneo", "escuelita", "basquet", "basket", "hockey"],
            "gimnasio": ["club social", "c.a.", "liga", "torneo"],
            "barberia": ["distribuidor", "mayorista", "fabrica"],
            "peluqueria": ["distribuidor", "mayorista", "fabrica", "escuela de peluqueria"],
            "manicuria": ["distribuidor", "mayorista", "curso"],
            "clinica": ["farmacia", "drogueria", "laboratorio de analisis"],
            "dentista": ["deposito dental", "insumos dentales", "distribuidor"],
            "psicologo": ["editorial", "libreria"],
            "veterinaria": ["criadero", "granja"],
            "restaurante": ["distribuidor", "fabrica", "curso de cocina"],
            "fast_food": ["distribuidor", "fabrica"],
            "bar": ["distribuidor", "fabrica", "mayorista"],
            "supermercado": ["distribuidor exclusivo"],
            "ropa": ["fabrica", "taller de costura", "mayorista textil"],
            "ferreteria": ["fabrica", "distribuidor exclusivo"],
            "carpinteria": ["curso de carpinteria", "escuela"],
            "taller": ["concesionario", "venta de autos", "agencia"],
            "lavadero": ["venta de productos"],
            "fotografia": ["venta de camaras", "tienda de fotografia"],
            "academia": ["ministerio", "secretaria de educacion"],
            "hotel": ["inmobiliaria", "alquiler temporario particular"],
            "ong": [],
            "partido_politico": [],
            "gremio": [],
        }
        # Blacklist legacy (fallback)
        self.blacklist = ["spam", "sorteo", "test"]
        
        self.phone_patterns = [
            re.compile(r'\+?54\s*9?\s*\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'0\d{2,4}[\s\-]?\d{3,4}[\s\-]?\d{4}'),
            re.compile(r'\(\d{2,4}\)\s?\d{3,4}[\s\-]?\d{4}'),
        ]

    def _setup_driver(self):
        """Configuración avanzada de Driver para evadir detección de Google Maps (Stealth Mode)"""
        try:
            logger.info("🔧 Configurando Driver con medidas Anti-Detección (Stealth Mode)...")
            chrome_options = Options()
            
            # ══ Medidas Anti-Bloqueo ══
            chrome_options.add_argument("--start-maximized")
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_argument("--lang=es-419")
            
            # User Agent Realista
            ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            chrome_options.add_argument(f'user-agent={ua}')
            
            # Opciones experimentales clave
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)

            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            
            # ══ Ocultar navigator.webdriver via CDP ══
            self.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            })
            
            self.wait = WebDriverWait(self.driver, 20)
            return True
        except Exception as e:
            logger.error(f"❌ Error fatal iniciando driver: {e}")
            return False

    async def buscar_negocios(
        self, ubicacion: str, categoria: str = "hotel", radio_km: int = 10, max_resultados: int = 50,
        lat: Optional[float] = None, lng: Optional[float] = None
    ) -> List[Negocio]:
        
        candidates = []
        try:
            if not self._setup_driver():
                return []

            zoom = 13
            if radio_km <= 2: zoom = 15
            elif radio_km <= 5: zoom = 14

            keywords = self.keywords_map.get(categoria, [categoria])
            seen_names_addr = set()
            all_valid_links = {}

            for kw in keywords:
                if len(all_valid_links) >= max_resultados * 3: break

                query = f"{kw} en {ubicacion}"
                logger.info(f"🔍 Buscando: '{kw}'...")
                
                if lat and lng:
                    base_url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}/@{lat},{lng},{zoom}z"
                else:
                    base_url = f"https://www.google.com/maps/search/{query.replace(' ', '+')}"
                
                self.driver.get(base_url)
                time.sleep(3) # Espera inicial para el radar

                # ══════════════════════════════════════════
                # DETECTOR DE FICHA ÚNICA (Redirect to place)
                # ══════════════════════════════════════════
                current_url = self.driver.current_url
                if "/maps/place/" in current_url:
                    logger.info("   🚩 Redirección directa a ficha de local detectada.")
                    # Si es una ficha, el 'id' es la URL misma
                    clean_link = current_url.split('?')[0]
                    all_valid_links[clean_link] = current_url
                    continue 

                # ══════════════════════════════════════════
                # SCROLL DE LISTA
                # ══════════════════════════════════════════
                try:
                    # Espera a que aparezca al menos un artículo o la lista
                    self.wait.until(lambda d: d.find_elements(By.CSS_SELECTOR, "div[role='article']") or d.find_elements(By.CSS_SELECTOR, "a[href*='/maps/place/']"))
                except:
                    # Chequear si hay un mensaje de "Sin conexión" o "Bot Challenge"
                    if "no puede conectarse" in self.driver.page_source or "Google" in self.driver.title and len(self.driver.page_source) < 1000:
                        logger.error("   ⚠️ Google detectó el bot o hay un error de conexión falso. Refrescando...")
                        self.driver.refresh()
                        time.sleep(5)
                
                # Intentar encontrar el feed de scroll
                feed = None
                try:
                    feed = self.driver.find_element(By.CSS_SELECTOR, "div[role='feed']")
                except:
                    try:
                        article = self.driver.find_element(By.CSS_SELECTOR, "div[role='article']")
                        feed = article.find_element(By.XPATH, "./../..")
                    except: pass
                
                found_count = 0
                max_scrolls = 15
                for s in range(max_scrolls):
                    if feed:
                        self.driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", feed)
                    else:
                        self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.END)
                    
                    time.sleep(2)
                    items = self.driver.find_elements(By.CSS_SELECTOR, "a[href*='/maps/place/']")
                    
                    if len(items) == found_count and len(items) > 0: 
                        break
                    found_count = len(items)
                    logger.info(f"      📜 Scroll {s+1}: {len(items)} items visibles.")
                    if len(items) >= max_resultados: break

                # Recolectar links
                items = self.driver.find_elements(By.CSS_SELECTOR, "a[href*='/maps/place/']")
                for item in items:
                    href = item.get_attribute("href")
                    if href and "google.com/maps/place" in href:
                        clean_link = href.split('?')[0]
                        if clean_link not in all_valid_links:
                             all_valid_links[clean_link] = href

            # ══════════════════════════════════════════
            # EXTRACCIÓN DE DATOS
            # ══════════════════════════════════════════
            logger.info(f"🚀 Extrayendo datos de {len(all_valid_links)} locales...")
            
            for link_id, full_link in all_valid_links.items():
                if len(candidates) >= max_resultados: break
                
                try:
                    self.driver.get(full_link)
                    # Esperar nombre
                    self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "h1")))
                    
                    nombre = self._get_text(By.TAG_NAME, "h1")
                    if not nombre: continue

                    direccion = self._get_attribute(By.CSS_SELECTOR, "button[data-item-id='address']", "aria-label") or ""
                    direccion = direccion.replace("Dirección: ", "")
                    
                    unique_id = f"{nombre}|{direccion}"
                    if unique_id in seen_names_addr: continue
                    seen_names_addr.add(unique_id)
                    
                    # Categoría
                    detalles_categoria = self._get_text(By.CSS_SELECTOR, "button[class*='DkEaL']") or ""
                    if not detalles_categoria:
                         detalles_categoria = self._get_text(By.XPATH, "//button[contains(@aria-label, 'Categoría')]") or ""
                    
                    # Filtro lista negra por categoría
                    texto_scan = f"{nombre} {detalles_categoria}".lower()
                    cat_blacklist = self._blacklist_map.get(categoria, []) + self.blacklist
                    if any(black in texto_scan for black in cat_blacklist):
                        logger.info(f"      🚫 Filtrado por blacklist: {nombre}")
                        continue

                    # Extracción reforzada de teléfono
                    telefono = self._extract_phone_robust()
                    
                    sitio_web = self._get_attribute(By.CSS_SELECTOR, "a[data-item-id='authority']", "href")
                    
                    calificacion = 0.0
                    try:
                        rating_el = self.driver.find_elements(By.CSS_SELECTOR, "div[role='img'][aria-label*='estrellas']")
                        if rating_el:
                            rating_str = rating_el[0].get_attribute("aria-label")
                            nums = re.findall(r"(\d[.,]\d)", rating_str)
                            if nums: calificacion = float(nums[0].replace(',', '.'))
                    except: pass

                    negocio = Negocio(
                        nombre=nombre,
                        telefono=telefono,
                        calificacion=calificacion,
                        sitio_web=sitio_web,
                        direccion=direccion,
                        categoria=detalles_categoria or categoria
                    )
                    candidates.append(negocio)
                    logger.info(f"      ✅ (+{len(candidates)}) {nombre}")

                except Exception: continue

            self.driver.quit()

            # ══════════════════════════════════════════════════════
            # FASE DE ENRIQUECIMIENTO (Tavily/Crawler/OSINT)
            # ══════════════════════════════════════════════════════
            enricher = LeadEnricher()
            finales = await enricher.enrich(candidates, ubicacion)

            return finales

        except Exception as e:
            logger.error(f"❌ Error Scraper: {e}")
            if self.driver: 
                try: self.driver.quit()
                except: pass
            return candidates

    def _extract_phone_robust(self) -> Optional[str]:
        """Extrae teléfono con múltiples fallbacks."""
        # Estrategia 1: Atributo data-item-id
        selectors = [
            "button[data-item-id^='phone']",
            "a[data-item-id^='phone']",
            "//button[contains(@aria-label, 'Teléfono')]",
            "//a[contains(@aria-label, 'Teléfono')]"
        ]
        
        for sel in selectors:
            try:
                el = None
                if sel.startswith("//"):
                    el = self.driver.find_element(By.XPATH, sel)
                else:
                    el = self.driver.find_element(By.CSS_SELECTOR, sel)
                
                label = el.get_attribute("aria-label")
                if label:
                    return label.replace("Teléfono: ", "").replace("Phone: ", "").strip()
            except: continue
        
        # Estrategia 2: Regex en texto
        try:
            body_text = self.driver.page_source
            for pattern in self.phone_patterns:
                match = pattern.search(body_text)
                if match: return match.group(0).strip()
        except: pass
        
        return None

    def _get_text(self, by, value):
        try: return self.driver.find_element(by, value).text
        except: return None

    def _get_attribute(self, by, value, attr):
        try: return self.driver.find_element(by, value).get_attribute(attr)
        except: return None
