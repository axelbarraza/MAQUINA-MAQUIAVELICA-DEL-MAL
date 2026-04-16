import asyncio
import logging
from pathlib import Path
import time
from typing import List, Dict
import urllib.parse
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.common.action_chains import ActionChains
import random
import re
import subprocess
import sqlite3

logger = logging.getLogger(__name__)

class MarketingBot:
    def __init__(self):
        self.driver = None
        self.wait = None
        self.base_dir = Path(__file__).resolve().parent.parent

    def _setup_driver(self):
        try:
            logger.info("🔧 Configurando Driver para Marketing...")
            
            # Aumentar tiempos de espera internos
            time.sleep(0.5)

            options = Options()
            # AISLAMIENTO: Cache externo para evitar reinicios de uvicorn
            user_data_dir = r"C:\Users\chaco\LeadFinder_Cache"
            Path(user_data_dir).mkdir(parents=True, exist_ok=True)
            
            options.add_argument(f"--user-data-dir={user_data_dir}")
            options.add_argument("--start-maximized")
            options.add_argument("--disable-gpu")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-software-rasterizer")
            options.add_argument("--disable-extensions")
            options.add_argument("--disable-blink-features=AutomationControlled")
            
            options.add_experimental_option("excludeSwitches", ["enable-automation"])
            options.add_experimental_option('useAutomationExtension', False)

            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=options)
            
            # Quitar bandera de automatización vía CDP
            self.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            })
            
            self.wait = WebDriverWait(self.driver, 120) 
            return True
        except Exception as e:
            logger.error(f"❌ Error iniciando driver: {e}")
            return False

    async def enviar_campana(self, plataforma: str, leads: List[Dict], mensaje: str, image_path: str = None, add_greeting: bool = False, db_path: str = None):
        if not self._setup_driver():
            return False

        self.db_path = db_path

        try:
            total = len(leads)
            logger.info(f"🚀 Iniciando campaña {plataforma} para {total} leads")
            
            if plataforma == "whatsapp":
                await self._process_whatsapp(leads, mensaje, image_path, add_greeting, omnichannel=False)
            elif plataforma == "instagram_likes":
                await self._process_instagram_likes(leads)
            elif plataforma == "omnichannel":
                await self._process_whatsapp(leads, mensaje, image_path, add_greeting, omnichannel=True)
            elif plataforma == "instagram":
                # Placeholder for Instagram logic
                logger.warning("Instagram sender not yet implemented")
            elif plataforma == "facebook":
                # Placeholder for Facebook logic
                logger.warning("Facebook sender not yet implemented")
                
        except Exception as e:
            logger.error(f"❌ Error en campaña: {e}")
        finally:
            logger.info("🏁 Campaña finalizada. Esperando 60s de gracia para asegurar envíos finales...")
            await asyncio.sleep(60)
            if self.driver:
                self.driver.quit()

    def _mark_lead_sent(self, lead_id):
        """Marca un lead como enviado en la base de datos"""
        if not self.db_path or not lead_id:
            return
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("UPDATE leads SET marketing_enviado = 1 WHERE id = ?", (lead_id,))
            conn.commit()
            conn.close()
            logger.info(f"      ✅ Lead #{lead_id} marcado como enviado en BD")
        except Exception as e:
            logger.error(f"      ⚠️ Error marcando lead #{lead_id} como enviado: {e}")

    def _copy_file_to_clipboard(self, file_path):
        """
        ESTRATEGIA USER: Copia la IMAGEN (bitmap) al portapapeles usando PowerShell.
        Esto hace que al pegar (Ctrl+V) se detecte como imagen pegada, no como archivo.
        """
        try:
            abs_path = str(Path(file_path).resolve())
            # Comando clave proporcionado por el user: [System.Windows.Forms.Clipboard]::SetImage...
            cmd = f"Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; [System.Windows.Forms.Clipboard]::SetImage([System.Drawing.Image]::FromFile('{abs_path}'))"
            
            result = subprocess.run(["powershell", "-command", cmd], capture_output=True, text=True, timeout=10)
            if result.returncode != 0:
                logger.error(f"❌ Error PowerShell: {result.stderr}")
                return False
                
            logger.info(f"      📋 Imagen copiada al portapapeles (SetImage): {abs_path}")
            return True
        except Exception as e:
            logger.error(f"❌ Error copiando imagen al clipboard: {e}")
            return False

    def _clean_phone(self, phone: str) -> str:
        """
        Limpia y formatea el número para WhatsApp Web.
        Maneja formatos argentinos como 03541 -> 5493541
        """
        if not phone: return ""
        
        # 1. Solo números
        clean = "".join(filter(str.isdigit, str(phone)))
        
        # 2. Manejo de prefijos argentinos típicos
        # Si empieza con 0, quitarlo (ej: 03541 -> 3541)
        if clean.startswith("0"):
            clean = clean[1:]
        
        # Si el número resultante tiene 10 dígitos (ej: 3541123456), 
        # asumimos que es Argentina y le falta el 549
        if len(clean) == 10:
            clean = "549" + clean
            
        # Si tiene 12 dígitos y empieza con 54 (ej: 543541123456)
        # WhatsApp suele preferir el formato con el '9' intermedio (549...)
        if len(clean) == 12 and clean.startswith("54") and not clean.startswith("549"):
            clean = "549" + clean[2:]
            
        # Si no tiene código de país, asumir Argentina 549
        if len(clean) <= 10 and not clean.startswith("54"):
            clean = "549" + clean
            
        return clean

    def _process_text(self, text: str, lead_name: str, add_greeting: bool = False) -> str:
        """
        Personaliza el mensaje con el nombre del lead y variaciones aleatorias.
        """
        final_text = text
        
        # 0. Agregar Saludo Variable (Si se solicita)
        if add_greeting:
            name_part = lead_name.strip().title() if lead_name else ""
            
            if name_part:
                # Saludos con nombre (Variedad solicitada por el usuario)
                greetings_with_name = [
                    f"¡Hola! Saludos a toda la gente de {name_part}.",
                    f"¡Hola, qué tal! ¿Cómo están en {name_part}?",
                    f"¡Muy buenos días! Un gusto saludarlos, equipo de {name_part}.",
                    f"¡Hola, {name_part}! ¿Cómo va todo?",
                    f"¡Un gusto saludarlos! ¿Todo bien por {name_part}?",
                    f"¡Excelente jornada para la gente de {name_part}!",
                    f"¡Buenas! ¿Cómo los trata el día en {name_part}?",
                    f"¡Hola, equipo de {name_part}! ¿Todo en orden?",
                    f"¡Hola, qué tal! Saludos para todos en {name_part}.",
                    f"¡Muy buenos días a toda la gente de {name_part}!"
                ]
                prefix = random.choice(greetings_with_name)
            else:
                # Saludos neutros si no hay nombre (Evita "Hola Hola")
                neutral_greetings = [
                    "¡Hola! ¿Cómo va todo?",
                    "¡Hola, qué tal! ¿Cómo están?",
                    "¡Muy buenos días! Un gusto saludarlos.",
                    "¡Un gusto saludarlos! Espero que tengan un excelente día.",
                    "¡Hola! ¿Todo bien por ahí?",
                    "¡Buenas! Paso por aquí para saludarlos.",
                    "¡Excelente jornada! ¿Cómo va eso?",
                    "¡Hola, qué tal! ¿Todo en orden?"
                ]
                prefix = random.choice(neutral_greetings)
            
            final_text = f"{prefix}\n\n{text}"

        # 1. Reemplazo de nombre (Por si el usuario puso {nombre} manualmente en el cuerpo)
        if lead_name:
            clean_name = lead_name.strip().title()
            final_text = re.sub(r'\{nombre\}', clean_name, final_text, flags=re.IGNORECASE)
        
        # 2. Spintax: {Opción A|Opción B|Opción C}
        pattern = r'\{([^{}]+?)\}'
        while True:
            match = re.search(pattern, final_text)
            if not match:
                break
            options = match.group(1).split('|')
            replacement = random.choice(options)
            final_text = final_text[:match.start()] + replacement + final_text[match.end():]
        
        return final_text

    async def _human_type(self, element, text: str):
        """
        Simula escritura humana preservando EXACTAMENTE espacios y sangrías.
        Usa una técnica híbrida: JS para el texto (emojis) y Selenium para Newlines.
        """
        try:
            self.driver.execute_script("arguments[0].focus();", element)
            # Limpiar (opcional si ya se limpió fuera, pero por seguridad)
            self.driver.execute_script("document.execCommand('selectAll', false, null); document.execCommand('delete', false, null);", element)
            await asyncio.sleep(0.5)

            lines = text.split('\n')
            for i, line in enumerate(lines):
                if line:
                    # Escribimos caracter por caracter en lugar de toda la línea de golpe
                    for char in line:
                        self.driver.execute_script("document.execCommand('insertText', false, arguments[0]);", char)
                        # Pausa aleatoria entre letras (aprox 60-150 PPM)
                        await asyncio.sleep(random.uniform(0.03, 0.1))
                    # Pequeña pausa de "ritmo" al terminar un párrafo/línea
                    await asyncio.sleep(random.uniform(0.5, 1.0))
                
                if i < len(lines) - 1:
                    # SHIFT + ENTER: El estándar de oro para saltos de línea en WhatsApp Web
                    # Como no tiene caracteres BMP prohibidos, es seguro usar Selenium aquí.
                    ActionChains(self.driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
                    await asyncio.sleep(random.uniform(0.1, 0.2))
                    
            logger.info("      ✅ Escritura con formato completada")
        except Exception as e:
            logger.error(f"      ❌ Falló escritura: {e}")
            try: element.send_keys(text)
            except: pass

    async def _move_mouse_like_human(self, element):
        """Mueve el mouse hacia el elemento con un offset aleatorio simulando movimiento humano"""
        try:
            action = ActionChains(self.driver)
            action.move_to_element_with_offset(element, random.randint(-5, 5), random.randint(-5, 5))
            action.perform()
            await asyncio.sleep(random.uniform(0.1, 0.3)) # Pausa al llegar
        except Exception:
            pass # Si falla el movimiento visual, no interrumpimos el flujo critico

    async def _process_whatsapp(self, leads: List[Dict], mensaje: str, image_path: str, add_greeting: bool, omnichannel: bool = False):
        logger.info("📱 Abriendo WhatsApp Web...")
        self.driver.get("https://web.whatsapp.com")
        
        # Wait for login
        try:
            logger.info("⏳ Esperando inicio de sesión...")
            self.wait.until(EC.presence_of_element_located((By.ID, "side")))
            logger.info("✅ WhatsApp Web listo")
            
            if omnichannel:
                main_whatsapp_win = self.driver.current_window_handle
                self.driver.execute_script("window.open('https://www.instagram.com/', '_blank');")
                await asyncio.sleep(1)
                
                new_wins = [w for w in self.driver.window_handles if w != main_whatsapp_win]
                if new_wins:
                    self.driver.switch_to.window(new_wins[-1])
                    logger.info("⏳ [OMNICANAL] Asegúrate de estar logueado en Instagram (20 seg)...")
                    await asyncio.sleep(20)
                    self.driver.close()
                    self.driver.switch_to.window(main_whatsapp_win)
                else:
                    logger.warning("⚠️ Popup bloqueado en Instagram. Asegúrate de permitir popups.")
                
        except Exception as e:
            logger.error(f"❌ Error durante inicio principal: {e}")
            return

        
        # Configuración "Coffee Break"
        messages_sent_count = 0
        coffee_break_threshold = random.randint(8, 14) # Pausa más frecuente (cada 8-14 mensajes)

        for i, lead in enumerate(leads):
            # 0. VERIFICAR SESIÓN (Heartbeat) - Si se cerró la ventana, reintentar.
            try:
                _ = self.driver.current_url
            except Exception:
                logger.warning("⚠️ El navegador se cerró o perdió la conexión. Reiniciando driver...")
                if not self._setup_driver():
                    logger.error("❌ No se pudo recuperar el navegador. Abortando campaña.")
                    break
                # Re-abrir WhatsApp y esperar login
                self.driver.get("https://web.whatsapp.com")
                try:
                    self.wait.until(EC.presence_of_element_located((By.ID, "side")))
                    logger.info("✅ Sesión recuperada correctamente")
                except:
                    logger.error("❌ Falló el re-login. Abortando.")
                    break

            # 1. COFFEE BREAK CHECK
            if messages_sent_count >= coffee_break_threshold:
                coffee_time = random.randint(300, 600) # 5 a 10 minutos
                logger.info(f"   ☕ COFFEE BREAK: Tomando un descanso de {int(coffee_time/60)} minutos...")
                await asyncio.sleep(coffee_time)
                
                # Reset contadores
                messages_sent_count = 0
                coffee_break_threshold = random.randint(12, 18)
                logger.info("   ☕ Fin del descanso. Volviendo al trabajo.")

            # Preparar número y mensaje personalizado
            nombre_lead = lead.get("nombre", "")
            mensaje_final = self._process_text(mensaje, nombre_lead, add_greeting)
            phone = self._clean_phone(lead.get("whatsapp") or lead.get("telefono"))
            
            if not phone:
                 logger.warning(f"   ⚠️ Sin teléfono válido para {nombre_lead}")
                 continue
            
            logger.info(f"📨 ({i+1}/{len(leads)}) Procesando {lead['nombre']} ({phone})...")
            
            if omnichannel:
                try:
                    await self._like_single_instagram(lead)
                except Exception as e_omni:
                    logger.error(f"   ❌ Error no controlado en Instagram Omnicanal: {e_omni}")
            
            try:
                # 1. NAVEGAR (URL Optimizada)
                url = f"https://web.whatsapp.com/send/?phone={phone}&text=&type=phone_number&app_absent=0"
                self.driver.get(url)
                
                # 2. ESPERAR CARGA (Pantallas intermedias de WhatsApp)
                try:
                    # Buffer inicial para que aparezca el "Cargando"
                    await asyncio.sleep(3)
                    
                    # Espera dinámica para que desaparezcan los carteles de "Cargando..."
                    wait_count = 0
                    while wait_count < 15: # Máximo 15 segundos extra de paciencia
                        loading = self.driver.find_elements(By.XPATH, "//*[contains(text(), 'Cargando') or contains(text(), 'Iniciando')]")
                        if not loading:
                            break
                        await asyncio.sleep(1)
                        wait_count += 1
                        
                    # Ahora sí, buscar el textbox
                    textbox = None
                    wait_time = 0
                    max_wait = 30 # Hasta 30 segundos para que cargue el chat
                    while wait_time < max_wait:
                        try:
                            # 1. Chequear textbox
                            tb = self.driver.find_elements(By.XPATH, "//footer//div[@contenteditable='true']")
                            if tb and tb[0].is_displayed() and tb[0].is_enabled():
                                textbox = tb[0]
                                break
                                
                            # 2. Buscar modal de error ("El número de teléfono compartido es inválido")
                            error_dialog = self.driver.find_elements(By.XPATH, "//div[@data-animate-modal-popup='true'] | //div[@role='alertdialog']")
                            if error_dialog:
                                modal_text = error_dialog[0].text.lower()
                                if any(w in modal_text for w in ['inválido', 'invalid', 'no existe', 'no es válido']):
                                    logger.warning(f"   ⚠️ El número {phone} NO EXISTE en WhatsApp o es inválido.")
                                    # Intentar cerrar el popup con el botón (generalmente 'Aceptar' u 'OK')
                                    btns = error_dialog[0].find_elements(By.TAG_NAME, "button")
                                    if btns:
                                        try: self.driver.execute_script("arguments[0].click();", btns[0])
                                        except: pass
                                    break # Salir del while, textbox = None
                                    
                        except Exception:
                            pass
                            
                        await asyncio.sleep(1)
                        wait_time += 1
                        
                    if not textbox:
                        raise Exception("El número de teléfono NO EXISTE en WhatsApp o tardó demasiado en cargar")
                        
                    logger.info("   ✅ Chat cargado correctamente")
                except Exception as e_load:
                    logger.warning(f"   ⚠️ No se detectó el chat de {nombre_lead}: {e_load}")
                    continue

                # Asegurar foco (Mouse Humano)
                await self._move_mouse_like_human(textbox)
                textbox.click()
                await asyncio.sleep(random.uniform(1.0, 2.0))

                # 3. ESCRIBIR TEXTO (Stable Human Typing)
                logger.info("      ⌨️  Iniciando escritura...")
                await self._human_type(textbox, mensaje_final)
                
                # Pausa "revisión" corta
                await asyncio.sleep(random.uniform(1.5, 3.0)) 
                
                # Enviar texto primero (Enter)
                textbox.send_keys(Keys.ENTER)
                logger.info("      ▶️ Texto enviado")
                messages_sent_count += 1 # Incrementar contador
                
                # Esperar confirmación visual de envío (relojito o tildes)
                await asyncio.sleep(3)
                
                # Marcar como enviado en BD
                self._mark_lead_sent(lead.get('id'))

                # 4. PEGAR IMAGEN (User Step 3)
                if image_path and Path(image_path).exists():
                    logger.info("   📎 Pegando imagen (Estrategia User Ctrl+V)...")
                    
                    # A. Copiar al Portapapeles (SetImage)
                    if self._copy_file_to_clipboard(image_path):
                        
                        # B. Pegar (Ctrl+V)
                        # Asegurar foco nuevamente por si acaso
                        await self._move_mouse_like_human(textbox)
                        textbox.click()
                        await asyncio.sleep(1)
                        
                        ActionChains(self.driver).key_down(Keys.CONTROL).send_keys('v').key_up(Keys.CONTROL).perform()
                        logger.info("      📋 Ctrl+V ejecutado")
                        
                        # 5. MANEJAR MODAL PREVIEW (User Step 4)
                        try:
                            logger.info("      ⏳ Esperando modal de vista previa...")
                            # Esperar a que aparezca el botón de enviar del modal
                            # Usamos un selector genérico para el botón de enviar
                            send_btn = self.wait.until(EC.element_to_be_clickable((By.XPATH, "//span[@data-icon='send'] | //div[@aria-label='Enviar'] | //div[contains(@class, 'matched-text')]")))
                            await asyncio.sleep(1.5) # Estabilización
                            
                            # Clickeo Javascript (User Tip) -> Upgrade a Click con Mouse si es posible, pero JS es mas seguro para completar
                            await self._move_mouse_like_human(send_btn)
                            self.driver.execute_script("arguments[0].click();", send_btn)
                            logger.info("      ▶️ Imagen enviada (Click JS en Preview)")
                            
                            # Esperar subida
                            await asyncio.sleep(5) 
                            
                        except Exception as e_preview:
                            logger.error(f"      ❌ Falló envío en preview (¿No apareció el modal?): {e_preview}")
                            # Fallback ENTER
                            ActionChains(self.driver).send_keys(Keys.ENTER).perform()
                            await asyncio.sleep(2)
                    else:
                        logger.error("      ❌ Falló copia al clipboard")

                # 6. Anti-Ban Delay Aleatorio (120s - 300s)
                delay = random.randint(120, 300)
                logger.info(f"   ⏳ Esperando {delay}s para evitar ban...")
                await asyncio.sleep(delay)

            except Exception as e:
                logger.error(f"   ❌ Error lead {lead.get('nombre', 'Desconocido')}: {e}")

    async def _process_instagram_likes(self, leads: List[Dict]):
        """
        Recorre los leads, va a su Instagram (si existe), y da like a las últimas 2 fotos.
        """
        logger.info("📸 Iniciando campaña de Instagram Likes...")
        self.driver.get("https://www.instagram.com/")
        
        # Esperar login manual si es necesario
        logger.info("⏳ Tienes 30 segundos para verificar que estés logueado en Instagram...")
        await asyncio.sleep(10) # Pequeña espera inicial
        
        try:
            # Check simple de si cargó el feed o pide login
            # No bloqueante crítico, pero bueno para loguear
            if "login" in self.driver.current_url:
                logger.warning("⚠️ Parece que no has iniciado sesión en Instagram. Por favor logueate.")
                await asyncio.sleep(20)
        except:
            pass

        count = 0
        for i, lead in enumerate(leads):
            try:
                # 1. Obtener URL de Instagram
                socials = lead.get('socials', {})
                # A veces socials viene como string, asegurar dict
                if isinstance(socials, str):
                    import json
                    try: socials = json.loads(socials)
                    except: socials = {}
                
                ig_url = socials.get('instagram')
                
                # Si no hay en socials, buscar si el sitio web es de ig (raro pero posible)
                if not ig_url and "instagram.com" in str(lead.get('sitio_web', '')):
                    ig_url = lead.get('sitio_web')

                if not ig_url:
                    continue

                logger.info(f"📸 ({i+1}/{len(leads)}) Visitando Instagram de {lead['nombre']}...")
                
                # Corrección de URL si falta protocolo
                if not ig_url.startswith("http"):
                    ig_url = f"https://{ig_url}"

                self.driver.get(ig_url)
                await asyncio.sleep(random.uniform(4, 7))

                # 2. Buscar Posts
                # Selectores comunes de Grid de posts en perfil
                try:
                    logger.info("      🔎 Buscando posts en el perfil...")
                    
                    # Esperar cualquier contenido principal
                    try:
                        self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "main")))
                    except:
                        pass # Si no hay main, seguimos intentando buscar
                        
                    # Estrategia A: Links directos con href /p/ o /reel/ dentro de un main o article
                    posts = self.driver.find_elements(By.XPATH, "//main//a[contains(@href, '/p/') or contains(@href, '/reel/')] | //article//a[contains(@href, '/p/') or contains(@href, '/reel/')]")
                    
                    # Estrategia B: Si falla, buscar cualquier link relativo que parezca post
                    if not posts:
                        logger.info("      ⚠️ Estrategia A falló. Probando Estrategia B (Links genéricos)...")
                        all_links = self.driver.find_elements(By.TAG_NAME, "a")
                        posts = [a for a in all_links if '/p/' in a.get_attribute('href') or '/reel/' in a.get_attribute('href')]
                        # Deduplicar
                        posts = list({p.get_attribute('href'): p for p in posts}.values())
 
                    if not posts:
                        logger.warning("      ⚠️ No se encontraron posts públicos (0 encontrados).")
                        continue

                    # Tomar los primeros 3 (backup) y limitar a 2 únicos
                    unique_urls = []
                    for p in posts:
                        u = p.get_attribute('href')
                        if u and u not in unique_urls:
                            unique_urls.append(u)
                        if len(unique_urls) >= 2:
                            break
                    
                    logger.info(f"      👍 Se encontraron {len(unique_urls)} posts para dar like.")

                    for index, p_url in enumerate(unique_urls):
                        logger.info(f"      [{index+1}/{len(unique_urls)}] Navegando a: {p_url}")
                        self.driver.get(p_url)
                        await asyncio.sleep(random.uniform(4, 6)) 
                        
                        # Estrategia Mejorada V3 (Final):
                        # SOLO DOBLE CLICK.
                        
                        like_success = False
                        try:
                            # Asegurar carga de imagen o video
                            self.wait.until(EC.presence_of_element_located((By.XPATH, "//article//img | //article//video | //main//img | //main//video")))
                            
                            logger.info("         🖱️ Intentando dar Like...")
                            try:
                                # Intento 1: Buscar elemento con aria-label='Like' o 'Me gusta'
                                like_btn = self.driver.find_elements(By.XPATH, "//*[@aria-label='Like' or @aria-label='Me gusta' or @aria-label='like' or @aria-label='me gusta']")
                                already_liked = self.driver.find_elements(By.XPATH, "//*[@aria-label='Unlike' or @aria-label='Ya no me gusta' or @aria-label='unlike' or @aria-label='ya no me gusta']")
                                
                                if already_liked:
                                    logger.info("         👍 El post ya tenía like previamente.")
                                    like_success = True
                                elif like_btn:
                                    # Asegurarnos de clickear el botón contenedor si lo tiene
                                    self.driver.execute_script("""
                                        var el = arguments[0];
                                        var btn = el.closest('[role="button"]') || el.closest('button') || el;
                                        btn.click();
                                    """, like_btn[0])
                                    logger.info("         ❤️ Like dado (Botón directo)")
                                    like_success = True
                                else:
                                    # Fallback: Doble click en la primera imagen o video encontrado
                                    center_element = self.driver.find_element(By.XPATH, "(//article//img)[1] | (//article//video)[1] | (//main//img)[1] | (//main//video)[1]")
                                    action = ActionChains(self.driver)
                                    action.move_to_element(center_element).double_click().perform()
                                    logger.info("         ❤️ Like dado (Doble Click Universal)")
                                    like_success = True
                            except Exception as e_dbl:
                                logger.error(f"         ❌ Falló el like: {e_dbl}")

                        except Exception as e_load:
                            logger.error(f"      ❌ Error cargando post (Timeout?): {e_load}")

                        # Pausa entre likes
                        await asyncio.sleep(random.uniform(2, 4))

                except Exception as e_grid:
                   logger.error(f"      ❌ Error buscando posts: {e_grid}")

                # Anti-ban delay entre perfiles
                delay = random.uniform(30, 60)
                logger.info(f"   ⏳ Esperando {int(delay)}s...")
                await asyncio.sleep(delay)

            except Exception as e:
                logger.error(f"   ❌ Error procesando Instagram de {lead.get('nombre', 'Desconocido')}: {e}")

        logger.info("🏁 Campaña de Instagram finalizada.")

    async def _like_single_instagram(self, lead: Dict):
        """Asistente omnicanal: Da likes a un solo perfil sin matar el loop principal"""
        original_window = self.driver.current_window_handle
        switched_to_ig = False
        socials = lead.get('socials', {})
        if isinstance(socials, str):
            import json
            try: socials = json.loads(socials)
            except: socials = {}
        
        ig_url = socials.get('instagram')
        if not ig_url and "instagram.com" in str(lead.get('sitio_web', '')):
            ig_url = lead.get('sitio_web')

        if not ig_url:
            logger.info("      ⚠️ Sin Instagram detectado.")
            return

        if not ig_url.startswith("http"): ig_url = f"https://{ig_url}"

        logger.info(f"   📸 Visitando Instagram: {ig_url}")
        self.driver.execute_script(f"window.open('{ig_url}', '_blank');")
        await asyncio.sleep(1)
        
        new_windows = [w for w in self.driver.window_handles if w != original_window]
        if not new_windows:
            logger.warning("      ⚠️ No se pudo abrir la pestaña de Instagram (¿Popups bloqueados?). Salteando like.")
            return
            
        self.driver.switch_to.window(new_windows[-1])
        switched_to_ig = True
        await asyncio.sleep(random.uniform(4, 7))

        try:
            posts = self.driver.find_elements(By.XPATH, "//main//a[contains(@href, '/p/') or contains(@href, '/reel/')] | //article//a[contains(@href, '/p/') or contains(@href, '/reel/')]")
            if not posts:
                all_links = self.driver.find_elements(By.TAG_NAME, "a")
                posts = [a for a in all_links if '/p/' in a.get_attribute('href') or '/reel/' in a.get_attribute('href')]
                posts = list({p.get_attribute('href'): p for p in posts}.values())
                
            unique_urls = []
            for p in posts:
                u = p.get_attribute('href')
                if u and u not in unique_urls: unique_urls.append(u)
                if len(unique_urls) >= 2: break
                
            if unique_urls:
                for p_url in unique_urls:
                    self.driver.get(p_url)
                    await asyncio.sleep(random.uniform(3, 5))
                    try:
                        self.wait.until(EC.presence_of_element_located((By.XPATH, "//article//img | //article//video | //main//img | //main//video")))
                        
                        like_btn = self.driver.find_elements(By.XPATH, "//*[@aria-label='Like' or @aria-label='Me gusta' or @aria-label='like' or @aria-label='me gusta']")
                        already_liked = self.driver.find_elements(By.XPATH, "//*[@aria-label='Unlike' or @aria-label='Ya no me gusta' or @aria-label='unlike' or @aria-label='ya no me gusta']")
                        
                        if already_liked:
                            logger.info("      👍 El post ya tenía like previamente.")
                        elif like_btn:
                            self.driver.execute_script("""
                                var el = arguments[0];
                                var btn = el.closest('[role="button"]') || el.closest('button') || el;
                                btn.click();
                            """, like_btn[0])
                            logger.info("      ❤️ Like dado (Botón directo)")
                        else:
                            center_element = self.driver.find_element(By.XPATH, "(//article//img)[1] | (//article//video)[1] | (//main//img)[1] | (//main//video)[1]")
                            ActionChains(self.driver).move_to_element(center_element).double_click().perform()
                            logger.info("      ❤️ Like dado (Doble click Universal)")
                    except Exception as e_like:
                        logger.error(f"      ❌ Error al dar like: {e_like}")
                    await asyncio.sleep(random.uniform(2, 4))
        except Exception as e:
            logger.error(f"      ❌ Error buscando posts: {e}")
            
        finally:
            if switched_to_ig:
                try:
                    self.driver.close()
                except Exception:
                    pass
            
            try:
                self.driver.switch_to.window(original_window)
            except Exception:
                pass
