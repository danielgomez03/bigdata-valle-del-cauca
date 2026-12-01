"""
Descarga puntual (no ETL) de las capas WFS de rutas MIO, estaciones MIO y
ciclorutas del geoserver IDESC -- todas chicas (89-460 features), una sola
peticion por capa, sin paginado.

No se usa en el pipeline de carga (scripts/31_...); solo deja los GeoJSON
crudos en datos_raw/idesc_movilidad_mio/.
"""
from bigdata_common import ROOT  # noqa: E402
import json
import urllib.parse
import urllib.request

BASE = "https://ws-idesc.cali.gov.co/geoserver/wfs"
CAPAS = {
    "sitm_estaciones": "metrocali:sitm_estaciones",
    "sitm_rutas_troncales": "metrocali:sitm_rutas_troncales",
    "sitm_rutas_pretroncales": "metrocali:sitm_rutas_pretroncales",
    "sitm_rutas_expresas": "metrocali:sitm_rutas_expresas",
    "sitm_rutas_alimentadoras": "metrocali:sitm_rutas_alimentadoras",
    "mt_tt_red_cicloinfraestructura": "movilidad:mt_tt_red_cicloinfraestructura",
}
OUT_DIR = str(ROOT / "datos_raw/idesc_movilidad_mio")


def main():
    for nombre_archivo, type_name in CAPAS.items():
        params = {
            "service": "WFS", "version": "2.0.0", "request": "GetFeature",
            "typeName": type_name, "outputFormat": "application/json",
        }
        url = BASE + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": "bigdata-valle-etl/1.0"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        n = len(data.get("features", []))
        out_path = f"{OUT_DIR}\\{nombre_archivo}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        print(f"{type_name}: {n} features -> {out_path}")


if __name__ == "__main__":
    main()
