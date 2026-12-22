# Datos de Cuándo llega

Este repo prepara los datos oficiales de Red (paraderos, colores, trazados y horarios) en archivos livianos por zona, para que el widget baje solo la zona donde estás.

## Cómo dejarlo andando

1. En GitHub crea un repositorio público llamado `cuando-llega-data`.
2. Sube `build.py` y `README.md`.
3. Crea el archivo `.github/workflows/actualizar.yml` con el contenido del que viene en este zip. En GitHub se hace con Add file, Create new file, escribiendo esa ruta completa en el nombre.
4. En la pestaña Actions elige "Actualizar datos de Red" y toca Run workflow. En uno o dos minutos aparece la carpeta `data` con todo generado.
5. En Settings, Actions, General, Workflow permissions, deja marcado "Read and write permissions" por si el paso anterior falla al guardar.
6. En el script del widget cambia `USUARIO` por tu usuario de GitHub.

Después se actualiza solo cada lunes, y si Red no publicó nada nuevo no cambia nada.

## Qué genera

| Archivo | Contenido |
| --- | --- |
| `data/meta.json` | versión del GTFS y fechas de vigencia |
| `data/index.json` | en qué zona está cada paradero |
| `data/routes.json` | color, nombre y frecuencias de cada recorrido |
| `data/zones/*.json` | paraderos de la zona, qué micros paran y los trazados cercanos |

Cada zona pesa unos 36 KB en promedio y 145 KB la más grande.

## Probarlo en el computador

```
python build.py GTFS.zip data
```

El GTFS se baja desde la página de DTPM, en https://www.dtpm.cl/index.php/noticias/gtfs-vigente

## Calles

`calles/` tiene las calles de Santiago cortadas en celdas hexagonales con `calles.py`. Se renuevan solas cada mes.

Datos de calles © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright), licencia ODbL. El archivo base viene de [BBBike](https://download.bbbike.org/osm/).
