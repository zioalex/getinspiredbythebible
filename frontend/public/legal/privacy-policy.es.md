---
lastUpdated: 2026-12-30
---

# Política de privacidad

> _Esta traducción ha sido generada por inteligencia artificial y se proporciona únicamente como cortesía. En caso de omisión, ambigüedad o contradicción con el original en inglés, prevalece la versión en inglés, que es la canónica._

Última actualización: 30 de diciembre de 2026

## Quiénes somos

Vox Quieta ("nosotros", "nos", "nuestro") es una aplicación gratuita de inspiración bíblica. Nuestro sitio web es [https://voxquieta.org](https://voxquieta.org).

## Qué datos recopilamos

### Datos que tú proporcionas

- **Mensajes del chat**: el texto que escribes se envía a nuestra API, que lo reenvía a proveedores externos de servicios de IA (indicados más abajo) únicamente para generar una respuesta basada en las Escrituras y comprobar su seguridad. No almacenamos tus mensajes en nuestros servidores más allá del tiempo necesario para generar una respuesta, salvo los mensajes bloqueados por nuestro sistema de seguridad, que pueden conservarse hasta 30 días, como se describe en «Retención de datos». Los mensajes que decides valorar al enviar comentarios se conservan como se describe en «Valoraciones y comentarios».
- **Valoraciones y comentarios**: valoraciones opcionales de pulgar arriba/pulgar abajo que envías sobre las respuestas, con un motivo y un comentario opcionales. Cuando envías comentarios, conservamos tu mensaje, la respuesta de la IA y tu comentario durante 30 días, y la valoración, el motivo, el identificador del mensaje y datos técnicos (modelo, tiempo de respuesta, referencias de versículos) durante 90 días, únicamente para mejorar nuestras respuestas. Tu identificador de sesión se guarda solo como un hash unidireccional.
- **Formulario de contacto**: si nos escribes mediante el formulario de contacto, conservamos el asunto, tu mensaje y la dirección de correo electrónico que indiques durante 90 días, únicamente para responderte. Tu identificador de sesión se guarda solo como un hash unidireccional y no almacenamos datos de tu navegador o dispositivo.
- **Búsqueda de iglesias**: si buscas una iglesia, la ciudad o el lugar que escribes se envía a nuestra API, que lo transmite a [disciplestoday.org](https://disciplestoday.org) para encontrar iglesias en ese lugar. No lo almacenamos ni transmitimos tu nombre, tu dirección de correo electrónico, tu dirección IP ni tu identificador de sesión. El lugar es solo lo que escribes: no leemos la ubicación de tu dispositivo.
- **Informes de errores desde la aplicación móvil**: si decides enviar un informe de error, conservamos tus respuestas, tu dirección de correo electrónico, la versión de la aplicación, el modelo del dispositivo, la versión del sistema operativo, el idioma de la aplicación y un breve registro técnico durante 90 días, únicamente para solucionar el problema y responderte.

### Cómo la IA procesa tus mensajes

Para responder a tus preguntas, nuestra API envía el texto de tu mensaje a los siguientes proveedores externos de IA:

- **OpenRouter** — recibe el texto de tu mensaje para generar la respuesta basada en las Escrituras (modelo de lenguaje) y para comprobar la seguridad de los mensajes (verificación de seguridad de contenido Llama Guard).
- **Azure OpenAI (Microsoft)** — recibe el texto de tu mensaje para calcular las representaciones vectoriales (embeddings) que permiten encontrar los pasajes bíblicos más relevantes.
- **OpenAI** — recibe el texto de tu mensaje solo cuando nuestra comprobación de seguridad principal (Llama Guard) no está disponible temporalmente, para comprobar su seguridad (OpenAI Moderation).
- **Azure AI Content Safety (Microsoft)** — recibe el texto de tu mensaje solo cuando nuestras comprobaciones de seguridad anteriores no están disponibles, para comprobar su seguridad.

Estos proveedores utilizan el texto de tu mensaje **únicamente** para generar la respuesta a ese mensaje o comprobar su seguridad. Ni nosotros ni —según los términos de la API de cada proveedor— el proveedor lo utilizamos para entrenar sus modelos de IA de propósito general, y nunca se usa con fines publicitarios ni se vende. Cada proveedor puede conservarlo conforme a sus propios términos de tratamiento de datos: OpenAI conserva el texto de los mensajes que recibe durante un máximo de 30 días para la supervisión de abusos y después lo elimina, salvo que la ley exija lo contrario. Consulta la [política de privacidad de OpenRouter](https://openrouter.ai/privacy), la [declaración de privacidad de Microsoft](https://privacy.microsoft.com) y los [compromisos de privacidad de datos de la API de OpenAI](https://openai.com/enterprise-privacy/) para conocer las prácticas de tratamiento de datos de cada proveedor.

**Tu permiso en la aplicación para iPhone y iPad**: antes de enviar tu primer mensaje, la aplicación indica estos servicios de IA y te pide permiso. Puedes retirarlo en cualquier momento en **Configuración > Procesamiento con IA**. A partir de entonces, no se les envía ningún mensaje hasta que vuelvas a permitirlo.

### Datos recopilados automáticamente

- **Informes de fallos**: si la aplicación falla, Firebase Crashlytics recopila información de diagnóstico anonimizada (modelo del dispositivo, versión del sistema operativo, versión de la aplicación, seguimiento de la pila). No se incluyen identificadores personales.
- **Análisis de uso**: Firebase Analytics recopila eventos de uso anonimizados (vistas de pantalla, interacciones con funciones) para ayudarnos a mejorar la aplicación. No se incluyen identificadores personales.

Firebase solo se utiliza en la aplicación de Android. La aplicación para iPhone y iPad y el sitio web no utilizan Firebase, por lo que los dos puntos anteriores no les afectan.

### Datos que NO recopilamos

- No requerimos registro de cuenta.
- No recopilamos tu nombre, dirección de correo electrónico ni número de teléfono, salvo la dirección de correo electrónico que decidas indicar en el formulario de contacto o en un informe de error.
- No rastreamos tu ubicación.
- **País aproximado, solo para números de emergencia**: si tu mensaje sugiere que tú u otra persona podéis estar en peligro, deducimos tu país a partir de tu conexión (la cabecera de país de Cloudflare) o del idioma de tu dispositivo, únicamente para mostrarte los números de emergencia y de ayuda locales correctos. Nunca se almacena en nuestros servidores; la tarjeta solo se guarda junto con tu conversación, en tu dispositivo. Si eliges otro país en la tarjeta, ese país se nos envía únicamente para buscar sus números y no se almacena en nuestros servidores.
- No vendemos tus datos a terceros.

## Historial de conversaciones

El historial de conversaciones se almacena **solo localmente en tu dispositivo** y nunca se sube a nuestros servidores, salvo un mensaje y su respuesta que decidas valorar (consulta «Valoraciones y comentarios»):

- **Aplicación móvil:** una base de datos cifrada en el dispositivo (Room/SQLite).
- **Aplicación web:** el almacenamiento local de tu navegador (IndexedDB), en el dispositivo que uses.

Puedes ver, renombrar, eliminar o borrar este historial en cualquier momento. También puedes exportarlo como un **archivo cifrado con una frase de contraseña** para trasladarlo a otro de tus dispositivos: el archivo se cifra con una frase que solo tú conoces, de modo que permanece en tus manos incluso durante la transferencia.

## Servicios de terceros

| Servicio                            | Propósito                                                                                                                                | Política de privacidad                                                          |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| Firebase Crashlytics (Google)       | Informes de fallos (solo app de Android)                                                                                                 | [policies.google.com/privacy](https://policies.google.com/privacy)              |
| Firebase Analytics (Google)         | Análisis de uso anonimizado (solo app de Android)                                                                                        | [policies.google.com/privacy](https://policies.google.com/privacy)              |
| OpenRouter                          | Generación de respuestas de IA y comprobación de seguridad del contenido                                                                 | [openrouter.ai/privacy](https://openrouter.ai/privacy)                          |
| Azure OpenAI (Microsoft)            | Embeddings de texto para la búsqueda de pasajes bíblicos                                                                                 | [privacy.microsoft.com](https://privacy.microsoft.com)                          |
| OpenAI                              | Comprobación de seguridad de contenido de respaldo (solo cuando la comprobación principal no está disponible)                            | [openai.com/enterprise-privacy](https://openai.com/enterprise-privacy/)         |
| Azure AI Content Safety (Microsoft) | Comprobación de seguridad de contenido de respaldo (solo cuando las comprobaciones anteriores no están disponibles)                      | [privacy.microsoft.com](https://privacy.microsoft.com)                          |
| SMTP2GO                             | Notificaciones por correo electrónico al responsable sobre comentarios y mensajes de contacto; no contienen el contenido de los mensajes | [smtp2go.com/privacy](https://www.smtp2go.com/privacy/)                         |
| Disciples Today                     | Búsqueda de iglesias: encuentra iglesias cerca del lugar que escribes                                                                    | [disciplestoday.org/privacy-policy](https://disciplestoday.org/privacy-policy/) |

## Lectura en voz alta

El botón Escuchar lee las respuestas en voz alta con la síntesis de voz integrada en tu navegador. De forma predeterminada solo usa voces sin conexión instaladas en tu dispositivo, por lo que el texto de la respuesta no sale de tu dispositivo para esta función.

Algunos navegadores solo ofrecen voces en línea para tu idioma. Solo usamos una voz en línea si eliges "Permitir voces en línea". En ese caso, tu navegador envía el texto de la respuesta que se lee al servicio de voz del fabricante del navegador (por ejemplo, Google, Microsoft o Apple), que lo trata según sus propios términos; nosotros no lo recibimos ni lo almacenamos. Tu elección se guarda solo en tu dispositivo y puedes revocarla en cualquier momento con el interruptor "Permitir voces en línea" del menú, que además detiene cualquier lectura en curso.

Contamos el uso de la lectura en voz alta de forma anónima, por idioma, familia de navegador y familia de sistema operativo (por ejemplo, «Firefox en Linux»), para saber dónde funciona la función y dónde falla. Estos recuentos no contienen texto, nombres de voces, cadenas de user-agent, direcciones IP ni identificadores.

## Retención de datos

- **Mensajes del chat**: no se conservan en nuestros servidores, salvo los mensajes bloqueados por nuestro sistema de seguridad (ver más abajo). Los mensajes que decides valorar al enviar comentarios se conservan como se describe en «Valoraciones y comentarios».
- **Mensajes bloqueados por nuestro sistema de seguridad**: cuando nuestro
  sistema de seguridad bloquea un mensaje, puede conservarse un registro
  mínimo en cuanto a privacidad durante un breve período (hasta 30 días)
  para ayudarnos a mejorar el filtro. El registro contiene el texto del
  mensaje (con longitud limitada), la etapa de seguridad que lo bloqueó
  y un hash unidireccional del identificador de sesión. No almacenamos
  tu dirección IP, tu cuenta ni ninguna cadena user-agent junto con
  estos registros, y solo se usan para ajustar el filtro de seguridad.
- **Estadísticas anónimas de calidad de búsqueda**: para mejorar cómo
  encontramos pasajes bíblicos relevantes, podemos conservar registros
  anónimos hasta 90 días cuando una búsqueda devuelve resultados débiles o
  ninguno. Un registro contiene solo información derivada: los temas
  detectados, el idioma y la traducción bíblica, las puntuaciones de
  relevancia, las referencias de versículos y un hash unidireccional del
  identificador de sesión. Nunca contiene el texto de tu mensaje ni de la
  respuesta, y no almacenamos tu dirección IP, tu cuenta ni ninguna cadena
  user-agent con él. Estos registros se usan solo para mejorar la calidad
  de la búsqueda.
- **Valoraciones y comentarios**: tu mensaje, la respuesta de la IA y tu comentario se conservan durante 30 días y después se eliminan. El resto del registro (valoración, motivo, identificador del mensaje, modelo, tiempo de respuesta, referencias de versículos y un hash unidireccional del identificador de sesión) se conserva durante 90 días y después se elimina. Los correos de notificación que recibimos no contienen el texto de los mensajes.
- **Mensajes del formulario de contacto**: el asunto, el mensaje, la dirección de correo electrónico que indicaste y un hash unidireccional del identificador de sesión se conservan durante 90 días y después se eliminan. Se usan únicamente para responderte. Los informes de errores desde la aplicación móvil se conservan durante el mismo tiempo.
- **Direcciones IP**: no almacenamos tu dirección IP junto con las valoraciones, los mensajes del formulario de contacto ni los informes de error.
- **Informes de fallos y análisis**: conservados por Google hasta 14 meses según su política estándar. Solo en la aplicación de Android.
- **Historial local de conversaciones**: almacenado en tu dispositivo hasta que lo elimines mediante la aplicación o desinstales la aplicación.

## Tus derechos (RGPD)

Si te encuentras en el Espacio Económico Europeo, tienes derecho a:

- acceder a los datos personales que conservamos sobre ti,
- solicitar la eliminación de tus datos,
- oponerte al tratamiento de tus datos.

No te pedimos una cuenta, por lo que la mayoría de las solicitudes pueden atenderse eliminando tu historial de conversaciones local dentro de la aplicación. Los datos de comentarios y de mensajes enviados mediante el formulario de contacto pueden localizarse y eliminarse si lo solicitas: envíanos el identificador del mensaje o la fecha y hora aproximadas en que lo enviaste (comentarios) o la dirección de correo electrónico que usaste (formulario de contacto o informe de error) a la dirección indicada abajo. Los registros de mensajes bloqueados por nuestro sistema de seguridad se guardan sin tu dirección IP, cuenta ni datos del dispositivo y se eliminan automáticamente en un plazo de 30 días; como no están vinculados a tu identidad, normalmente no podemos saber cuál es el tuyo, pero puedes escribirnos al respecto a la dirección indicada abajo. Para los datos de fallos/análisis en manos de Google, consulta los controles de privacidad de Google en [myaccount.google.com](https://myaccount.google.com). Para los datos tratados por nuestros proveedores de IA, consulta las políticas de privacidad de OpenRouter, Microsoft y OpenAI enlazadas más arriba.

Para cualquier pregunta sobre privacidad, contáctanos en: **<privacy@voxquieta.org>**

## Cambios en esta política

Publicaremos cualquier cambio sustancial en esta página y actualizaremos la fecha de "Última actualización". El uso continuado de la aplicación tras los cambios constituye la aceptación de la política actualizada.
