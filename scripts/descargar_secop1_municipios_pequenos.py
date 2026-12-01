"""
Descarga puntual (no ETL) de SECOP I para El Cairo, Riofrio y Ulloa (los 3
municipios del Valle que, segun el diagnostico de la Memoria Maestra v20,
nunca migraron su contratacion a SECOP II). Dataset "SECOP I - Procesos de
Compra Publica" (Socrata f789-7hwg, Agencia Nacional de Contratacion
Publica), 79 columnas -- mucho mas detallado que SECOP II en algunos
aspectos (identificacion de contratista, fechas de ejecucion, valores con
adiciones).

No existe un filtro limpio por departamento+municipio a nivel de
$where indexado (el campo municipio no esta claramente indexado y una
consulta $where con LIKE sobre el dataset completo da timeout, verificado
en esta sesion) -- se usa busqueda de texto completo ($q, indexada y
rapida) por el nombre de cada alcaldia, y se filtra estrictamente por
nombre_entidad normalizado en el script de carga (56_...) para descartar
falsos positivos de texto (verificado: la busqueda de "Riofrio" tambien
trae contratos de Buenaventura que mencionan Riofrio en el objeto).

No se usa en el pipeline de carga (scripts/58_...); solo deja los JSON
crudos en datos_raw/secop_i_municipios_pequenos/.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import time
import urllib.parse
import urllib.request

BASE = "https://www.datos.gov.co/resource/f789-7hwg.json"
OUT_DIR = str(ROOT / "datos_raw/secop_i_municipios_pequenos")

MUNICIPIOS = [
    ("El_Cairo", "Alcaldia El Cairo Valle del Cauca"),
    ("Riofrio", "Alcaldia Riofrio Valle del Cauca"),
    ("Ulloa", "Alcaldia Ulloa Valle del Cauca"),
]
LIMIT = 500  # ya verificado: los 3 municipios tienen <= 224 filas cada uno en la busqueda de texto


def pedir(query):
    params = {"$q": query, "$limit": LIMIT}
    url = BASE + "?" + urllib.parse.urlencode(params)
    for intento in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"    reintento {intento + 1}/5: {e}")
            time.sleep(10)
    raise RuntimeError(f"fallo de descarga para query={query!r}")


def main():
    import os
    os.makedirs(OUT_DIR, exist_ok=True)
    for slug, query in MUNICIPIOS:
        print(f"--- {slug} ---")
        data = pedir(query)
        out_path = f"{OUT_DIR}\\raw_{slug}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        print(f"  {len(data)} filas (sin filtrar aun) -> {out_path}")


if __name__ == "__main__":
    main()
