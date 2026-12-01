"""
Descarga puntual (no ETL) de los resultados de Congreso 2018 (Senado y
Camara) para el Valle del Cauca, desde los datasets Socrata de la
Registraduria en datos.gov.co — hallazgo de la sesion v19: el mesa-a-mesa
de Congreso 2018 SI esta publicado como dato abierto (la Memoria v18
suponia que habia que automatizar la plataforma interactiva de
estadisticaselectorales).

Estructura (identica en ambos datasets): ncircunscripcion, ndepto, nmpio,
zz, pp, npuesto, mesa, partido, candidato, votos — todo NOMBRES, no codigos
(el municipio se cruza por nombre contra divipole_municipio: verificado
42/42 match exacto antes de descargar). zz viene SIN cero a la izquierda
("1"), pp con 2 digitos ("01") — normalizar al cargar. Votos especiales
identificados por el nombre del candidato (VOTOS EN BLANCO / VOTOS NULOS /
VOTOS NO MARCADOS), no por codigo.

No se usa en el pipeline de carga (scripts/45_...); solo deja los JSON
crudos en datos_raw/registraduria/resultados_electorales/2018_congreso/.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import time
import urllib.parse
import urllib.request

BASE = "https://www.datos.gov.co/resource"
OUT_DIR = (
    str(ROOT / "datos_raw/registraduria/resultados_electorales/2018_congreso")
)

DATASETS = [
    {"nombre": "senado_2018", "id": "75f2-fe2s"},
    {"nombre": "camara_2018", "id": "vkjr-c6fe"},
]
LIMIT = 50_000


def pedir_pagina(dataset_id, offset):
    params = {"$where": "ndepto='VALLE'", "$limit": LIMIT, "$offset": offset,
              "$order": ":id"}
    url = f"{BASE}/{dataset_id}.json?" + urllib.parse.urlencode(params)
    for intento in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"    reintento {intento + 1}/5 en offset={offset}: {e}")
            time.sleep(8)
    raise RuntimeError(f"fallo definitivo offset={offset}")


def main():
    import os
    os.makedirs(OUT_DIR, exist_ok=True)
    for ds in DATASETS:
        print(f"--- {ds['nombre']} ({ds['id']}) ---")
        offset = 0
        todas = []
        while True:
            data = pedir_pagina(ds["id"], offset)
            if not data:
                break
            todas.extend(data)
            print(f"  offset={offset} -> {len(data)} (acumulado {len(todas)})")
            if len(data) < LIMIT:
                break
            offset += LIMIT

        out_path = f"{OUT_DIR}\\{ds['nombre']}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(todas, f, ensure_ascii=False)
        print(f"  Total: {len(todas)} -> {out_path}\n")


if __name__ == "__main__":
    main()
