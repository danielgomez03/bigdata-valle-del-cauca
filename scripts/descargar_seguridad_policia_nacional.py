"""
Descarga puntual (no ETL) de 5 datasets de la Policia Nacional (SIEDCO) en
datos.gov.co, filtrados a Valle del Cauca, para llenar los huecos de la base
de seguridad que dejaba pendientes la Memoria Maestra v17 (hurtos, violencia
intrafamiliar, lesiones personales, extorsion, homicidios en accidente de
transito).

Dos formatos de columnas en la fuente (confirmado con muestras el
2026-07-15):
  Formato A (hurto_personas, lesiones_personales, extorsion): cod_depto,
    departamento, cod_muni (¡ya es el codigo DANE completo de 5 digitos, pese
    al nombre!), municipio, fecha_hecho (ISO), cantidad. lesiones ademas trae
    "sexo".
  Formato B (vif, homicidios_transito): departamento, municipio, codigo_dane
    (8 digitos = codigo DANE de 5 + 3 ceros de relleno), armas_medios,
    fecha_hecho (DD/MM/YYYY), genero, grupo_etario, cantidad.
    homicidios_transito ademas trae "descripci_n_conducta".

El filtro de departamento tambien varia por dataset: "VALLE DEL CAUCA" en
Formato A, "VALLE" en Formato B (verificado con $select=departamento&$group
antes de descargar, no es un typo).

No se usa en el pipeline de carga (scripts/34_...); solo deja los JSON crudos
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
    {"nombre": "hurto_personas", "id": "4rxi-8m8d", "campo_depto": "departamento", "valor_depto": "VALLE DEL CAUCA"},
    {"nombre": "lesiones_personales", "id": "jr6v-i33g", "campo_depto": "departamento", "valor_depto": "VALLE DEL CAUCA"},
    {"nombre": "extorsion", "id": "q2ib-t9am", "campo_depto": "departamento", "valor_depto": "VALLE DEL CAUCA"},
    {"nombre": "violencia_intrafamiliar", "id": "vuyt-mqpw", "campo_depto": "departamento", "valor_depto": "VALLE"},
    {"nombre": "homicidios_transito", "id": "ha6j-pa2r", "campo_depto": "DEPARTAMENTO", "valor_depto": "VALLE"},
]
LIMIT = 50_000


def pedir_pagina(dataset_id, campo_depto, valor_depto, offset):
    params = {
        "$where": f"{campo_depto}='{valor_depto}'",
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
            data = pedir_pagina(ds["id"], ds["campo_depto"], ds["valor_depto"], offset)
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
