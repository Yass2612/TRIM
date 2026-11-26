# Guion de exposición: interfaz de TRIM

**Enfoque:** explicación de la interfaz y de su funcionamiento, sin describir en detalle el desarrollo interno del motor ni de los efectos.  
**Duración aproximada:** 5–6 minutos.

## Diapositiva 1 — Presentación de la interfaz

«Buenos días. En esta parte voy a presentar la interfaz de TRIM. Su objetivo es reunir en una sola ventana las acciones necesarias para probar el procesamiento de vídeo: ver la cámara, seleccionar una fuente, cambiar entre los modos disponibles, ajustar su intensidad y guardar el resultado.

La interfaz está organizada para que la vista de vídeo tenga el espacio principal y los controles queden agrupados en un panel lateral. Además de mostrar la imagen, ofrece información sobre el estado de la cámara, el modo seleccionado y algunos datos de rendimiento. La idea es que una persona pueda probar el prototipo sin tener que interactuar directamente con las ventanas de prueba de cada efecto.»

## Diapositiva 2 — Distribución y visualización

«En la parte principal se encuentra la vista previa, donde aparece el fotograma que se está procesando. Al lado se agrupan los controles: selector de cámara, selección de modo, control de intensidad, opción de espejo y botones para capturar una imagen, iniciar una grabación o detener la cámara.

En la parte superior se muestra el nombre de la herramienta y el propósito de esta fase. Junto a la vista aparecen los fotogramas por segundo estimados y el tamaño de la imagen. En la zona de estado se indica si la cámara está conectada, detenida o si ha ocurrido algún problema. Así, la ventana combina la visualización con información que ayuda a entender qué está ocurriendo.»

## Diapositiva 3 — Flujo de uso y cámara

«Al iniciar, la interfaz intenta conectarse a la cámara seleccionada, que por defecto es la fuente cero. El selector permite elegir entre varios índices de cámara. Una vez conectada, la captura se actualiza en segundo plano y la interfaz consulta periódicamente el fotograma más reciente para refrescar la vista previa.

El botón de cámara permite detenerla y volver a iniciarla. Si se cambia la fuente, se detiene la captura actual y se intenta abrir la nueva. Cuando no se puede acceder a la cámara, se muestra el error y se ofrece volver a intentarlo. Al cerrar la ventana también se detienen los recursos de captura y, si hay una grabación activa, se finaliza antes de salir.»

## Diapositiva 4 — Modos e intensidad

«La interfaz ofrece tres modos: Original, Estela y Neón. Original muestra la señal sin aplicar uno de esos efectos. Estela y Neón se cargan cuando se seleccionan, en lugar de iniciar ambos desde el principio. Esto evita crear el efecto antes de que haga falta y permite informar al usuario si falta una dependencia o el modelo necesario.

Al seleccionar Estela o Neón se activa el control de intensidad. Ese valor regula cuánto se mezcla el resultado del efecto con el fotograma original: con una intensidad baja se conserva más la imagen de cámara y, al aumentarla, el efecto se hace más visible. Al volver al modo Original, el control queda deshabilitado. La interfaz también reinicia el historial de los efectos al cambiar de modo, para que no se arrastre una estela del efecto anterior.»

## Diapositiva 5 — Espejo, fotos y grabación

«La opción de espejo invierte horizontalmente la imagen procesada, algo útil para que la vista se comporte como un espejo. El botón de guardar foto abre un diálogo para elegir dónde guardar la imagen en formato JPEG o PNG. Si aún no hay un fotograma disponible, la interfaz avisa y espera a que llegue la señal.

La grabación permite elegir la ruta de un archivo MP4. Mientras está activa, los fotogramas procesados que se muestran en la vista previa se escriben en el vídeo. El estado cambia para indicar que se está grabando y el mismo botón permite detenerla y cerrar correctamente el archivo. Si no se puede crear el vídeo o ocurre un error al escribir, se informa al usuario.»

## Diapositiva 6 — Estado actual y mejoras posibles

«La interfaz ya reúne en un único flujo la conexión con la cámara, la vista previa, la selección de los modos integrados, el ajuste de intensidad, el espejo y las opciones de captura y grabación. También muestra el estado de conexión, una estimación de FPS, la resolución y el llenado del búfer. Esto facilita hacer demostraciones y probar las funciones sin cambiar de herramienta.

Como mejoras, sería útil detectar y mostrar los nombres reales de las cámaras en vez de presentar solo índices, y permitir configurar la resolución. También convendría añadir mensajes de ayuda más claros, recordar la última configuración y mejorar la gestión de errores de desconexión durante el uso. Por último, podemos revisar la grabación para que su velocidad refleje mejor la frecuencia real de los fotogramas y validar el comportamiento con diferentes dispositivos.

La siguiente etapa sería priorizar estas mejoras según las pruebas con usuarios y comprobar que el recorrido completo —conectar, aplicar un modo, guardar una foto y grabar un vídeo— sea claro y fiable. Muchas gracias.»

## Ideas clave para preguntas

- Los modos disponibles en la interfaz son Original, Estela y Neón.
- La cámara se selecciona mediante índices; actualmente el selector presenta los valores del 0 al 5.
- Las fotos y los vídeos guardan el fotograma procesado que se utiliza en la vista previa.
- Los datos de FPS y búfer son indicadores de estado; deben interpretarse como estimaciones y configuración del prototipo, no como garantías de rendimiento.
- La silueta triple y la inversión no aparecen como modos de esta interfaz.
