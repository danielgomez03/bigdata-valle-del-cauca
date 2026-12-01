"""
Descarga puntual del subconjunto Valle del Cauca del dataset RUNT 2.0
"CRECIMIENTO DEL PARQUE AUTOMOTOR RUNT2.0" (Socrata u3vn-bdcy, Ministerio
de Transporte). Verificado en vivo antes de descargar (2026-09-03): sigue
publicado, snapshot unico julio-2026, 191.293 filas a nivel nacional.

Es un cubo pre-agregado (departamento, municipio, tipo_servicio,
clase_vehiculo, estado_vehiculo, anio_de_registro) -> cantidad, no un
registro por vehiculo -- 19.929 filas para VALLE DEL CAUCA, cabe en una
sola pagina.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import os
import urllib.parse
import urllib.request

BASE = "https://www.datos.gov.co/resource/u3vn-bdcy.json"
OUT_DIR = str(ROOT / "datos_raw/runt_parque_automotor")
OUT_FILE = f"{OUT_DIR}\\parque_automotor_valle_202607.json"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    params = {
        "$where": "nombre_departamento='VALLE DEL CAUCA'",
        "$limit": 50000,
    }
    url = BASE + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    print(f"{len(data)} filas -> {OUT_FILE}")


if __name__ == "__main__":
    main()
