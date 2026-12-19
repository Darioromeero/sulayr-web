"""SULAYR · Sierra Nevada en directo — actualiza site/data/datos.json.

Fuentes (todas con licencia que permite uso comercial citando la fuente):
- AEMET OpenData: predicción de montaña Sierra Nevada (zona nev1). © AEMET.
- MET Norway Locationforecast 2.0 (CC BY 4.0) en tres cotas.
- DGT NAP: incidencias de tráfico DATEX II v3.7 (CC BY), filtradas a los accesos a la sierra.

Uso: AEMET_API_KEY=... python scripts/actualizar_datos.py [ruta_salida]
"""
import datetime as dt
import json
import re
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

MADRID = ZoneInfo("Europe/Madrid")
UA = "sulayr-web/1.0 (+https://github.com/Darioromeero/sulayr-web)"
AEMET_KEY = os.environ.get("AEMET_API_KEY", "dummy").strip() or "dummy"
ZONAS = [
    {"id": "pradollano", "nombre": "Pradollano", "alt": 2100, "lat": 37.0956, "lon": -3.3966},
    {"id": "borreguiles", "nombre": "Borreguiles", "alt": 2700, "lat": 37.0790, "lon": -3.3820},
    {"id": "veleta", "nombre": "Veleta", "alt": 3396, "lat": 37.0563, "lon": -3.3660},
]
CARRETERAS = {"A-395", "A-4025", "GR-3200", "GR-3201", "GR-3202"}
MUNICIPIOS = {"Monachil", "Güéjar Sierra", "Cenes de la Vega", "Pinos Genil", "Dílar"}


def get(url, headers=None, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def aemet():
    base = "https://opendata.aemet.es/opendata/api/prediccion/especifica/monta%C3%B1a/pasada/area/nev1/dia/{}"
    dias = []
    for d in (0, 1, 2):
        meta = json.loads(get(base.format(d), {"api_key": AEMET_KEY}))
        raw = json.loads(get(meta["datos"]).decode("latin-1"))[0]
        dia = {"dia": d}
        for sec in raw["seccion"]:
            for a in sec["apartado"]:
                dia[a["nombre"]] = a["texto"]
            for lugar in sec["lugar"]:
                dia.setdefault("lugares", []).append(lugar)
        dias.append(dia)
    # El JSON no trae fecha. Suposición (a verificar): AEMET publica la predicción del día
    # por la mañana; antes de las 10:00 el «día 0» sigue siendo el de ayer.
    ahora = dt.datetime.now(MADRID)
    d0 = ahora.date() - dt.timedelta(days=1 if ahora.hour < 10 else 0)
    for dia in dias:
        dia["fecha"] = (d0 + dt.timedelta(days=dia["dia"])).isoformat()
    return {"fuente": "© AEMET", "dias": dias}


def metno(z):
    url = ("https://api.met.no/weatherapi/locationforecast/2.0/complete"
           f"?lat={z['lat']:.4f}&lon={z['lon']:.4f}&altitude={z['alt']}")
    d = json.loads(get(url))
    horas = []
    for ts in d["properties"]["timeseries"][:72]:
        det = ts["data"]["instant"]["details"]
        n1 = ts["data"].get("next_1_hours", {})
        horas.append({
            "t": ts["time"],
            "temp": det.get("air_temperature"),
            "viento": round(det.get("wind_speed", 0) * 3.6, 1),
            "racha": round(det["wind_speed_of_gust"] * 3.6, 1) if "wind_speed_of_gust" in det else None,
            "dir": det.get("wind_from_direction"),
            "nubes": det.get("cloud_area_fraction"),
            "niebla": det.get("fog_area_fraction"),
            "precip": n1.get("details", {}).get("precipitation_amount"),
            "simbolo": n1.get("summary", {}).get("symbol_code"),
        })
    return {"fuente": "MET Norway (CC BY 4.0)", "horas": horas}


ESTACIONES = [("5511", "Cumbre (Pradollano PN)"), ("5516D", "Radiotelescopio"),
              ("6299I", "Laguna Seca"), ("5103E", "Camarate")]


def observacion():
    """Observación real horaria de AEMET en estaciones de altura de la sierra."""
    base = "https://opendata.aemet.es/opendata/api/observacion/convencional/datos/estacion/{}"
    out = []
    for idema, nombre in ESTACIONES:
        try:
            meta = json.loads(get(base.format(idema), {"api_key": AEMET_KEY}))
            serie = json.loads(get(meta["datos"]).decode("latin-1"))
        except Exception as e:
            print("obs", idema, e)
            continue
        if not serie:
            continue
        x = serie[-1]
        kmh = lambda v: round(v * 3.6) if isinstance(v, (int, float)) else None
        congelado = not x.get("vv") and not x.get("vmax")  # anemómetro helado o sin dato
        # todo a cero a la vez (temp, viento, racha, nieve) = sensor sin dato, no 0 °C real
        if congelado and x.get("ta") == 0 and not x.get("nieve"):
            x = dict(x, ta=None)
        out.append({"id": idema, "nombre": nombre, "alt": round(x.get("alt") or 0),
                    "t": x.get("fint"), "temp": x.get("ta"), "viento": None if congelado else kmh(x.get("vv")),
                    "racha": None if congelado else kmh(x.get("vmax")), "dir": x.get("dv"), "hr": x.get("hr"),
                    "nieve": x.get("nieve"),
                    "serie": [[h.get("fint"), h.get("ta")] for h in serie[-24:]]})
    if not out:
        raise RuntimeError("sin datos de observación")
    return {"fuente": "© AEMET · observación", "estaciones": sorted(out, key=lambda e: -e["alt"])}


def dgt():
    raw = get("https://nap.dgt.es/datex2/v3/dgt/SituationPublication/datex2_v37.xml", timeout=90)
    root = ET.fromstring(raw)
    tag = lambda e: e.tag.split("}")[1]
    out = []
    for rec in root.iter():
        if tag(rec) != "situationRecord":
            continue
        d = {}
        for e in rec.iter():
            t = tag(e)
            if e.text and e.text.strip() and t not in d:
                d[t] = e.text.strip()
        if d.get("province") != "Granada":
            continue
        if d.get("roadName") not in CARRETERAS and d.get("municipality") not in MUNICIPIOS:
            continue
        out.append({k: d.get(k) for k in ("roadName", "kilometerPoint", "municipality", "causeType",
                                          "detailedCauseType", "roadMaintenanceType", "severity",
                                          "roadOrCarriagewayOrLaneManagementType", "overallStartTime",
                                          "overallEndTime", "validityStatus")})
    return {"fuente": "DGT · Punto de Acceso Nacional (CC BY)", "incidencias": out}


def cota_nieve(texto):
    """Números de la frase 'cota de nieve ...' de AEMET, en orden."""
    m = re.search(r"cota de nieve([^.]*)", texto or "", re.I)
    return [int(x) for x in re.findall(r"(\d{4})", m.group(1))] if m else []


def nieve_suelo(datos, previo):
    """Estimación de hasta dónde hay nieve en el suelo (cota inferior del manto).

    Mientras no tengamos el parte de Cetursa:
    - Solo BAJA cuando está nevando de verdad (MET Norway: precipitación con
      T <= 0,5 °C en alguna de las tres cotas en las últimas 3 h). Baja hasta la
      cota de nieve que da AEMET para hoy o, si no la da, hasta esa cota.
    - SUBE despacio si el isocero está muy por encima (~150 m/día) y algo más
      rápido si llueve por encima de la cota guardada.
    - La cota PREVISTA por AEMET nunca se aplica por adelantado.
    Se guarda entre ejecuciones a través de la versión publicada (v2)."""
    ahora = dt.datetime.now(dt.timezone.utc)
    hoy = ahora.astimezone(ZoneInfo("Europe/Madrid")).date().isoformat()
    pv = previo.get("nieve_suelo") or {}
    prev = pv.get("cota") if pv.get("v") == 2 else None
    pasado, cota_hoy, iso = [], [], None
    for d in (datos.get("aemet") or {}).get("dias", []):
        c = cota_nieve(d.get("pcp"))
        if d.get("fecha", "9") < hoy and c:
            pasado.append(min(c))
        elif d.get("fecha") == hoy:
            cota_hoy = c
            m = re.search(r"(\d{3,4})", d.get("isocero") or "")
            iso = int(m.group(1)) if m else None
    nevando, lloviendo = [], []
    for z in datos.get("zonas", []):
        for h in (z.get("metno") or {}).get("horas", []):
            t = dt.datetime.fromisoformat(h["t"].replace("Z", "+00:00"))
            if not (ahora - dt.timedelta(hours=3) <= t <= ahora + dt.timedelta(minutes=30)):
                continue
            if (h.get("precip") or 0) > 0.1 and h.get("temp") is not None:
                (nevando if h["temp"] <= 0.5 else lloviendo).append(z["alt"])
    semilla = max(min(pasado) if pasado else 0, iso - 500 if iso else 2300)
    cota = prev or semilla
    if nevando:
        nivel = min(cota_hoy) if cota_hoy else min(nevando)
        cota = min(cota, max(nivel, min(nevando) - 300))
    elif lloviendo and max(lloviendo) > cota:
        cota += 10
    elif iso and iso - 300 > cota:
        cota += 3
    cota = max(1200, min(3300, cota))
    return {"cota": cota, "v": 2, "nevando": bool(nevando),
            "fuente": "estimación SULAYR (AEMET + MET Norway)", "hoy": hoy}


def main():
    salida = sys.argv[1] if len(sys.argv) > 1 else "site/data/datos.json"
    datos = {"actualizado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
             "zonas": [dict(z) for z in ZONAS], "errores": []}
    previo = {}
    if os.environ.get("DATOS_PREVIOS"):  # última versión publicada, por si falla una fuente
        try:
            previo = json.loads(get(os.environ["DATOS_PREVIOS"]))
        except Exception:
            previo = {}
    for nombre, fn in (("aemet", aemet), ("observacion", observacion), ("dgt", dgt)):
        try:
            datos[nombre] = fn()
        except Exception as e:  # una fuente caída no tumba la web
            msg = str(e).replace(AEMET_KEY, "***") if AEMET_KEY != "dummy" else str(e)
            datos["errores"].append(f"{nombre}: {msg[:200]}")
            if previo.get(nombre):
                datos[nombre] = previo[nombre]
                datos[nombre]["copia_anterior"] = True
    for z in datos["zonas"]:
        try:
            z["metno"] = metno(z)
        except Exception as e:
            datos["errores"].append(f"metno {z['id']}: {e}")
    datos["nieve_suelo"] = nieve_suelo(datos, previo)
    os.makedirs(os.path.dirname(salida), exist_ok=True)
    with open(salida, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
    print(f"OK {salida} · errores: {datos['errores']}")


if __name__ == "__main__":
    main()
