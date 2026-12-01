"""
Descarga puntual (no ETL) de SECOP II - Contratos Electronicos filtrado a
Valle del Cauca, via API Socrata de datos.gov.co (dataset jbjy-vk9h).

No se usa en el pipeline de carga (scripts/29_...); solo deja el CSV crudo en
datos_raw/secop_ii/ para que el script de carga sea reproducible a partir de
un archivo local, igual que el resto del proyecto (no se llama a la API en
tiempo de carga).

562.439 filas confirmadas con $select=count(*)&departamento=Valle del Cauca
el 2026-07-14. Paginado con $limit/$offset + $order=id_contrato (orden
estable, sin duplicados/huecos mientras no haya escrituras concurrentes en
la fuente durante la descarga).
"""
from bigdata_common import ROOT  # noqa: E402
import csv
import json
import time
import urllib.parse
import urllib.request

BASE = "https://www.datos.gov.co/resource/jbjy-vk9h.json"
FIELDS = [
    "nombre_entidad", "nit_entidad", "departamento", "ciudad", "orden", "sector",
    "id_contrato", "referencia_del_contrato", "estado_contrato",
    "descripcion_del_proceso", "objeto_del_contrato", "tipo_de_contrato",
    "modalidad_de_contratacion", "fecha_de_firma", "fecha_de_inicio_del_contrato",
    "fecha_de_fin_del_contrato", "tipodocproveedor", "documento_proveedor",
    "proveedor_adjudicado", "es_grupo", "valor_del_contrato", "urlproceso",
]
OUT = (
    str(ROOT / "datos_raw/secop_ii/secop_ii_valle_del_cauca.csv")
)
LIMIT = 50_000


def pedir_pagina(offset):
    params = {
        "$select": ",".join(FIELDS),
        "$where": "departamento='Valle del Cauca'",
        "$order": "id_contrato",
        "$limit": LIMIT,
        "$offset": offset,
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    for intento in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"  reintento {intento + 1}/5 en offset={offset}: {e}")
            time.sleep(5)
    raise RuntimeError(f"fallo definitivo descargando offset={offset}")


def main():
    offset = 0
    total = 0
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        while True:
            data = pedir_pagina(offset)
            if not data:
                break
            for row in data:
                url_val = row.get("urlproceso")
                if isinstance(url_val, dict):
                    row["urlproceso"] = url_val.get("url", "")
                writer.writerow({k: row.get(k, "") for k in FIELDS})
            total += len(data)
            print(f"  offset={offset} -> {len(data)} filas (acumulado {total})")
            offset += LIMIT

    print(f"\nTotal descargado: {total}")
    print(f"Guardado en: {OUT}")


if __name__ == "__main__":
    main()
