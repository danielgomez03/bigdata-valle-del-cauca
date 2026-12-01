"""
Descarga puntual (no ETL) de los 3 datasets de "Hurto por Modalidades" de la
Policia Nacional (SIEDCO) en datos.gov.co, filtrados a Valle del Cauca, para
cerrar el ultimo hueco de la base de seguridad que dejaba la Memoria Maestra
v18: hurto a comercio, residencias y vehiculos (el documento fundacional pide
"Hurtos: a personas, comercio, residencias y vehiculos" y solo se habia
cargado hurto a personas).

Los 3 datasets comparten el Formato B ya conocido (ver
descargar_seguridad_policia_nacional.py): departamento, municipio,
codigo_dane (8 digitos = DANE de 5 + 3 ceros), armas_medios, fecha_hecho
(DD/MM/YYYY), genero, grupo_etario, cantidad — mas una columna nueva
tipo_de_hurto que distingue la modalidad dentro de cada dataset:
  9vha-vh9n: HURTO AUTOMOTORES / HURTO MOTOCICLETAS
  6sqw-8cg5: HURTO ENTIDADES COMERCIALES / HURTO RESIDENCIAS
  d4fr-sbn2: HURTO ABIGEATO / HURTO ENTIDADES FINANCIERAS / HURTO PIRATERIA TERRESTRE

El filtro de departamento es 'VALLE' en los 3 (verificado con
$select=departamento&$group antes de descargar, igual que las fuentes B
anteriores).

No se usa en el pipeline de carga (scripts/40_...); solo deja los JSON crudos
en datos_raw/policia_nacional_siedco/.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import time
import urllib.parse
import urllib.request

BASE = "https://www.datos.gov.co/resource"
OUT_DIR = str(ROOT / "datos_raw/policia_nacional_siedco")

DATASETS = [
    {"nombre": "hurto_automotores_motos", "id": "9vha-vh9n"},
    {"nombre": "hurto_comercio_residencias", "id": "6sqw-8cg5"},
    {"nombre": "hurto_abigeato_bancos_pirateria", "id": "d4fr-sbn2"},
]
LIMIT = 50_000


def pedir_pagina(dataset_id, offset):
    params = {
        "$where": "departamento='VALLE'",
        "$limit": LIMIT,
        "$offset": offset,
    }
    url = f"{BASE}/{dataset_id}.json?" + urllib.parse.urlencode(params)
    for intento in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"    reintento {intento + 1}/5 en offset={offset}: {e}")
            time.sleep(5)
    raise RuntimeError(f"fallo definitivo offset={offset}")


def main():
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
