import os
import re
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import psycopg


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:Dani20056@localhost:5432/triple_diario_helen",
)

PALABRAS_PROHIBIDAS = ["tonto", "idiota", "estupido", "estúpido", "inutil", "inútil"]

app = FastAPI(title="API Triple Diario - Colegio Helen Lee Lassen")

# Configuración de CORS para permitir conexiones desde Lovable y desarrollo local
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Puedes restringir a los dominios exactos de Lovable cuando quieras
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class PublicacionInput(BaseModel):
    id_autor_usuario: int
    id_curso: int | None = None
    titulo: str
    contenido: str


def sanear_texto(texto: str) -> tuple[str, int]:
    censuradas = 0
    resultado = texto
    for palabra in PALABRAS_PROHIBIDAS:
        patron = re.compile(rf"\b{re.escape(palabra)}\b", re.IGNORECASE)
        matches = patron.findall(resultado)
        if matches:
            censuradas += len(matches)
            resultado = patron.sub("[término censurado]", resultado)
    return resultado, censuradas


def get_conn():
    return psycopg.connect(DATABASE_URL)


@app.get("/health")
def health():
    return {"estado": "ok", "establecimiento": "Colegio Helen Lee Lassen (RBD 2099-0)"}


@app.get("/diario-publico")
def listar_diario_publico():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id_publicacion, titulo, contenido_saneado, estado::text, creado_en
                FROM diario_publico_comunitario
                ORDER BY creado_en DESC
                LIMIT 20;
            """)
            filas = cur.fetchall()
    return [
        {
            "id": f[0],
            "titulo": f[1],
            "contenido": f[2],
            "estado": f[3],
            "creado_en": str(f[4]),
        }
        for f in filas
    ]


@app.post("/diario-publico")
def crear_publicacion(item: PublicacionInput):
    texto_limpio, total_censuradas = sanear_texto(item.contenido)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO diario_publico_comunitario
                    (id_autor_usuario, id_curso, titulo, contenido_saneado, estado)
                VALUES (%s, %s, %s, %s, 'publicada')
                RETURNING id_publicacion, estado::text;
                """,
                (item.id_autor_usuario, item.id_curso, item.titulo, texto_limpio),
            )
            nueva = cur.fetchone()
            conn.commit()
    if not nueva:
        raise HTTPException(status_code=500, detail="No se pudo guardar la publicación")
    return {
        "id_publicacion": nueva[0],
        "estado": nueva[1],
        "texto_guardado": texto_limpio,
        "palabras_censuradas": total_censuradas,
    }


@app.get("/diagnostico-errores")
def ver_errores():
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT codigo_error, severidad, tabla_afectada, id_registro, descripcion_error
                FROM vw_diagnostico_y_correccion_errores
                ORDER BY severidad, codigo_error;
            """)
            filas = cur.fetchall()
    return [
        {
            "codigo_error": f[0],
            "severidad": f[1],
            "tabla": f[2],
            "id_registro": f[3],
            "descripcion": f[4],
        }
        for f in filas
    ]
