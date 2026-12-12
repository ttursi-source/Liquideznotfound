---
name: HACKIOL Portfolio Viewer
description: Una estación de análisis financiera clara y accesible.
colors:
  primary: "#2855d9"
  primary-deep: "#1f46bd"
  neutral-background: "#eef1f5"
  surface: "#ffffff"
  text-primary: "#17202e"
  text-secondary: "#58677b"
  border: "#e1e6ed"
  positive: "#18764d"
  negative: "#c4554a"
  allocation-blue: "#6d83d8"
  allocation-teal: "#76a6b0"
  allocation-pale: "#b2c2d4"
  focus-ring: "#6f91f1"
  sidebar-surface: "#f8fafc"
  nav-active: "#eaf0ff"
  status-muted: "#6c849d"
  context-muted: "#8190a3"
  notice-surface: "#f7f9fc"
  notice-text: "#42526a"
  notice-strong: "#263b63"
  notice-border: "#94a9c5"
  notice-icon: "#536f96"
  control-surface: "#f7f8fa"
  control-shadow: "#16243d1a"
  chart-axis: "#778395"
  chart-legend: "#344256"
  filter-border: "#dce5fb"
  filter-surface: "#edf2ff"
  control-border: "#d8dfe8"
  control-text: "#35445a"
  outline-muted: "#aebbd0"
  table-text: "#435166"
  chip-text: "#42536d"
  muted-strong: "#657388"
  deep-text: "#243043"
  risk-fill: "#9cadd1"
  method-border: "#c9d8d0"
typography:
  size-8:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "8px"
    fontWeight: 400
  size-9:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "9px"
    fontWeight: 400
  size-10:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "10px"
    fontWeight: 400
  size-11:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "11px"
    fontWeight: 400
  size-12:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "12px"
    fontWeight: 400
  size-13:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "13px"
    fontWeight: 400
  body:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
    letterSpacing: "normal"
  size-16:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "16px"
    fontWeight: 400
  size-18:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "18px"
    fontWeight: 400
  size-20:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "20px"
    fontWeight: 400
  size-23:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "23px"
    fontWeight: 400
  size-24:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "24px"
    fontWeight: 400
  size-25:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "25px"
    fontWeight: 400
  size-28:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "28px"
    fontWeight: 400
  size-30:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "30px"
    fontWeight: 400
  size-32:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "32px"
    fontWeight: 400
  size-34:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "34px"
    fontWeight: 400
  heading:
    fontFamily: '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
    fontSize: "clamp(24px, 2.1vw, 30px)"
    fontWeight: 680
    lineHeight: 1.16
    letterSpacing: "-0.045em"
rounded:
  micro: "2px"
  tiny: "3px"
  xs: "4px"
  sm: "5px"
  compact: "6px"
  nav: "7px"
  brand: "9px"
  md: "10px"
  pill: "99px"
spacing:
  sm: "8px"
  md: "16px"
  lg: "24px"
components:
  selected-filter:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.surface}"
    rounded: "{rounded.sm}"
    padding: "4px 9px"
  panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text-primary}"
    rounded: "{rounded.md}"
    padding: "18px 19px"
---

# Design System: HACKIOL Portfolio Viewer

## Overview

**Creative North Star: "La estación de análisis abierta"**

La interfaz presenta una cartera como información para inspeccionar, no como una pantalla para operar. Una base pizarra clara y superficies blancas sostienen una lectura serena; el azul cobalto identifica selección y navegación, mientras verde y coral se reservan para variaciones con signo.

La jerarquía se apoya en cifras tabulares, etiquetas contenidas y gráficos con títulos explícitos. El sistema es deliberadamente local y demostrativo: las etiquetas sintéticas acompañan los datos en cada zona donde podrían confundirse con información financiera real.

**Key Characteristics:**
- Clara y analítica, con densidad de tablero de trabajo.
- Valores numéricos alineados y de lectura rápida.
- Cobalto para interacción; colores de cambio solo para cambio.

## Colors

Una pizarra fría y luminosa organiza el espacio; el cobalto marca foco y las clases de activo usan tonos secundarios desaturados.

### Primary
- **Cobalto de selección** (`{colors.primary}`): navegación activa, controles seleccionados y serie principal del gráfico.
- **Cobalto profundo** (`{colors.primary-deep}`): texto de acción sobre superficies claras.

### Secondary
- **Azul de asignación** (`{colors.allocation-blue}`): segmentos de clases secundarias en el gráfico de distribución.
- **Verde azulado de asignación** (`{colors.allocation-teal}`): distingue otra clase sin competir con el acento de interacción.
- **Pizarra pálida** (`{colors.allocation-pale}`): identifica fondos y categorías de menor énfasis.

### Tertiary
- **Cambio positivo** (`{colors.positive}`): variaciones con signo positivo; no usar como decoración.
- **Cambio negativo** (`{colors.negative}`): variaciones con signo negativo y retrocesos; no usar como decoración.

### Neutral
- **Pizarra de fondo** (`{colors.neutral-background}`): lienzo general de la aplicación.
- **Blanco de superficie** (`{colors.surface}`): paneles de análisis, tabla y navegación superior.
- **Tinta principal** (`{colors.text-primary}`): títulos, activos y valores centrales.
- **Tinta secundaria** (`{colors.text-secondary}`): descripciones, etiquetas y datos de apoyo.
- **Borde de estructura** (`{colors.border}`): separación entre superficies sin depender de sombras.

### Named Rules
**The Change-Only Color Rule.** Verde y coral comunican exclusivamente el signo de una variación; selección, navegación y foco pertenecen al cobalto.

## Typography

**Display Font:** `"Segoe UI", "Helvetica Neue", Arial, sans-serif`  
**Body Font:** `"Segoe UI", "Helvetica Neue", Arial, sans-serif`  
**Label/Mono Font:** No se usa una familia mono.

**Character:** Una familia de interfaz del sistema mantiene los datos familiares y legibles en una demo sin descargas de fuentes. Los números usan cifras tabulares para facilitar su comparación en filas y métricas.

### Hierarchy
- **Display** (680, `clamp(24px, 2.1vw, 30px)`, `1.16`): título de página.
- **Headline** (690, `clamp(24px, 2.7vw, 34px)`, `1.2`): valor total de cartera.
- **Title** (680, `14px`, `1.5`): títulos de panel.
- **Body** (400, `14px`, `1.5`): contenido base y descripciones.
- **Label** (560–750, `9–11px`, espaciado moderado): encabezados de estado, datos secundarios y controles compactos.

### Named Rules
**The Aligned Figures Rule.** Los importes, porcentajes y cantidades comparables emplean cifras tabulares.

## Layout

En escritorio, una navegación persistente de 220 px acompaña una columna principal limitada a 1540 px. La vista analítica prioriza el gráfico de rendimiento y deja la asignación en una columna lateral; posiciones y riesgo forman el siguiente nivel de lectura. Los módulos de operación simulada, Monte Carlo, asistente, indicadores e investigación local se presentan después con jerarquías y composiciones propias, no como una cuadrícula uniforme de tarjetas.

Por debajo de 760 px, la navegación lateral desaparece, la barra superior se compacta y una navegación fija ofrece cinco accesos directos y un menú desplegable para los demás destinos. Los paneles pasan a una columna y la tabla conserva su estructura semántica con desplazamiento horizontal dentro de una región identificada. Se usan tracks flexibles y tamaños adaptables para evitar anchuras rígidas del contenido.

## Elevation & Depth

La profundidad se comunica mediante superficies blancas, bordes tenues y cambios de fondo de estado. No se usa una sombra ambiental para elevar paneles; una sombra leve solo separa el filtro activo del fondo de control.

### Named Rules
**The Border-First Rule.** Usa contraste de superficie y borde para organizar los datos; no agregues sombras decorativas a los paneles.

## Shapes

Los paneles tienen esquinas suaves y acotadas (10 px); filtros y controles usan radios más cortos (4–6 px). Bordes de un píxel definen los límites. Los indicadores y segmentos de gráficos usan geometría propia de la visualización y no formas decorativas.

## Components

### Buttons
- **Shape:** Controles compactos de esquinas discretas (4–6 px).
- **Primary:** El filtro activo usa cobalto y texto blanco; los demás filtros se apoyan sobre el fondo neutro.
- **Hover / Focus:** El hover ajusta el fondo o el borde; el foco de teclado es un contorno cobalto claro con separación visible.
- **Secondary / Ghost:** Exportar CSV usa una superficie blanca con borde; quitar selección usa texto cobalto sin contenedor.

### Chips
- **Style:** Etiquetas de demostración y estado sobre fondos pizarra claros, con texto legible.
- **State:** Filtros distinguen selección con borde azul pálido, fondo azul suave y estado `aria-pressed`.

### Cards / Containers
- **Corner Style:** Radio de 10 px.
- **Background:** Blanco sobre fondo pizarra claro.
- **Shadow Strategy:** Sin sombra en reposo; el borde define el contenedor.
- **Border:** Borde gris pizarra de bajo contraste.
- **Internal Padding:** 18–19 px en escritorio y 15 px en móvil.

### Navigation
- **Style:** Navegación lateral compacta y de fondo claro en escritorio, con iconos lineales y un destino activo cobalto. En móvil se convierte en una barra inferior de cinco destinos; el estado actual se actualiza al recorrer las secciones.

### Signature Component
**Gráfico de rendimiento:** una línea cobalto y área tenue representan una serie sintética; el selector temporal actualiza el intervalo, etiquetas y retorno asociado.

### Simulation and Research
- Formularios nativos, etiquetas visibles y acciones de envío explícitas mantienen la operación, la simulación, el chat y la búsqueda comprensibles con teclado y tacto.
- La previsualización sintética de operación expone que no se envía una orden; Monte Carlo distingue sus escenarios locales de la lectura de historial IOL y muestra supuestos y percentiles.
- Las series de Monte Carlo e investigación se dibujan en SVG y describen si usan datos históricos conectados o un escenario hipotético.
- El chat Grok exige consentimiento antes de enviar el texto escrito y no adjunta contexto de cartera; la disponibilidad depende de la clave configurada en el servidor.
- El panel OpenBB solo busca en los instrumentos sintéticos incluidos.
- Fear & Greed y el contexto asociado se rotulan como sintéticos, sin presentar valores actuales.

## Do's and Don'ts

### Do:
- **Do** mantener siempre visible el aviso de datos sintéticos.
- **Do** usar cobalto para selección y foco, y cifras tabulares para datos numéricos.
- **Do** conservar nombres de encabezado y navegación que describan la información destino.

### Don't:
- **Don't** usar verde o coral como acentos decorativos.
- **Don't** presentar valores sintéticos como datos de mercado, recomendaciones u operaciones.
- **Don't** añadir neón, gradientes de texto ni efectos de cristal a la estación de análisis.
