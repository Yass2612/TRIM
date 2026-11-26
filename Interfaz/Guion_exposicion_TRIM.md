# Guion de exposición: estado global del proyecto TRIM

**Duración aproximada:** 4–5 minutos.  
**Nota:** el calendario de las próximas dos semanas es una propuesta para acordar con el equipo.

## Diapositiva 1 — Objetivo y estado del proyecto

«Buenos días. TRIM busca capturar vídeo, detectar la silueta de una persona y aplicar efectos visuales en tiempo real. El trabajo está organizado en tres bloques conectados: motor de captura, segmentación y efectos, e interfaz. Hasta ahora hemos creado esos componentes y una integración que permite usar la cámara, visualizar el resultado y seleccionar Estela o Neón. La integración funciona como prototipo; todavía tenemos que validarla de manera sistemática.»

## Diapositiva 2 — Motor de captura

«El motor se encarga de abrir la cámara y entregar imágenes al resto del programa. La versión actual, basada en OpenCV, lee fotogramas continuamente en un hilo independiente. Conserva el más reciente y ofrece un búfer circular de hasta 30 imágenes; la interfaz lo configura a 640 por 480. También se puede elegir la fuente y detener la captura liberando la cámara. El trabajo con un hilo dedicado ayuda a separar la lectura de la actualización de la interfaz, aunque la latencia y el rendimiento dependen de la cámara y del equipo.»

## Diapositiva 3 — Segmentación y efectos visuales

«Para localizar a la persona, SilhouetteTracker utiliza MediaPipe Tasks y el modelo selfie_segmenter.tflite. Convierte el fotograma a RGB, obtiene una máscara de la persona y suaviza sus bordes. Esa máscara es la base de varias propuestas: Estela acumula contornos anteriores; Neón construye un contorno con brillo y decaimiento; también desarrollamos prototipos de silueta triple e inversión del cuerpo o del fondo. La interfaz integra actualmente Estela y Neón; los otros efectos siguen siendo experimentos independientes. El reto es que la silueta se mantenga limpia y que el efecto no ralentice el vídeo.»

## Diapositiva 4 — Interfaz e integración

«La interfaz reúne el recorrido de uso: vista de cámara, selección de fuente y efecto, intensidad, espejo, captura de imágenes y grabación de vídeo. Recibe fotogramas del motor, aplica el modo elegido y muestra el resultado y algunos datos de estado y rendimiento. La captura y la grabación guardan la imagen procesada que se está mostrando. Esta integración es un avance importante, pero aún tenemos que probar de forma conjunta las dependencias, los distintos estados de cámara y los casos de error.»

## Diapositiva 5 — Objetivos alcanzados y dificultades

«Hemos alcanzado una primera versión de los tres bloques, una segmentación reutilizable y varios efectos visuales. Además, ya existe una conexión funcional entre motor, los efectos Estela y Neón, y la interfaz. Los retos principales son mantener baja la latencia, mejorar la máscara cuando cambian la iluminación o el fondo, asegurar que el modelo y las dependencias estén disponibles y verificar el funcionamiento en diferentes equipos. Aún no contamos con resultados comparables de rendimiento en todos esos escenarios; por eso la validación es una tarea pendiente.»

## Diapositiva 6 — Plan de trabajo para las dos semanas

«Durante la primera semana proponemos probar el motor con distintas cámaras, verificar la segmentación y los dos efectos integrados, y corregir los fallos de conexión que encontremos. También decidiremos si la silueta triple o la inversión se incorporan al alcance de la interfaz o permanecen como prototipos. Durante la segunda semana mediremos estabilidad y rendimiento en los equipos disponibles, revisaremos la experiencia de captura y grabación y prepararemos una demostración que el equipo pueda repetir. Al terminar, dejaremos documentados los resultados y las tareas que sigan pendientes. Muchas gracias.»

## En caso de preguntas

- Los 30 fotogramas del búfer y la resolución 640 × 480 son valores de configuración, no resultados garantizados de rendimiento.
- En la interfaz están disponibles Estela y Neón; silueta triple e inversión son pruebas independientes.
