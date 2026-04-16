import uvicorn
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from contextlib import asynccontextmanager
import sqlite3
import logging
from pathlib import Path
from typing import Optional, List
import json
import asyncio
import sys
import random

# Cargar variables de entorno (.env) ANTES de importar módulos que las usen
from dotenv import load_dotenv
load_dotenv()

# CRITICAL FIX: Asyncio Policy for Windows must be set at startup
# and applied to every process (including uvicorn workers)
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Configuración
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "database" / "leads.db"
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

# Crear directorios
for dir_path in [STATIC_DIR, TEMPLATES_DIR, BASE_DIR / "database", BASE_DIR / "scraper"]:
    dir_path.mkdir(exist_ok=True)

# Logging configuration
log_path = BASE_DIR / "app.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(log_path, encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Templates
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# Importar scraper
try:
    from scraper.google_maps_scraper import GoogleMapsScraper
    scraper_disponible = True
except ImportError as e:
    logger.error(f"❌ Error importando scraper: {e}")
    scraper_disponible = False

# Base de datos
def init_database():
    """Inicializar base de datos SQLite con esquema actualizado"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        # Tabla de Leads con nuevos campos
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                telefono TEXT,
                email TEXT,
                direccion TEXT,
                ciudad TEXT,
                calificacion REAL,
                tiene_web BOOLEAN DEFAULT FALSE,
                sitio_web TEXT,
                socials TEXT, -- JSON stored as string
                whatsapp TEXT,
                resumen TEXT,
                fuente TEXT DEFAULT 'Google Maps',
                fecha_descubrimiento TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                estado TEXT DEFAULT 'pendiente',
                notas TEXT,
                prioridad INTEGER DEFAULT 1
            )
        """)

        # Verificar columnas nuevas si la tabla ya existía (simple migration)
        cursor.execute("PRAGMA table_info(leads)")
        columns = [info[1] for info in cursor.fetchall()]
        new_cols = {
            'email': 'TEXT',
            'socials': 'TEXT',
            'whatsapp': 'TEXT', 
            'resumen': 'TEXT',
            'categoria': "TEXT DEFAULT ''",
            'marketing_enviado': 'BOOLEAN DEFAULT 0'
        }
        for col, type_ in new_cols.items():
            if col not in columns:
                try:
                    cursor.execute(f"ALTER TABLE leads ADD COLUMN {col} {type_}")
                    logger.info(f"Columna agregada: {col}")
                except Exception as e:
                    logger.warning(f"No se pudo agregar columna {col}: {e}")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS busquedas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ubicacion TEXT NOT NULL,
                radio_km INTEGER DEFAULT 10,
                categoria TEXT DEFAULT '',
                fecha_busqueda TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                leads_encontrados INTEGER DEFAULT 0
            )
        """)

        # Migration for busquedas table too
        cursor.execute("PRAGMA table_info(busquedas)")
        b_cols = [info[1] for info in cursor.fetchall()]
        if 'categoria' not in b_cols:
            cursor.execute("ALTER TABLE busquedas ADD COLUMN categoria TEXT DEFAULT ''")

        conn.commit()
        conn.close()
        logger.info("✅ Base de datos inicializada")

    except Exception as e:
        logger.error(f"❌ Error base de datos: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ciclo de vida de la app"""
    init_database()
    logger.info("🚀 Aplicación lista")
    yield
    logger.info("📴 Aplicación cerrada")

app = FastAPI(
    title="LeadFinder B2B",
    description="Motor de prospección comercial multi-rubro con scraping inteligente y marketing automatizado",
    version="5.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Rutas web
@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})

# API
@app.delete("/api/system/reset")
async def reset_database():
    """Reiniciar la base de datos completamente"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM leads")
        cursor.execute("DELETE FROM busquedas")
        cursor.execute("DELETE FROM sqlite_sequence") # Reset auto-increment
        conn.commit()
        conn.close()
        logger.info("♻️ Base de datos reiniciada por el usuario")
        return JSONResponse({"success": True, "message": "Base de datos vaciada correctamente"})
    except Exception as e:
        return JSONResponse({"success": False, "message": str(e)}, status_code=500)

@app.post("/api/leads/buscar")
async def buscar_leads(
    ubicacion: str = Form(...), 
    radio_km: int = Form(10),
    categoria: str = Form("futbol_sintetico"),
    lat: Optional[float] = Form(None),
    lng: Optional[float] = Form(None)
):
    """Buscar leads reales en Google Maps + Web Crawling"""
    if not scraper_disponible:
        return JSONResponse({"success": False, "message": "Scraper no disponible"}, status_code=500)

    try:
        logger.info(f"🔍 API Request - Categoría: {categoria} | Ubicación: {ubicacion} | Radio: {radio_km}km | Lat/Lng: {lat}/{lng}")
        scraper = GoogleMapsScraper()
        
        # Pasar coordenadas si existen
        negocios = await scraper.buscar_negocios(
            ubicacion=ubicacion, 
            categoria=categoria,
            radio_km=radio_km, 
            max_resultados=200,
            lat=lat,
            lng=lng
        )

        nuevos = []
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        for n in negocios:
            # Serializar socials a JSON
            socials_json = json.dumps(n.socials) if n.socials else None

            # Insertar o ignorar duplicados por nombre y ciudad
            cursor.execute("""
                SELECT id FROM leads WHERE nombre = ? AND ciudad = ?
            """, (n.nombre, ubicacion))
            
            exists = cursor.fetchone()
            
            if not exists:
                cursor.execute("""
                    INSERT INTO leads 
                    (nombre, telefono, email, direccion, ciudad, calificacion, sitio_web, 
                     tiene_web, socials, whatsapp, resumen, estado, prioridad, categoria)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    n.nombre,
                    n.telefono,
                    n.email,
                    n.direccion,
                    ubicacion,
                    n.calificacion,
                    n.sitio_web,
                    bool(n.sitio_web),
                    socials_json,
                    n.whatsapp,
                    n.resumen,
                    "pendiente", 
                    2 if n.email or n.whatsapp else 1,
                    categoria
                ))
                
                if cursor.lastrowid:
                    nuevos.append({
                        "id": cursor.lastrowid,
                        "nombre": n.nombre,
                        "email": n.email,
                        "whatsapp": n.whatsapp
                    })

        # Registrar búsqueda
        cursor.execute("INSERT INTO busquedas (ubicacion, radio_km, categoria, leads_encontrados) VALUES (?, ?, ?, ?)", 
                       (ubicacion, radio_km, categoria, len(nuevos)))

        conn.commit()
        conn.close()

        return JSONResponse({
            "success": True,
            "message": f"✅ Encontrados {len(nuevos)} nuevos leads",
            "total": len(nuevos),
            "data": nuevos
        })

    except Exception as e:
        logger.error(f"❌ Error búsqueda: {e}")
        return JSONResponse({"success": False, "message": str(e)}, status_code=500)

@app.get("/api/leads")
async def listar_leads(estado: Optional[str] = None):
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        query = "SELECT * FROM leads WHERE 1=1"
        params = []
        if estado:
            query += " AND estado = ?"
            params.append(estado)
            
        query += " ORDER BY fecha_descubrimiento DESC"
        cursor.execute(query, params)
        
        leads = []
        for row in cursor.fetchall():
            d = dict(row)
            if d['socials']:
                try:
                    d['socials'] = json.loads(d['socials'])
                except:
                    d['socials'] = {}
            leads.append(d)

        conn.close()
        return JSONResponse({"success": True, "data": leads})
    except Exception as e:
        return JSONResponse({"success": False, "message": str(e)}, status_code=500)

@app.put("/api/leads/{lead_id}/estado")
async def actualizar_estado(lead_id: int, estado: str = Form(...)):
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE leads SET estado = ? WHERE id = ?", (estado, lead_id))
        conn.commit()
        conn.close()
        return JSONResponse({"success": True})
    except Exception as e:
        return JSONResponse({"success": False, "message": str(e)}, status_code=500)

@app.get("/api/leads/estadisticas")
async def obtener_estadisticas():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN email IS NOT NULL OR whatsapp IS NOT NULL THEN 1 ELSE 0 END) as contactables,
                SUM(CASE WHEN estado = 'pendiente' THEN 1 ELSE 0 END) as pendientes
            FROM leads
        """)
        stats = cursor.fetchone()
        conn.close()
        return JSONResponse({
            "success": True,
            "data": {
                "total_leads": stats[0] or 0,
                "contactables": stats[1] or 0,
                "pendientes": stats[2] or 0
            }
        })
    except Exception:
        return JSONResponse({"success": True, "data": {"total_leads": 0, "contactables": 0, "pendientes": 0}})

@app.get("/api/leads/available-count")
async def available_count_for_marketing(filtro: str = "todos"):
    """Retorna cuántos leads están disponibles para enviar (no enviados aún)"""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        query = "SELECT COUNT(*) FROM leads WHERE (whatsapp IS NOT NULL OR telefono IS NOT NULL) AND (marketing_enviado = 0 OR marketing_enviado IS NULL)"
        if filtro == "pendientes":
            query += " AND estado = 'pendiente'"
        cursor.execute(query)
        count = cursor.fetchone()[0] or 0
        conn.close()
        return JSONResponse({"success": True, "count": count})
    except Exception as e:
        return JSONResponse({"success": False, "count": 0, "message": str(e)})

# Marketing API
from fastapi import UploadFile, File, BackgroundTasks
import shutil
from scraper.marketing_bot import MarketingBot

USER_DATA_DIR = BASE_DIR / "selenium_data"
UPLOAD_DIR = STATIC_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
USER_DATA_DIR.mkdir(exist_ok=True)

@app.post("/api/marketing/send")
async def send_marketing(
    background_tasks: BackgroundTasks,
    plataforma: str = Form(...),
    message: str = Form(...),
    filtro: str = Form("pendientes"),
    max_envios: Optional[int] = Form(None),
    test_phone: str = Form(None),
    test_phone_1: str = Form(None),
    test_name_1: str = Form(None),
    test_insta_1: str = Form(None),
    test_phone_2: str = Form(None),
    test_name_2: str = Form(None),
    test_insta_2: str = Form(None),
    image: UploadFile = File(None),
    add_greeting: bool = Form(False)
):
    try:
        # Save image
        image_path = None
        if image:
            image_path = UPLOAD_DIR / image.filename
            with open(image_path, "wb") as buffer:
                shutil.copyfileobj(image.file, buffer)
            image_path = str(image_path)
            logger.info(f"📸 Imagen guardada en: {image_path}")

        leads = []
        
        if filtro == 'test':
            # Support legacy test_phone if sent
            p1 = test_phone_1 or test_phone
            
            if not p1:
                return JSONResponse({"success": False, "message": "Falta al menos el primer número de prueba"})
            
            # Lead 1
            leads.append({
                "nombre": test_name_1 or "Negocio Prueba 1",
                "telefono": p1,
                "whatsapp": p1,
                "socials": {"instagram": test_insta_1} if test_insta_1 else {}
            })
            
            # Lead 2
            if test_phone_2:
                leads.append({
                    "nombre": test_name_2 or "Negocio Prueba 2",
                    "telefono": test_phone_2,
                    "whatsapp": test_phone_2,
                    "socials": {"instagram": test_insta_2} if test_insta_2 else {}
                })
                
            logger.info(f"🧪 Modo Prueba: {len(leads)} leads generados manuales.")
            
        else:
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            # Build Query based on filter — excluir leads ya enviados
            query = "SELECT * FROM leads WHERE (whatsapp IS NOT NULL OR telefono IS NOT NULL) AND (marketing_enviado = 0 OR marketing_enviado IS NULL)"
            params = []
            
            if filtro == "pendientes":
                query += " AND estado = 'pendiente'"
                
            cursor.execute(query, params)
            leads_raw = cursor.fetchall()
            conn.close()
            
            for row in leads_raw:
                d = dict(row)
                if d['socials']:
                    try: d['socials'] = json.loads(d['socials'])
                    except: d['socials'] = {}
                leads.append(d)
            
            # Selección aleatoria si max_envios fue especificado
            if max_envios and max_envios > 0 and len(leads) > max_envios:
                leads = random.sample(leads, max_envios)
                logger.info(f"🎲 Seleccionados {max_envios} leads al azar de {len(leads) + max_envios} disponibles")

        if not leads:
            return JSONResponse({"success": False, "message": "No hay leads encontrados para enviar."})

        # Run background task
        bot = MarketingBot()
        background_tasks.add_task(bot.enviar_campana, plataforma, leads, message, image_path, add_greeting, str(DB_PATH))

        return JSONResponse({
            "success": True, 
            "message": f"🚀 Campaña iniciada para {len(leads)} leads.\n\nSe abrirá Chrome. POR FAVOR NO LO CIERRES."
        })

    except Exception as e:
        logger.error(f"❌ Error Marketing: {e}")
        return JSONResponse({"success": False, "message": str(e)}, status_code=500)

def run():
    """Ejecutar aplicación con protección de cierre"""
    try:
        print(f"📄 Log file: {BASE_DIR / 'app.log'}")
        # Desactivamos reload=True porque los cambios en selenium_data (Chrome profiles)
        # disparan reinicios que cortan la ejecución del bot y ponen la pantalla en negro.
        uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)
    except Exception as e:
        print(f"\n❌ ERROR CRÍTICO EN LA PLATAFORMA: {e}")
        input("\nPresiona ENTER para cerrar esta ventana...")

if __name__ == "__main__":
    run()
