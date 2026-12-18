# SULAYR · Sierra Nevada en directo

Web informativa de SULAYR sobre Sierra Nevada: relieve 3D con la luz real de cada hora, veredicto «¿subo hoy?», comparador de fuentes, estado de la A-395 y hora dorada.

- `site/` es la web estática (Three.js, sin dependencias de compilación).
- `scripts/actualizar_datos.py` genera `site/data/datos.json` con:
  - AEMET OpenData, predicción de montaña de Sierra Nevada (zona nev1). © AEMET.
  - MET Norway Locationforecast para Pradollano, Borreguiles y Veleta (CC BY 4.0).
  - DGT, Punto de Acceso Nacional DATEX II, incidencias de los accesos (CC BY).
- `.github/workflows/publicar.yml` ejecuta el script cada 30 minutos y publica en GitHub Pages.

Relieve: MDT05 y MDT25 del IGN (CC BY 4.0, © Instituto Geográfico Nacional).

Hace falta el secreto `AEMET_API_KEY` en Settings → Secrets and variables → Actions.
