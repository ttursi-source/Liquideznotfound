# HACKIOL · Visualizador de cartera

Demo local en español con cartera, rendimiento, asignación y métricas de riesgo sintéticos, además de módulos de simulación, indicadores y búsqueda local. No conecta cuentas ni servicios externos, no envía operaciones y no constituye una recomendación financiera.

## Ejecutar

Desde la carpeta del proyecto, inicia un servidor estático con Python:

```powershell
python -m http.server 4173 --bind 127.0.0.1
```

Abre <http://127.0.0.1:4173>. No hay dependencias que instalar ni claves que configurar.

## Interacciones

- Cambia entre 1 mes, 3 meses, 6 meses y 1 año para actualizar la serie de rendimiento.
- Filtra las posiciones por clase o selecciona un activo para enfocar los valores y el gráfico.
- Exporta las posiciones visibles a un CSV local.
- Prepara una vista previa de compra o venta simulada; nunca se envían órdenes.
- Ajusta capital, retorno, volatilidad, horizonte y cantidad de escenarios para recalcular Monte Carlo localmente.
- Prueba el asistente de respuestas predefinidas; no hay una IA conectada.
- Explora indicadores ficticios, incluido un Fear & Greed sintético que no representa valores actuales.
- Busca GD30, AL30, YPFD, AAPL, SPY, TXAR o FCI Pesos en OpenBB · investigación; la consulta solo usa el conjunto local.

Todos los importes, posiciones, indicadores, escenarios y gráficos son ilustrativos; no son datos actuales ni asesoramiento financiero.
