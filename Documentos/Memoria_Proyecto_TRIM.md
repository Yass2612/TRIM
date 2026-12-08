# Proyecto TRIM

## Memoria técnica e informe de desarrollo

**Proyecto:** TRIM  
**Tipo:** Aplicación de vídeo interactiva con captura en tiempo real, segmentación humana y efectos visuales combinables  
**Repositorio:** Yass2612/TRIM  
**Período registrado en Git:** 10 de noviembre al 8 de diciembre de 2026  
**Última actualización de la memoria:** 8 de diciembre de 2026

---

## Índice

1. Resumen ejecutivo
2. Objetivo y alcance
3. Tecnologías utilizadas
4. Arquitectura general
5. Motor de captura y vídeo
6. Segmentación y efectos visuales
7. Mezclador y cadena de efectos
8. Interfaz gráfica
9. Evolución cronológica del proyecto
10. Organización actual del repositorio
11. Instalación y ejecución
12. Pruebas y evaluación realizada
13. Rendimiento y decisiones técnicas
14. Problemas encontrados y soluciones
15. Limitaciones actuales
16. Posibles líneas de mejora
17. Conclusiones

---

# 1. Resumen ejecutivo

TRIM es una aplicación de vídeo desarrollada en Python que obtiene imágenes de una cámara web, separa automáticamente la silueta humana del fondo mediante MediaPipe y permite transformar la señal en tiempo real con distintos efectos visuales.

El proyecto nació con dos objetivos básicos:

- obtener una captura de vídeo estable y reutilizable por otros componentes;
- aplicar una máscara de silueta sobre el vídeo para generar filtros creativos.

Durante el desarrollo se incorporaron nuevos módulos independientes para efectos como estela, neón, triplicación, inversión, mapa de calor, cómic, desfase temporal, partículas, bokeh, pixelado y aura. Después se creó un combinador que permite activar varios efectos a la vez y encadenarlos en un orden determinado.

La interfaz final utiliza Tkinter y permite seleccionar cámaras, activar efectos, cambiar parámetros, ordenar la cadena visual, iniciar o detener la cámara, guardar capturas, grabar vídeo y mostrar información de rendimiento.

El desarrollo fue organizado en tres líneas paralelas:

1. **Motor de captura:** lectura de cámara y suministro de fotogramas.
2. **Efectos:** segmentación de silueta y procesamiento visual.
3. **Interfaz:** presentación, controles, combinación y grabación.

# 2. Objetivo y alcance

El objetivo principal de TRIM fue demostrar la integración de visión artificial y procesamiento de vídeo para producir efectos basados en la silueta humana.

El alcance final incluye:

- captura de vídeo desde múltiples índices de cámara;
- resolución fija de `640 × 480`;
- segmentación humana sin una imagen previa del fondo;
- efectos independientes con salida compatible;
- combinación de varios efectos;
- ajustes visuales desde una interfaz gráfica;
- captura de imágenes;
- grabación de vídeo;
- opción de vista especular;
- cálculo aproximado de FPS y tamaño del buffer;
- ejemplos ejecutables independientes para varios filtros.

El proyecto no pretende ser una solución de producción para cualquier dispositivo o plataforma. Actualmente está orientado a ejecución local en Windows y a cámaras compatibles con OpenCV.

# 3. Tecnologías utilizadas

## Lenguajes y plataformas

- **Python**
- **Tkinter** para la interfaz gráfica
- **OpenCV** para captura, máscaras, contornos, composición y grabación
- **NumPy** para operaciones matriciales y procesamiento por fotogramas
- **MediaPipe Tasks** para segmentación de personas
- **Pillow** para convertir imágenes a formato utilizable por Tkinter

## Modelo de segmentación

El archivo `efectos/selfie_segmenter.tflite` contiene el modelo utilizado para separar al sujeto del fondo.

El modelo se carga mediante:

- `mediapipe.tasks.python.BaseOptions`
- `vision.ImageSegmenterOptions`
- `vision.RunningMode.IMAGE`
- salida de máscara categórica

## Formato interno de los fotogramas

El motor entrega imágenes OpenCV en formato BGR. La segmentación convierte temporalmente el fotograma a RGB antes de entregarlo a MediaPipe.

Los efectos producen, como contrato general, una imagen BGRA:

- canales B, G y R: imagen visual del efecto;
- canal A: transparencia o nivel de aplicación;
- el mismo ancho y alto que el fotograma original.

# 4. Arquitectura general

La arquitectura se organiza alrededor de un motor de captura, una máscara compartida y una cadena de efectos.

```text
Cámara
  │
  ▼
Motor de captura con hilo secundario
  │
  ├── fotograma actual
  ├── identificador de fotograma
  └── buffer circular de hasta 30 fotogramas
       │
       ▼
EffectPipeline / interfaz
       │
       ▼
Máscara compartida de SilhouetteTracker
       │
       ├── SilhouetteNeonEffect
       ├── SilhouetteTrailEffect
       ├── SilhouetteTripleEffect
       ├── otros efectos activos
       └── composición por orden de la cadena
             │
             ▼
Vista previa / captura / grabación
```

## Flujo de datos

1. `VideoEngineThreaded` lee continuamente la cámara desde un hilo secundario.
2. El fotograma válido se guarda en `current_frame`, se añade al buffer circular y se incrementa `frame_id`.
3. La interfaz solicita el fotograma más reciente junto con su identificador.
4. Si el identificador cambió, aplica el pipeline activo.
5. El pipeline obtiene una sola vez la máscara de la silueta y la reutiliza entre efectos encadenados.
6. Cada efecto transforma el resultado recibido y devuelve BGRA.
7. El pipeline mezcla el resultado con el fotograma anterior.
8. La interfaz convierte BGR a RGB y actualiza el widget de Tkinter.

# 5. Motor de captura y vídeo

## Primera versión: `Motor_y_Captura_v1.py`

La primera implementación fue secuencial:

- abre `cv2.VideoCapture`;
- configura `640 × 480`;
- guarda fotogramas en un `deque`;
- ofrece `update()`, `get_latest_frame()` y `get_buffer_frames()`;
- libera la cámara al finalizar;
- incluye un bucle de prueba con medición de FPS.

Esta versión comprobó la captura básica y permitió entregar los fotogramas a los efectos. Sin embargo, la lectura y el procesamiento se realizaban en el mismo hilo.

## Versión actual: `Motor_y_Captura_v2.py`

La segunda versión introdujo captura multihilo mediante `threading.Thread`.

Sus mejoras principales fueron:

- lectura continua en un hilo independiente;
- bloqueo de acceso mediante `threading.Lock`;
- identificador único de cada fotograma;
- buffer circular sincronizado;
- método de acceso seguro `get_latest_frame_with_id()`;
- opción para reducir el buffer interno de OpenCV;
- liberación controlada del hilo y de la cámara.

### Variables principales

- `cap`: objeto `cv2.VideoCapture`;
- `buffer`: historial circular de fotogramas;
- `lock`: protección contra accesos simultáneos;
- `running`: estado del hilo;
- `current_frame`: último fotograma disponible;
- `frame_id`: contador de versiones del fotograma.

### Tratamiento de errores

Cuando no puede abrirse la cámara, la clase libera el dispositivo y lanza `ValueError`.

Si pierde temporalmente una lectura, el hilo registra una advertencia y continúa. Al detenerse, establece `running` en falso, espera el cierre del hilo mediante `join()` y libera el dispositivo.

## Ejecución independiente

El archivo puede ejecutar una prueba propia desde su bloque `__main__`. Esta prueba muestra el vídeo capturado, la cantidad de FPS y el uso del buffer.

# 6. Segmentación y efectos visuales

## 6.1. Seguimiento de silueta

La clase central es `SilhouetteTracker`.

Su función es:

1. convertir el fotograma BGR a RGB;
2. crear una imagen de MediaPipe;
3. ejecutar el segmentador;
4. extraer la máscara categórica;
5. convertir la categoría humana en una máscara binaria;
6. suavizar los bordes con desenfoque gaussiano.

El suavizado evita bordes excesivamente dentados. La máscara resultante tiene valores de 0 a 255 y se puede utilizar como alfa.

## 6.2. Contrato común de los efectos

Cada efecto ofrece normalmente:

- `__init__(...)` para parámetros;
- `reset()` para reiniciar memoria y máscaras;
- `apply(frame)` para procesar un fotograma;
- `SilhouetteTracker` o el tracker compartido por el pipeline.

La salida habitual es una matriz NumPy BGRA de las mismas dimensiones que el fotograma original.

## 6.3. Efectos implementados

### Estela

**Clase:** `SilhouetteTrailEffect`  
**Archivo:** `efectos/visual_effects.py`

- recuerda máscaras y contornos anteriores;
- oscurece la silueta actual;
- mantiene opcionalmente la sombra del movimiento;
- genera una estela luminosa alrededor de las posiciones anteriores;
- conserva el fondo real.

Parámetros principales:

- longitud de la estela;
- decaimiento;
- oscuridad de la silueta;
- sombra del rastro;
- intensidad del contorno.

### Neón

**Clase:** `SilhouetteNeonEffect`  
**Archivo:** `efectos/Efecto_Neon.py`

- extrae los contornos exteriores e interiores;
- mantiene una estela por intensidad y edad;
- aplica una paleta cromática;
- calcula halos gaussianos;
- añade relleno luminoso opcional;
- permite parpadeo aleatorio de la intensidad.

Es uno de los efectos visualmente más completos. Utiliza una tabla de color precalculada y resolución reducida para calcular algunos halos.

### Triplicada

**Clase:** `SilhouetteTripleEffect`  
**Archivo:** `efectos/visual_effects_triple.py`

- crea una réplica desplazada a la izquierda;
- crea una réplica desplazada a la derecha;
- mantiene una silueta central;
- aplica persistencia temporal;
- dibuja contornos de color.

Los parámetros principales son la separación horizontal y el desvanecimiento.

### Inversión

**Clase:** `SilhouetteInvertBodyEffect`  
**Archivo:** `efectos/visual_effects_inversion_silueta.py`

Permite dos modos:

- invertir el cuerpo y conservar el fondo original;
- invertir el fondo y conservar el cuerpo original.

También dibuja un contorno sobre la zona seleccionada.

### Mapa de calor

**Clase:** `SilhouetteHeatmapEffect`  
**Archivo:** `efectos/visual_effects_heatmap.py`

- convierte la silueta en una representación térmica;
- aplica una paleta OpenCV;
- transforma el fondo en una apariencia azul oscura;
- añade un contorno blanco.

### Cómic

**Clase:** `SilhouetteComicEffect`  
**Archivo:** `efectos/visual_effects_comic.py`

- suaviza el vídeo;
- reduce el número de niveles de color;
- aplica líneas adaptativas internas;
- atenúa el fondo;
- dibuja contornos negros externos.

### Desfase temporal

**Clase:** `SilhouetteTimeDisplacementEffect`  
**Archivo:** `efectos/visual_effects_time_displacement.py`

- guarda fotogramas y máscaras en una cola;
- utiliza el fotograma más antiguo disponible;
- combina esa imagen retenida sobre el fondo actual;
- permite ajustar el retraso.

### Chispas

**Clase:** `SilhouetteParticlesEffect`  
**Archivo:** `efectos/visual_effects_particles.py`

- compara la máscara actual con la anterior;
- crea partículas en las zonas de diferencia;
- aplica velocidad horizontal, velocidad vertical y gravedad;
- limita el número máximo de partículas;
- permite seleccionar el color.

### Retrato Bokeh

**Clase:** `SilhouetteBokehEffect`  
**Archivo:** `efectos/visual_effects_bokeh.py`

- mantiene nítida la silueta;
- desenfoca el fondo;
- suaviza la máscara para evitar recortes bruscos;
- procesa el fondo a resolución reducida para mejorar el rendimiento.

### Pixelado

**Clase:** `SilhouettePixelEffect`  
**Archivo:** `efectos/visual_effects_pixel_aura.py`

- reduce y amplía el fotograma para generar mosaicos;
- puede aplicarse al cuerpo o al fondo;
- permite ajustar el tamaño de bloque.

### Aura

**Clase:** `SilhouetteEnergyAuraEffect`  
**Archivo:** `efectos/visual_effects_pixel_aura.py`

- dilata la silueta;
- desplaza y ondula el halo;
- mezcla colores interiores y exteriores;
- elimina el área ocupada por el cuerpo;
- anima el aura mediante un contador temporal.

## Tabla resumen de efectos

| Efecto | Técnica principal | Uso destacado |
|---|---|---|
| Estela | máscaras y contornos históricos | movimiento fantasmal |
| Neón | contornos, color LUT y halos | trazado luminoso |
| Triplicada | desplazamiento de máscaras | réplicas cromáticas |
| Inversión | inversión de BGR y recorte por máscara | contraste cuerpo/fondo |
| Mapa de calor | escala de grises y paletas térmicas | estética científica |
| Cómic | cuantización y líneas adaptativas | ilustración |
| Desfase temporal | historial de fotogramas | paradoja temporal |
| Chispas | diferencia entre máscaras y física simple | movimiento energizado |
| Bokeh | desenfoque selectivo | retrato |
| Pixelado | reducción y ampliación nearest-neighbor | estética 8-bits |
| Aura | dilatación y seno horizontal | energía alrededor del cuerpo |

# 7. Mezclador y cadena de efectos

El archivo `combinador_efectos.py` contiene el sistema que permite encadenar efectos.

## Registro de efectos

`EFFECT_REGISTRY` relaciona una clave corta con:

- etiqueta visible;
- módulo Python;
- clase;
- parámetros predeterminados.

Las claves incluidas son:

- `neon`
- `estela`
- `triple`
- `inversion`
- `strobe`
- `calor`
- `comic`
- `desfase`
- `particulas`
- `bokeh`
- `fondo`
- `pixel`
- `aura`

En el estado actual del repositorio no están presentes las fuentes `visual_effects_strobe.py` ni `visual_effects_virtual_bg.py`, aunque existen referencias a ellas en el registro y restos de archivos compilados. Por ello, Strobe y Fondo Virtual no deben considerarse parte validada del sistema actual hasta recuperar o implementar sus módulos.

## `EffectPipeline`

El pipeline mantiene:

- una lista de `Slot`;
- la clave de cada efecto;
- la instancia del efecto;
- la opacidad individual.

También mantiene una instancia compartida de `SilhouetteTracker`. Antes de aplicar la cadena, el pipeline procesa una vez el fotograma y guarda la máscara temporal. Cada efecto solicita después esa máscara al tracker compartido, evitando segmentar varias veces el mismo fotograma.

## Mezcla

La mezcla admite dos formatos:

- imagen BGR;
- imagen BGRA.

Si la imagen tiene canal alfa, usa esa transparencia. De lo contrario, aplica únicamente la opacidad del efecto. La composición se realiza mediante interpolación NumPy.

## Controles del combinador OpenCV

El archivo incluye una versión alternativa con ventanas OpenCV:

- teclas `1–9` y `a–d`: activar/desactivar efectos;
- `+` y `-`: cambiar opacidad del último efecto;
- `x`: vaciar cadena;
- `r`: reiniciar efectos;
- `q`: salir.

También dibuja una pequeña HUD con el nombre de la cadena, FPS y atajos disponibles.

# 8. Interfaz gráfica

La interfaz principal está en `Interfaz/interfaz_prueba.py`.

## Diseño

Se utiliza una disposición dividida:

- panel izquierdo con vista de cámara y acciones;
- panel derecho con controles;
- fondo oscuro con acento violeta;
- estilo visual coherente con Tkinter/ttk;
- panel derecho desplazable para ocupar todos los ajustes.

## Controles disponibles

### Cámara

- selector de cámaras `0–5`;
- inicio o detención;
- cambio automático al cambiar de cámara;
- información de resolución;
- indicador de estado;
- espejo horizontal opcional.

### Efectos

- activar o desactivar efectos mediante casillas;
- seleccionar un efecto para editarlo;
- ajustar opacidad individual;
- cambiar parámetros específicos;
- elegir el color de las partículas;
- elegir cuerpo o fondo en Inversión y Pixelado.

### Orden

La lista de cadena permite:

- seleccionar el efecto activo;
- subirlo;
- bajarlo;
- vaciar toda la cadena.

### Captura y vídeo

La interfaz incluye:

- captura de fotograma en JPEG o PNG;
- grabación MP4;
- indicador visual de grabación;
- repetición de fotogramas a `30 FPS` de referencia;
- muestra del buffer disponible.

## Actualización de vista previa

La vista previa usa `root.after()` e intenta procesar únicamente cuando el `frame_id` cambia. Así evita reutilizar el mismo fotograma varias veces.

La conversión final se realiza directamente de BGR a RGB y se crea una `PhotoImage`, reemplazando una implementación anterior basada en archivos temporales o PNG/Base64.

## Gestión de errores

Si no puede abrirse la cámara, se muestra el error en el estado. Si falla un efecto individual en el bucle de actualización, la interfaz utiliza el fotograma original. La carga y activación de efectos desde el combinador también muestran mensajes si un módulo no puede importarse.

# 9. Evolución cronológica del proyecto

El historial registrado muestra una evolución progresiva y paralela.

## 10 de noviembre de 2026

- primer commit del motor de captura;
- creación de una segunda versión y una interfaz de prueba;
- primer filtro de silueta;
- incorporación del modelo y actualización de MediaPipe Tasks;
- mejoras en el filtrado de ruido;
- conexión de la interfaz con el tracker;
- integración del efecto neón;
- primeras pruebas de mezcla de efectos.

Durante esta fase se estableció la comunicación básica:

```text
cámara → fotogramas → silueta → efecto → interfaz
```

## 12 de noviembre de 2026

- revisión de los filtros;
- ajustes y correcciones visuales.

## 19 de noviembre de 2026

- incorporación de nuevos filtros;
- creación del primer mezclador;
- revisión de la interfaz;
- aparición de la segunda versión corregida de la interfaz.

Esta fecha marca la transición desde efectos independientes hacia una aplicación con encadenamiento.

## 26 de noviembre de 2026

- mejora del efecto estela;
- incorporación de chispas o partículas;
- modificaciones de interfaz;
- mejoras de cámaras;
- trabajo sobre grabación;
- registro de problemas de rendimiento en una cámara rápida.

## 7 de diciembre de 2026

- revisión casi final;
- reorganización de archivos;
- consolidación de módulos;
- refinamiento de interfaz;
- revisión del proyecto completo.

## 8 de diciembre de 2026

- optimización de la interfaz;
- eliminación de costosas operaciones intermedias de renderizado;
- consolidación del estado final.

# 10. Organización actual del repositorio

```text
TRIM/
├── combinador_efectos.py
├── Documentos/
│   └── Memoria_Proyecto_TRIM.md
├── Interfaz/
│   └── interfaz_prueba.py
├── Motor_Y_Captura/
│   ├── Motor_y_Captura_v1.py
│   └── Motor_y_Captura_v2.py
└── efectos/
    ├── selfie_segmenter.tflite
    ├── silhouette_tracker.py
    ├── Efecto_Neon.py
    ├── visual_effects.py
    ├── visual_effects_bokeh.py
    ├── visual_effects_comic.py
    ├── visual_effects_heatmap.py
    ├── visual_effects_inversion_silueta.py
    ├── visual_effects_particles.py
    ├── visual_effects_pixel_aura.py
    ├── visual_effects_time_displacement.py
    └── visual_effects_triple.py
```

También existen directorios `__pycache__` generados automáticamente por Python. Conviene excluírlos del control de código o limpiarlos antes de distribuir el proyecto.

# 11. Instalación y ejecución

## Dependencias necesarias

El proyecto utiliza como mínimo:

```text
opencv-python
numpy
mediapipe
Pillow
```

Tkinter se distribuye habitualmente con Python en Windows, aunque puede requerir componentes adicionales según la instalación.

## Instalación sugerida

Desde la raíz del proyecto:

```powershell
python -m pip install opencv-python numpy mediapipe Pillow
```

## Interfaz principal

```powershell
python .\Interfaz\interfaz_prueba.py
```

## Prueba del motor

```powershell
python .\Motor_Y_Captura\Motor_y_Captura_v2.py
```

## Combinador OpenCV

Con una cadena inicial:

```powershell
python .\combinador_efectos.py estela neon triple
```

Seleccionando otra cámara:

```powershell
python .\combinador_efectos.py estela neon --camera 1
```

## Prueba individual de un efecto

Algunos módulos incluyen su propio bloque `__main__`. Por ejemplo:

```powershell
python .\efectos\Efecto_Neon.py
python .\efectos\visual_effects_particles.py
python .\efectos\visual_effects_heatmap.py
```

# 12. Pruebas y evaluación realizada

El repositorio no contiene una suite automatizada de pruebas unitarias ni archivos de integración. La validación realizada ha sido principalmente manual, ejecutando ventanas OpenCV y la interfaz Tkinter.

Las pruebas principales fueron:

- apertura y cierre de la cámara;
- acceso a varias cámaras;
- cálculo de FPS;
- gestión del buffer;
- carga del modelo TFLite;
- segmentación de silueta;
- selección y combinación de efectos;
- cambio de opacidad;
- modificación de parámetros;
- cambio de orden de efectos;
- activación y desactivación dinámica;
- captura de imagen;
- grabación MP4;
- modo espejo;
- reinicio y limpieza de la cadena.

## Criterios visuales utilizados

- estabilidad de la máscara;
- ausencia de saltos importantes;
- reconocimiento de contorno;
- continuidad de estelas;
- respuesta de los controles;
- coherencia de colores;
- ausencia de pérdidas críticas al cambiar cámara;
- uso razonable de FPS y memoria.

# 13. Rendimiento y decisiones técnicas

## Resolución fija

Se utiliza `640 × 480` como compromiso entre calidad y coste de procesamiento.

## Hilo de captura

La separación de captura y procesamiento reduce la dependencia entre la cámara y la interfaz.

El hilo espera `0.005` segundos entre lecturas. Esto evita saturar completamente el procesador, aunque puede limitar ligeramente la frecuencia máxima de captura.

## Identificador de fotograma

`frame_id` permite procesar una sola vez cada imagen nueva. Sin este control, la interfaz podría aplicar varias veces el mismo fotograma.

## Máscara compartida

Cuando hay varios efectos en cadena, el motor compartido evita que el modelo se ejecute una vez por efecto. Solo el primer efecto inicia el procesamiento de máscara y los demás reutilizan la misma máscara durante ese fotograma.

## Renderizado de Tkinter

La versión actual utiliza:

```python
cv2.cvtColor(processed, cv2.COLOR_BGR2RGB)
Image.fromarray(rgb)
ImageTk.PhotoImage(...)
```

Esto evita crear imágenes intermedias en disco o convertir matrices completas a Base64.

## Operaciones optimizadas

Se han utilizado varias técnicas:

- procesamiento reducido para halo y bokeh;
- LUT para el neón;
- buffers con tamaño máximo fijo;
- interpolación NumPy;
- actualización solo ante cambios de fotograma;
- composición directa con alfa;
- reutilización de memoria en estelas.

# 14. Problemas encontrados y soluciones

## Problemas de integración de MediaPipe

En versiones antiguas o API Legacy, el objeto utilizado para la segmentación cambió. Se migró a `mediapipe.tasks` y se añadió carga explícita desde `selfie_segmenter.tflite`.

## Ruido en la máscara

Las primeras máscaras podían contener contornos irregulares. Se añadió suavizado gaussiano y filtrado visual posterior en los efectos.

## Rendimiento de cámaras rápidas

El buffer interno de OpenCV puede almacenar fotogramas antiguos y introducir latencia. Se configuró `CAP_PROP_BUFFERSIZE = 1`.

## Pérdida de la sincronización entre efectos

Cada efecto podía instanciar su propio tracker y ejecutar MediaPipe varias veces. Se creó `SharedSilhouetteTracker` dentro del pipeline para compartir una máscara por fotograma.

## Mezcla inconsistente

Los efectos devolvían distintas representaciones. Se normalizó el contrato como matriz BGRA, aunque algunos efectos históricos mantienen alfa fijo o especial.

## Ejecución independiente

Al reorganizar las carpetas, algunas importaciones podían apuntar a módulos anteriores en la raíz. Se añadió al inicio de la interfaz la ruta del proyecto y se corrigieron las importaciones hacia `Motor_Y_Captura.Motor_y_Captura_v2`.

## Cambios de cámara

La interfaz detiene la instancia anterior antes de crear otra para evitar que dos accesos compitan por el dispositivo.

# 15. Limitaciones actuales

- no existe un archivo de dependencias como `requirements.txt`;
- no existe una suite automatizada;
- no hay empaquetado como ejecutable;
- no hay soporte confirmado para sistemas distintos de Windows;
- el tamaño de la ventana y el panel están ajustados a una resolución de escritorio concreta;
- la grabación mantiene `30 FPS` como objetivo aunque la cámara real pueda operar a otra frecuencia;
- el cambio de cámara admite índices `0–5`, pero no un listado dinámico real de dispositivos;
- algunos efectos pueden consumir mucha CPU si se combinan;
- Strobe y Fondo Virtual aparecen en el registro del mezclador, pero sus archivos fuente no están presentes;
- la variable `confidence` existe en `SilhouetteTracker`, pero no se utiliza al configurar `ImageSegmenterOptions`;
- existen archivos compilados `__pycache__` dentro del repositorio;
- el modelo TFLite debe permanecer junto a `silhouette_tracker.py`.

# 16. Posibles líneas de mejora

## Ingeniería

- añadir `requirements.txt` o `pyproject.toml`;
- eliminar directorios `__pycache__`;
- crear un archivo `.gitignore`;
- separar todavía más la lógica de captura, procesamiento e interfaz;
- añadir pruebas unitarias para máscaras, mezcla y reinicios;
- incorporar pruebas de cámara simulada;
- definir un protocolo formal mediante clases o `typing.Protocol`;
- gestionar las opciones de grabación mediante `Codec` adaptable al sistema.

## Funcionalidad

- recuperar o eliminar las entradas Strobe y Fondo Virtual;
- listar nombres reales de cámaras;
- permitir cambiar resolución;
- añadir configuración persistente;
- guardar la cadena activa y sus parámetros;
- permitir cargar y guardar presets;
- añadir exportación de vídeo con duración real;
- añadir comparación original/procesado;
- introducir selección de modelo de segmentación;

## Interfaz

- añadir vista previa reducida de cada efecto;
- mejorar el diseño adaptable a distintas resoluciones;
- mostrar FPS reales por cámara;
- mostrar avisos cuando la segmentación esté lenta;
- permitir arrastrar efectos dentro de la cadena;
- separar ajustes avanzados;
- añadir atajos de teclado.

## Rendimiento

- reutilizar buferes NumPy;
- limitar la frecuencia de segmentación;
- ejecutar el pipeline de forma asincrónica;
- medir coste individual de cada efecto;
- adaptar resolución automáticamente;
- usar GPU o modelos optimizados si están disponibles.

# 17. Conclusiones

El proyecto TRIM ha evolucionado desde una prueba simple de captura hasta una aplicación modular donde conviven captura multihilo, segmentación humana, efectos visuales y una interfaz gráfica.

Los tres pilares del sistema han sido desarrollados de forma coherente:

- el motor asegura una fuente estable de fotogramas;
- el módulo de efectos transforma la silueta mediante máscaras y memoria temporal;
- la interfaz permite controlar el resultado sin modificar el código.

El combinador constituye el punto de integración más importante. Permite reutilizar el mismo tracker, procesar varios efectos con una única máscara y componerlos mediante opacidad y orden.

Entre los principales logros se encuentran:

- migración a MediaPipe Tasks;
- captura multihilo;
- sistema de buffer;
- efectos independientes;
- segmentación compartida;
- encadenamiento de efectos;
- ajustes visuales desde la interfaz;
- captura y grabación;
- espejo horizontal;
- optimización de vista previa.

La siguiente etapa razonable sería estabilizar las dependencias, recuperar los módulos incompletos o eliminarlos del registro, incorporar pruebas automáticas y preparar una distribución reproducible.

TRIM constituye una base funcional y ampliable para experimentación audiovisual con siluetas humanas y efectos en tiempo real.
