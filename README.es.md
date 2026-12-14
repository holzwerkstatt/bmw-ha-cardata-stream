# BMW CarData para Home Assistant

*[Deutsch](README.md) · [English](README.en.md) · [Français](README.fr.md) · [Español](README.es.md)*

> **Nota:** este texto es una traducción generada por IA de la
> documentación alemana. En caso de duda, prevalece la
> [versión alemana](README.md).

Integración no oficial de Home Assistant para **BMW CarData**. Lee los datos
del vehículo que BMW ofrece a través de CarData (nivel de carga, autonomía,
puertas, presión de los neumáticos, ubicación y más) y crea sensores para
ellos.

La integración es de solo lectura. BMW CarData no ofrece órdenes al vehículo
(bloquear, climatizar, iniciar la carga).

## ⚠️ Uso bajo tu propia responsabilidad

Es un proyecto personal. No tiene relación con BMW AG y BMW no lo respalda
ni lo revisa.

* **Sin garantía ni responsabilidad.** El software se proporciona sin
  ninguna garantía. El autor no se hace responsable de daños, pérdida de
  datos, valores erróneos, cuentas bloqueadas ni de sus consecuencias.
* **Apenas probado.** Desarrollado y usado con un solo vehículo (BMW i4).
  Otros modelos, Mini y vehículos de combustión no están probados.
* **BMW puede cambiar la interfaz en cualquier momento** o restringir el
  acceso. La integración dejará entonces de funcionar sin previo aviso.
* **Los valores pueden estar desactualizados o ser incorrectos.** La
  integración muestra el último valor conocido, aunque BMW no haya enviado
  nada nuevo en mucho tiempo. No confíes en ella para nada importante (por
  ejemplo, «el coche está bloqueado»).
* **Datos personales.** El número de bastidor (VIN), la ubicación y los
  tokens de acceso se guardan en tu Home Assistant. La integración solo
  registra los cuatro últimos caracteres del VIN y del identificador de
  cuenta, también con el nivel «debug»; no escribe en el registro la
  ubicación ni el destino de navegación. Otras partes de Home Assistant
  pueden hacerlo igualmente. Revisa los registros antes de compartirlos.
* **Cuota limitada.** BMW permite 50 consultas al día en la interfaz REST.
  El servicio `bmw_ha_cardata_stream.fetch_data` consume esa cuota.
* **Tu contrato con BMW.** Usas BMW CarData con tu propia cuenta BMW y tu
  propio ID de cliente. Se aplican las condiciones que aceptaste en el
  portal de BMW; cumplirlas es tu responsabilidad.

Si no estás de acuerdo, no instales la integración.

### Sin soporte

No existe derecho a ayuda, corrección de errores ni desarrollo adicional.
Leo las incidencias y preguntas en GitHub solo de forma ocasional y no las
respondo de manera fiable. Las peticiones para otros modelos no se pueden
comprobar sin disponer del vehículo. Si necesitas algo, puedes adaptar el
código según la licencia.

## Funciones

| Área | Alcance |
|---|---|
| Sensores | los aproximadamente 290 puntos de datos del catálogo de BMW, unos 70 de ellos como sensores binarios (puertas, ventanas, carga …) |
| Ubicación | un `device_tracker` por vehículo |
| Transmisión | flujo MQTT de BMW (continuo); la interfaz REST solo se usa bajo petición mediante el servicio |
| Inicio de sesión | procedimiento de código de dispositivo de BMW, sin contraseña en Home Assistant |
| Varios vehículos | todos los vehículos de la cuenta BMW |

Un sensor se crea cuando BMW ha enviado por primera vez su punto de datos.
Cuáles son depende del modelo.

**Puntos de datos compatibles.** La integración conoce todos los puntos de
datos del catálogo telemático de BMW (a noviembre de 2026), incluidos los de
vehículos de combustión, híbridos enchufables y Mini. Unos 120 tienen
nombres, unidades e iconos elegidos a mano y se han comprobado con un
BMW i4. El resto se genera a partir del catálogo: su nombre se deriva de la
ruta técnica (p. ej. «Drivetrain Fuel System Remaining Fuel») y la unidad y
el tipo proceden del catálogo. No están probados.

Si BMW envía un punto de datos que no figura en ninguna lista, la
integración crea un sensor de texto simple. Así, los datos nuevos de BMW
aparecen sin actualizar la integración.

## Requisitos

* Home Assistant 2025.3 o posterior (en uso con 2026.11, pruebas automáticas
  con 2026.2). El icono de la integración se muestra a partir de 2026.3.
* Un BMW o Mini con contrato ConnectedDrive activo en la UE
* Una cuenta BMW en la que figures como usuario principal del vehículo
* Conexiones salientes de Home Assistant a `customer.bmwgroup.com`,
  `api-cardata.bmwgroup.com` (puerto 443) y
  `customer.streaming-cardata.bmwgroup.com` (puerto 9000)

## Instalación

Al instalar confirmas haber leído el apartado «Uso bajo tu propia
responsabilidad».

### Cambiar desde otra integración de BMW

BMW solo permite una conexión al flujo por cuenta de BMW. Si otra
integración usa el flujo de CarData (por ejemplo BMW Cardata, BavarianData
u otra integración de BMW CarData), ambas se desconectan mutuamente. Por
eso, elimina primero la integración anterior:

1. Ajustes → Dispositivos y servicios → integración anterior →
   **Eliminar**. Si se instaló con HACS, elimínala también allí.
2. Instala esta integración y configúrala como se describe a continuación.
   Si BMW rechaza el inicio de sesión con el ID de cliente actual, crea un
   cliente de CarData nuevo en el portal de BMW.
3. Las entidades de esta integración tienen sus propios ID. Adapta
   automatizaciones, scripts y paneles a las entidades nuevas. El
   historial de las entidades anteriores no se conserva.

La antigua integración «BMW Connected Drive» se eliminó de Home Assistant y
no usa el flujo. Puedes eliminar su entrada sin más.

### 1. Configurar CarData en el portal de BMW

**Comprueba antes:**

* Debes figurar en la cuenta BMW como **usuario principal** del vehículo.
  Los usuarios secundarios no reciben datos de BMW; la integración no
  configura esos vehículos.
* BMW permite **una sola conexión al flujo por cuenta BMW**. Si otro
  programa ya usa el flujo de CarData (por ejemplo evcc u otra instancia de
  Home Assistant), se desconectan mutuamente. Detén el otro programa antes
  de configurar la integración.

1. Inicia sesión en el portal de BMW de tu país (Alemania:
   <https://www.bmw.de/de-de/mybmw/vehicle-overview>, Mini:
   <https://www.mini.de/de-de/mymini/vehicle-overview>) y abre
   **BMW CarData** en el vehículo.
2. **Crea un cliente CarData** activando **CarData API** y
   **CarData Stream**.
3. Copia el **ID de cliente** (36 caracteres con guiones). No pulses
   «autenticar dispositivo»; de eso se encarga Home Assistant.
4. **Configura el flujo de datos** y selecciona los puntos de datos que
   quieras. Solo se envían los seleccionados; sin selección, la integración
   queda vacía.

Las etiquetas del portal cambian de vez en cuando y dependen del idioma.

### 2. Instalar la integración

En HACS, busca «BMW CarData» y descárgalo. Otra integración de otro
desarrollador tiene el mismo nombre: elige el repositorio
`holzwerkstatt/bmw-ha-cardata-stream`.

Si HACS no lo encuentra: añade este repositorio como repositorio
personalizado de tipo «Integración» y descárgalo. Sin HACS: copia la carpeta
`custom_components/bmw_ha_cardata_stream` de este repositorio a
`<config>/custom_components/bmw_ha_cardata_stream`. `<config>` es la carpeta
que contiene `configuration.yaml`.

### 3. Reiniciar Home Assistant

### 4. Añadir la integración

1. Ajustes → Dispositivos y servicios → Añadir integración →
   «BMW CarData»
2. Introduce el ID de cliente
3. Abre el enlace mostrado, inicia sesión con la cuenta BMW y confirma
4. Solo cuando la página de BMW muestre la confirmación, pulsa «Enviar» en
   Home Assistant

Si pulsas «Enviar» demasiado pronto, Home Assistant
indica «authorization_pending»: confirma en la página de BMW y vuelve a
enviar. El código mostrado es válido diez minutos; después, reinicia la
configuración.

Si el inicio de sesión caduca más adelante, Home Assistant ofrece un
**nuevo inicio de sesión** en Ajustes → Dispositivos y servicios. Usa el
mismo ID de cliente. Si has creado un nuevo cliente CarData en el portal de
BMW, elimina la integración y vuelve a añadirla con el nuevo ID de cliente.

### 5. Esperar los datos

BMW solo envía datos cuando algo cambia en el vehículo. Por eso los
sensores aparecen poco a poco, por ejemplo tras bloquear y desbloquear o
tras un trayecto corto.

### Desvincular

1. En Home Assistant: Ajustes → Dispositivos y servicios → BMW CarData →
   **Eliminar**.
2. En el portal de BMW, en **BMW CarData**, elimina el cliente CarData que
   creaste para Home Assistant. Así se retira también el acceso por parte de
   BMW.
3. Si vendes el vehículo, retíralo además de tu cuenta BMW.

## Entidades

La potencia de carga se muestra en kW. El catálogo de BMW indica vatios; la
integración convierte según la unidad que envía BMW. Si el valor parece
desviado en un factor de 1000, avísanos.

El dispositivo se llama como la marca y el modelo que comunica BMW, p. ej.
«BMW i4 eDrive40». Home Assistant deriva de ello los nombres de las
entidades, p. ej. `sensor.bmw_i4_edrive40_soc`.

## Servicio

`bmw_ha_cardata_stream.fetch_data` obtiene los datos una vez mediante la
interfaz REST. Cada llamada consume una de las 50 consultas diarias por
vehículo. Si hay varias cuentas BMW configuradas, el servicio las consulta
todas.

BMW solo entrega datos REST para un «contenedor», una lista de puntos de
datos en la cuenta BMW. En el primer uso, la integración crea un contenedor
llamado «Home Assistant» (dos consultas adicionales) y después lo reutiliza.
BMW permite diez contenedores por cuenta. Si BMW rechaza el contenedor, se
elimina y se sustituye como máximo una vez por llamada. Algunos puntos de
datos solo están disponibles a través del flujo o de consultas específicas
y faltan en la respuesta REST.

## Solución de problemas

| Síntoma | Causa / solución |
|---|---|
| Ningún sensor o muy pocos | No hay puntos de datos (o hay pocos) seleccionados para el flujo en el portal de BMW; o el vehículo aún no ha enviado nada |
| Un sensor esperado nunca aparece | El punto de datos no está seleccionado para el flujo o el vehículo no lo proporciona |
| Un sensor binario muestra «desconocido» | BMW envía un código de texto que la integración no conoce; informa del valor bruto (aparece en el registro debug) |
| «Autenticación caducada» | Realiza el nuevo inicio de sesión que ofrece Home Assistant |
| Error «authorization_pending» durante la configuración | Se pulsó «Enviar» demasiado pronto; confirma en la página de BMW y vuelve a enviar |
| Sin conexión al flujo | Puerto 9000 saliente bloqueado (cortafuegos) |
| Tras un corte de Internet la integración no se carga, pero no pide volver a iniciar sesión | Lo reintenta por sí sola en cuanto BMW vuelve a estar accesible |
| Un vehículo nuevo de la cuenta BMW no aparece | La lista de vehículos se guarda durante la configuración: elimina la integración y vuelve a añadirla |

Registro detallado en `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.bmw_ha_cardata_stream: debug
```

El VIN, el identificador de cuenta y la ubicación aparecen ocultos. Aun así, revisa el registro antes de publicarlo en una incidencia.

## Limitaciones conocidas

* Solo lectura, sin funciones remotas.
* Los sensores generados a partir del catálogo no están probados; el tipo o
  la unidad pueden no encajar en algún caso.
* Tras renovar el token de acceso (aproximadamente cada 50 minutos), la
  integración restablece la conexión al flujo; durante ese breve instante
  no llegan datos.
* BMW solo permite una conexión al flujo por cuenta BMW. Si otro programa
  usa la misma cuenta (p. ej. evcc u otra instancia de Home Assistant), se
  desconectan mutuamente.
* Los usuarios secundarios de un vehículo no reciben datos de BMW; solo se
  configuran los vehículos en los que la cuenta es el usuario principal.
* Si la conexión al flujo se interrumpe de forma permanente, la integración
  la restablece en un máximo de diez minutos.
* Las pruebas se ejecutan contra una cuenta BMW simulada. En uso real solo
  se ha probado un BMW i4.

## Pruebas

```sh
pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"
pytest
```

`python3 tools/update_catalogue.py` actualiza el catálogo: descarga el
catálogo público de BMW y reescribe `catalogue.py`.

## Agradecimientos

Estos proyectos ayudaron a entender el inicio de sesión de BMW y la
conexión al flujo de datos. Sirvieron como referencia; el código de
esta integración es una implementación propia.

* [kvanbiesen/bmw-cardata-ha](https://github.com/kvanbiesen/bmw-cardata-ha)
* [JjyKsi/bmw-cardata-ha](https://github.com/JjyKsi/bmw-cardata-ha)
* [whi-tw/bmw-cardata-streaming-poc](https://github.com/whi-tw/bmw-cardata-streaming-poc)
* [dj0abr/bmw-mqtt-bridge](https://github.com/dj0abr/bmw-mqtt-bridge)
* [evcc](https://github.com/evcc-io/evcc)

## Origen y licencia

Implementación propia. Los puntos de datos proceden de la documentación de
CarData de BMW (<https://bmw-cardata.bmwgroup.com>).

Licencia: MIT, ver [LICENSE](LICENSE). BMW y Mini son marcas de BMW AG.
