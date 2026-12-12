# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Supuesto derivado del encargo: participantes y evaluadores de HACKIOL que necesitan entender una cartera de inversión desde una pantalla compartida durante una demostración.

## Product Purpose

HACKIOL presenta una estación de análisis financiero para explorar una cartera ficticia y, de forma opcional, consultar una cuenta IOL conectada. El éxito es que una persona pueda leer la cartera, cambiar supuestos, distinguir los datos sintéticos de los reales y probar los flujos de análisis sin confundirlos con recomendaciones.

## Positioning

Una estación interactiva de análisis de cartera con una demo autónoma y una integración IOL opcional para lecturas reales claramente identificadas.

## Operating Context

La demo se presenta en español en escritorio o móvil. Se ejecuta localmente y sus controles deben seguir siendo utilizables con teclado y pantalla táctil.

## Capabilities and Constraints

- Los datos de demo son sintéticos, coherentes y están identificados en pantalla; las lecturas IOL se muestran como datos de cuenta.
- El período temporal y los filtros/selección de activos actualizan los valores y gráficos visibles.
- El ticket de demo es una previsualización; las acciones de cuenta IOL son independientes y requieren confirmación explícita.
- Monte Carlo conserva un modo sintético local y ofrece otro modo de lectura para el snapshot IOL; los errores de datos no cambian silenciosamente de modo.
- El chat Grok opcional requiere consentimiento por envío y solo recibe el texto escrito; no adjunta contexto de cartera ni de cuenta.
- Fear & Greed y los indicadores de contexto son ficticios, no lecturas actuales ni señales de mercado.
- OpenBB permite explorar solo los símbolos de ejemplo disponibles; no consulta fuentes ni ofrece una terminal conectada.
- IOL y Grok son integraciones opcionales; Grok requiere `XAI_API_KEY` solo en el entorno del servidor.
- La demo sintética no requiere cuentas, claves, instalación de paquetes ni servicios externos.
- El producto no ofrece recomendaciones financieras.
- Los importes de ejemplo se expresan en pesos argentinos (ARS).

## Brand Commitments

Interfaz en español; estación de análisis financiera moderna y legible. Base gris pizarra clara, superficies blancas, azul cobalto para énfasis y verde/coral únicamente para cambios positivos/negativos. Evitar estética crypto/neón.

## Evidence on Hand

El repositorio incluye `HackaIOL-resumen.md` con el contexto del evento y el MCP de IOL. La conexión IOL se hidrata desde una cookie cifrada HttpOnly; las claves de proveedores externos no se guardan en la interfaz. Si una lectura real falla, la interfaz informa el error y mantiene separado el modo sintético.

## Product Principles

- Separar con claridad la demostración de cualquier dato real.
- Mantener valores y relaciones fáciles de leer y comparar.
- Hacer que los filtros y selecciones modifiquen la información presentada.
- Mantener cada simulación explícita y limitada a sus supuestos visibles; el modo real usa un snapshot IOL y exige historial suficiente.
- No convertir un visualizador en un canal de asesoramiento u operación financiera.

## Accessibility & Inclusion

Diseño adaptable a escritorio y móvil; controles nativos etiquetados, foco de teclado visible y tablas con encabezados semánticos.
