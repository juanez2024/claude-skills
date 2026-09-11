# Recetas — cómo se hicieron los análisis del 2026-09-11 y qué se aprendió

## 1. Cruzar la hoja "impuestos pagados" de contabilidad contra Odoo
1. `impuestos_pagos.py --year AAAA --hasta-mes M` para las 4 empresas (tabla 1 = declaraciones, 2 = pagos al banco, 3 = retenciones).
2. La hoja viene **por mes de pago**; Odoo causa por período. Mapa SIMPLE 2026: ene-feb→pago may, mar-abr→jun, may-jun→jul, jul-ago→sep, sep-oct→nov, nov-dic→ene siguiente.
3. El recibo del SIMPLE que la hoja separa en "ICA SAS / RST SAS / IVA SAS" es **un solo crédito a 24950205**. La suma de los tres debe igualar la columna TOTAL de la tabla 1. Si el RST de la hoja es menor que el RST bruto, la diferencia es el descuento (13309505) o el saldo a favor aplicado (13552005).
4. Retenciones: la hoja pone en el mes M lo causado en M−1 (fuente mensual; ICA bimestral). Diferencias chicas = reversiones de facturas (RFC) o reclasificaciones.
5. Lo que suele faltar en la hoja: pagos de enero (períodos dic del año anterior), ICA anual, plásticos, vehicular, Fedegan. Están en la tabla 2.
6. Ante cualquier diferencia: `asientos_cuenta.py` sobre la cuenta y el mes, y explicar con el asiento. No hipotetizar.

Hallazgos 2026-09-11 (para no redescubrir): bloque ATA de la hoja de Alba era copia del de Tutti; faltaban los pagos de enero (234,6 M); Lazza jul-ago aplicó 36,9 M de saldo a favor teniendo 2,2 M (13552005 queda −34,7 M); Lazza rete fuente marzo 617 vs 808 mil; EZ ICA anual 5,09 M, plásticos 1,77 M y vehicular 0,36 M fuera de la hoja.

## 2. IVA descontable — cuánto se pierde y qué palancas hay
`iva_analisis.py --year AAAA --empresa EZ`. Lectura:
- IVA perdido = IVA a gasto (5115 70) + IVA a costo (6135). En EZ ene-ago 2026: 81 M ≈ **1,3 % de la venta**. No es lo que encarece el producto.
- El pool de prorrateo se infla por **codificación**: compras cargadas con el producto genérico "[3202] Registro Mercantil (copia)" y cuentas de servicio (Biopolímeros como "Asesoría técnica"). Sin producto real no hay atribución directa (art. 490 ET solo obliga prorrateo para costos comunes).
- Oxxo: 60 % de su venta es gravada; su servicio de distribución (15 M de IVA/año) podría atribuirse por canal.
- La palanca grande es la inversa: la frontera gravado/excluido dentro del portafolio (Flan, Gelatina, Chococream al 19 % vs Leche Asada excluida). Pregunta para el contador con la norma en la mano, no afirmar.

## 3. Tasa impositiva por empresa y período
`tasa_impositiva.py --year AAAA --hasta-mes M --csv …`. Venta sin intercompañía (partners de las 4 empresas y sus contactos, por id), impuestos directos RST+ICA+renta; IVA aparte. Para Excel formulado: hoja `Datos` (una fila empresa/año/mes) + hojas resumen con SUMIFS, como `~/Downloads/Ventas e impuestos 2025 vs 2026 H1 - Grupo Eliana Zaia.xlsx`. Guardar variaciones con `n/s` cuando la base es < 5 % de la comparada.

## 4. Empresa pública por NIT (evaluar un cliente, proveedor o competidor)
`empresa_publica.py --nit …` o `--nombre …`. Verifica el dígito de verificación si el NIT viene con 10 dígitos.
- **En Supersociedades** (sociedades obligadas): ficha de hasta 10 años con tasa efectiva. Lectura rápida: patrimonio ↑ mucho más que la utilidad → no reparten dividendos o capitalizaron; activos planos con patrimonio ↑ → bajaron pasivos; tasa efectiva 32–40 % = normal, sin planeación agresiva.
- **IPS / prestadores de salud** (ej. Unidiagnóstico, NIT 900506234): no reportan a Supersociedades sino a Supersalud. El script lo detecta por REPS. Supersalud publica catálogos por IPS solo hasta dic-2021 y su servidor **solo responde desde IPs de Colombia o EE.UU.** (no desde el Mac de Juan, ni OCI México, ni el agente remoto). El dataset 2021-2023 de datos.gov.co (4xqs-ec37) fue eliminado; Consultorsalud replicó el catálogo 2022 pero detrás de Cloudflare. Ruta viable: que alguien en Colombia baje el xlsx y se procese acá.
- **Microempresas / personas naturales** (ej. NIT 900361002-8 Supra Seguros): sin cifras públicas. Solo RUES y directorios (Informa/EMIS: rango de ventas, patrimonio, variaciones %).
- Cooperativas (Colanta) → Supersolidaria; entidades financieras → Superfinanciera.

## 5. Higiene
- Todo read-only. Ningún script abre `config.env` más que para cargar variables; nunca imprimirlas.
- Cuando cambie el plan de cuentas o aparezca una cuenta nueva con movimiento, actualizar `cuentas-impuestos.md` en el momento.
