"""
Descarga puntual (no ETL) del REPS (Registro Especial de Prestadores de
Servicios de Salud, Ministerio de Salud) filtrado a Valle del Cauca, via
Socrata en datos.gov.co (dataset c36g-9fc2). Cierra el hueco de "salud" del
documento fundacional -- hasta ahora equipamiento_social tipo Salud solo
existia para Cali (via IDESC, 4.048 filas). REPS trae sede + municipio
(codigo DANE de 5 digitos directo, sin necesidad de cruce por nombre) para
los 42 municipios.

Grano: una fila = una SEDE habilitada (codigohabilitacionsede), NO un
servicio -- se verifico antes de descargar que no hay codigohabilitacionsede
duplicado dentro del Valle (7.500 filas = 7.500 sedes distintas), asi que a
diferencia del script 22 (IPS de IDESC) NO hace falta deduplicar.

Filtro de departamento: "Valle del cauca" con mayuscula inconsistente en la
fuente -- se uso upper(departamentodededesc)='VALLE DEL CAUCA' en la
verificacion previa; aqui se filtra igual del lado del servidor.

No se usa en el pipeline de carga (scripts/50_...); solo deja el JSON crudo
en datos_raw/reps_minsalud/.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import time
import urllib.parse
import urllib.request

BASE = "https://www.datos.gov.co/resource/c36g-9fc2.json"
OUT = str(ROOT / "datos_raw/reps_minsalud/reps_valle.json")
LIMIT = 50_000


def pedir_pagina(offset):
    params = {
        "$where": "upper(departamentodededesc)='VALLE DEL CAUCA'",
        "$limit": LIMIT,
        "$offset": offset,
        "$order": ":id",
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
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
    import os
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    offset = 0
    todas = []
    while True:
        data = pedir_pagina(offset)
        if not data:
            break
        todas.extend(data)
        print(f"  offset={offset} -> {len(data)} (acumulado {len(todas)})")
        if len(data) < LIMIT:
            break
        offset += LIMIT
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(todas, f, ensure_ascii=False)
    print(f"Total: {len(todas)} -> {OUT}")


if __name__ == "__main__":
    main()
