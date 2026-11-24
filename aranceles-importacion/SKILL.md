---
name: aranceles-importacion
description: Clasificación arancelaria y tributos de importación para Colombia y Perú, consultados en vivo en la fuente oficial (arancel MUISCA de la DIAN y arancel de SUNAT). Usar SIEMPRE que alguien pregunte por la partida o subpartida arancelaria de un producto o insumo, pida clasificar a partir de una ficha técnica, descripción, factura o proforma, o quiera saber cuánto arancel, IVA, IGV, ISC, antidumping o percepción paga una importación, si un TLC o acuerdo comercial baja el arancel según el país de origen, qué permisos o vistos buenos exige (INVIMA, ICA, DIGESA, SENASA), o cuánto cuesta nacionalizar una mercancía. También aplica a "posición arancelaria", "código arancelario", "HS code", "NANDINA", "gravamen", "ad valorem", "liquidar la importación", "costo de nacionalización" y a comparar el tratamiento Colombia vs. Perú, aunque no se mencione la palabra arancel.
---

# Aranceles e impuestos de importación — Colombia y Perú

Dos preguntas distintas, con niveles de certeza distintos. Mantenerlas separadas es lo que hace confiable la respuesta:

1. **¿Qué subpartida es?** — clasificación. Es un juicio técnico-jurídico: usted propone y justifica; solo la DIAN o SUNAT lo vuelven vinculante.
2. **¿Qué paga esa subpartida viniendo de ese origen?** — tributos. Es un dato: se lee de la fuente oficial en vivo y se cita con fecha.

Nunca responda una tarifa, un acuerdo o una subpartida "de memoria". Los aranceles, el IVA/IGV y los cronogramas de desgravación cambian, y las aperturas nacionales (dígitos 9 y 10) son distintas en cada país. La memoria sirve para orientarse hacia un capítulo; el dato sale de los scripts.

## Herramientas

Los scripts están en `scripts/` dentro de la carpeta de este skill (use la ruta completa, p. ej. `python3 <carpeta-del-skill>/scripts/dian_arancel.py ...`). Solo necesitan Python 3 (sin instalar nada) y salida a internet. Devuelven JSON. En Windows el comando es `python`.

| Para | Colombia (DIAN MUISCA) | Perú (SUNAT) |
|---|---|---|
| Ver el árbol de subpartidas | `dian_arancel.py estructura 1806` | `sunat_arancel.py estructura 1806` |
| Notas legales de sección y capítulo | `dian_arancel.py notas 18` | (las mismas: Sistema Armonizado / NANDINA) |
| Buscar por palabra | `dian_arancel.py indice "chocolate"` | `sunat_arancel.py buscar chocolate` |
| Precedentes de clasificación | — | `sunat_arancel.py resoluciones 1806900000` (subpartida real de 10 dígitos o los 8 NANDINA, no rellenada con ceros; por palabra es ruidoso) |
| Tributos y medidas de una subpartida | `dian_arancel.py perfil 1806900090 --pais china` | `sunat_arancel.py perfil 1806900000 --pais china` |
| Impuestos que el arancel no muestra | `fuera_arancel.py revisar --pais CO --subpartida ...` | `fuera_arancel.py revisar --pais PE --subpartida ...` |
| Liquidar | `liquidar.py --pais CO ...` | `liquidar.py --pais PE ...` |
| Catálogo propio de lo ya clasificado | `catalogo.py buscar "..."` / `catalogo.py guardar ...` | (el mismo catálogo guarda ambos países) |

Opciones útiles de `dian_arancel.py perfil`: `--fecha AAAAMMDD` (tarifa vigente en otra fecha, p. ej. la llegada prevista) y `--completo` (agrega cupos, bienes de capital y precios de referencia).

Particularidades que ahorran pasos:

- **El árbol bueno es el de la DIAN.** SUNAT omite los textos intermedios de 6 dígitos y mezcla partidas vecinas. Compare niveles con `dian_arancel.py estructura` (los textos hasta el dígito 8 son los mismos) y use `sunat_arancel.py estructura` solo para ver cómo terminan los dígitos 9-10 en Perú.
- **Las búsquedas por palabra son literales** y sobre el vocabulario de la nomenclatura ("chocolate", "tapas", "moldes"), no sobre nombres comerciales ("cobertura"). Vacío no significa nada.
- **`notas` de un capítulo grande es largo**; léalo buscando la partida candidata y las exclusiones.

`perfil` exige los 10 dígitos exactos y falla con un mensaje claro si la subpartida no existe en ese país: eso es una protección, no un estorbo. Cuando falle, use `estructura` para ver las aperturas vigentes.

Si un script no logra conectarse (el portal está caído o no hay red), dígalo y no rellene con cifras de memoria. Alternativa: que el usuario abra el portal oficial y le pegue el resultado, o reintentar más tarde.

## Flujo

### 0. Mirar el catálogo propio

Antes de clasificar, ejecute `catalogo.py buscar "<nombre o palabras clave>"`. Si la mercancía ya fue clasificada (misma composición y presentación), use esa subpartida y dígalo ("ya clasificada el AAAA-MM-DD"), y pase directo al paso 3: las tarifas se consultan en vivo siempre, porque el catálogo guarda la decisión, no los impuestos. Si la mercancía de ahora difiere en algo que decide la subpartida, clasifique de nuevo.

### 1. Entender la mercancía

Lea la ficha técnica, factura o descripción y extraiga lo que decide la clasificación: **qué es, de qué está hecho (composición con porcentajes), para qué sirve, y cómo se presenta** (estado, forma, envase y tamaño). Qué más importa depende de la familia de producto — ver `references/clasificacion.md`.

Si falta un dato que cambia la subpartida (por ejemplo, si un chocolate lleva o no azúcar añadido, o el contenido neto del envase), pregúntelo: una sola pregunta concreta, diciendo entre qué subpartidas decide. Si el usuario no lo sabe, entregue las alternativas con la condición de cada una en lugar de adivinar.

Pregunte también, si no está dicho: **país de destino** (Colombia, Perú o ambos) y **país de origen** — el de fabricación, no el de embarque ni el del vendedor. Sin origen igual puede dar el arancel general; adviértalo.

Trabaje solo los países de **destino** que pidieron. Si Perú o Colombia aparecen como *origen* alternativo ("¿y si lo compramos en Perú?"), no es una segunda clasificación: es la misma subpartida del país de destino consultada con otro `--pais`.

Para envases y empaques plásticos con destino Colombia, pida además peso unitario y cantidad: el impuesto a plásticos de un solo uso se liquida por gramo.

### 2. Clasificar

Siga las Reglas Generales Interpretativas en orden (resumen y trampas frecuentes en `references/clasificacion.md`). En la práctica:

1. Ubique el capítulo y la partida candidata(s) (4 dígitos). Si hay más de una razonable, lleve todas adelante.
2. Lea las **notas legales** con `dian_arancel.py notas <capítulo>` de cada capítulo candidato. Las notas excluyen e incluyen cosas que el texto de la partida no deja ver, y mandan sobre la intuición.
3. Baje con `estructura` y compare los textos **del mismo nivel** (primero un guion, luego dos, luego tres). "Los demás" solo se elige después de descartar las específicas.
4. Busque precedentes con `sunat_arancel.py resoluciones <subpartida candidata>`. Son mercancías reales ya clasificadas por la autoridad; sirven para ambos países hasta el octavo dígito. Un precedente equivalente es la mejor razón para una confianza alta. En casos dudosos con destino Colombia, busque además resoluciones de la DIAN (cómo, en `references/colombia.md`).
5. Cierre los 10 dígitos **por separado en cada país de destino** con su propia `estructura`. Colombia y Perú comparten los 8 primeros (NANDINA) y difieren en los dos últimos: `1806.90.00.90` existe en Colombia y no en Perú, donde es `1806.90.00.00`.

Declare la confianza de la clasificación:

- **Alta** — el texto de la subpartida y las notas describen la mercancía sin ambigüedad, o hay un precedente equivalente.
- **Media** — depende de un dato no confirmado o de una interpretación razonable entre dos subpartidas. Nombre la alternativa y qué la decidiría.
- **Baja** — mercancía compuesta, novedosa o multifunción, sin texto ni precedente que la resuelva. Recomiende expresamente una resolución de clasificación arancelaria ante la DIAN o SUNAT antes de importar, y muestre el impacto en plata de cada alternativa.

### 3. Consultar tributos en vivo

Con la subpartida de 10 dígitos de cada país, ejecute `perfil ... --pais <origen>`. Lea el campo `lectura` del resultado; resume cómo interpretar cada bloque.

Reglas que evitan los errores caros:

- **El arancel preferencial no es automático.** Aplica solo si la mercancía es originaria según las reglas del acuerdo, llega con prueba de origen válida y cumple expedición directa. Presente siempre los dos números: general y preferencial, y diga qué documento se necesita para usar el segundo.
- **Si hay varios acuerdos para el mismo país** (por ejemplo, CAN y Alianza del Pacífico entre Colombia y Perú), muéstrelos todos; el importador elige el que pueda soportar.
- **Si un mismo acuerdo trae dos filas con tarifas distintas** (en Colombia, p. ej., "UE – general" 0 % y "UE – casos diferenciales" 15 %), la fuente no dice cuál cubre la mercancía. Reporte ambas y diga que hay que confirmarlo en el texto del acuerdo o con la agencia de aduanas; no asuma la más baja.
- **Si la mercancía es originaria o no** depende de la regla de origen del acuerdo para esa subpartida (insumos importados pueden hacerle perder el origen). El skill no lo determina: dígale al usuario que lo confirme con el fabricante, que es quien emite la prueba de origen.
- **Si el país de origen no aparece** en acuerdos/convenios, aplica el arancel general. Revise `*_paises_disponibles` antes de concluirlo: los nombres vienen truncados o con otra grafía (`EE.UU.`, `COREA DEL SUR, REPUB`, `PAISES BAJ`).
- **Filas con observación, contingente o código NALADISA** solo aplican a la mercancía que describen. No las tome como la tarifa general del acuerdo.
- **Medidas de defensa comercial** (antidumping, salvaguardias) se suman al arancel y dependen del origen y a veces del fabricante. Si aparecen, repórtelas siempre.
- **Lista vacía significa "la fuente no registra esa medida"**, no "no existe". Los impuestos que no viven en el arancel (ver abajo) hay que revisarlos aparte.

Luego revise **siempre** lo que el arancel no muestra: `fuera_arancel.py revisar --pais <CO|PE> --subpartida <código>` (agregue `--plastico` si la mercancía es, o llega en, envase o empaque plástico de un solo uso). Dice qué impuestos pueden aplicar y qué dato falta para decidirlo. En alimentos y empaques estos impuestos pueden pesar más que el arancel, y no son recuperables.

- **Colombia, comestibles ultraprocesados (ICUI):** `fuera_arancel.py icui` evalúa los umbrales con la tabla nutricional por 100 g. Si aplica, liquídelo con `liquidar.py --icui <tarifa>`. Si falta la tabla nutricional, pídala; mientras tanto muestre el escenario con y sin el impuesto.
- **Colombia, plásticos de un solo uso:** `fuera_arancel.py plasticos` con gramos por unidad y cantidad. Sale en pesos y se paga en una declaración anual, no en la importación: repórtelo aparte.
- **Colombia, bebidas azucaradas (IBUA):** `fuera_arancel.py ibua`.
- **Perú, percepción del IGV:** `fuera_arancel.py percepcion --condicion general|usados|agravada`; pregunte si es la primera importación del importador, porque cambia la tasa.

Los parámetros de esos cálculos están en `references/tarifas_fuera_arancel.json` con su norma, sus fuentes y la fecha en que se validaron. Cite esa fecha, rotule estos impuestos como "fuera de la consulta arancelaria", y si el script emite una advertencia de vigencia (cambió el año), reconfirme en la fuente antes de dar la cifra. El resto de la mecánica y los requisitos no tributarios están en `references/colombia.md` y `references/peru.md`.

### 4. Liquidar (si hay valores)

Si el usuario dio valores (FOB/CIF, flete, seguro), calcule con `liquidar.py` usando **las tasas que acaba de consultar** y arme la tabla con sus `lineas`. No haga la aritmética a mano: las bases son en cascada y es fácil equivocarse. Corra un escenario por cada tarifa posible (general y preferencial) y muéstrelos lado a lado. Lo que se paga en la declaración de importación va dentro de la liquidación (ICUI con `--icui`; otros montos fijos con `--otros-impuestos-valor`); lo que se paga aparte, como el impuesto a plásticos de Colombia (en pesos, declaración anual), se muestra en una línea separada debajo. En Perú, `--percepcion` se reporta aparte (`desembolso_total_con_percepcion`) porque es caja, no tributo. Si no dio valores, muestre las tasas y ofrezca liquidar; un ejemplo sobre CIF 10.000 ayuda a dimensionar.

Separe siempre lo que es **costo** (arancel, antidumping, ISC, consumo) de lo que es **recuperable** (IVA descontable, IGV/IPM como crédito fiscal, percepción).

### 5. Guardar la decisión

Cuando la clasificación quede con confianza alta, o el usuario la confirme, ofrezca guardarla en el catálogo (`catalogo.py guardar --nombre ... --co ... --pe ... --confianza ... --sustento ...`), con el nombre con que el equipo conoce el insumo; si solo se trabajó un país de destino, guarde solo ese (`--co` o `--pe`). Así la próxima consulta responde igual sin reclasificar. No guarde clasificaciones de confianza baja sin que el usuario lo pida.

## Formato de la respuesta

Adapte el largo a la pregunta: si solo preguntaron "¿qué arancel paga X de China en Colombia?", responda eso en pocas líneas con la fuente. Para una clasificación completa use esta estructura:

```
**Mercancía:** <qué es, en una línea>
**Origen:** <país>   **Destino:** <CO / PE>

**Clasificación propuesta**
- Colombia: 0000.00.00.00 — <texto de la subpartida>
- Perú:     0000.00.00.00 — <texto de la subpartida>
- Confianza: Alta / Media / Baja
- Por qué: <RGI y nota legal aplicadas, en 2-4 líneas; alternativa descartada y por qué>

**Tributos** (fuente oficial, consultado el AAAA-MM-DD)
| Concepto | Colombia | Perú |
| Arancel general | % | % |
| Arancel con <acuerdo> (origen <país>) | % | % |
| IVA / IGV + IPM | % | % |
| Otros (antidumping, ISC, consumo…) | … | … |

**Requisitos:** <régimen, vistos buenos, registros, documentos soporte>
**Liquidación** (si hay valores): una columna por escenario (general / preferencial), con costo vs. recuperable
**Para tener en cuenta:** <condiciones del preferencial, datos por confirmar, impuestos fuera del arancel>
**Fuentes:** DIAN MUISCA / SUNAT, consultadas el AAAA-MM-DD; precedentes citados
```

Si el destino es un solo país, quite la otra columna. Si se comparan orígenes, las columnas son los orígenes.

Cite siempre la fuente y la fecha de consulta que devuelve el script. Si la confianza no es alta, dígalo arriba, no al final.

## Qué no hacer

- No presente la clasificación como definitiva ni como asesoría aduanera vinculante: es una propuesta sustentada. La responsabilidad de la declaración es del importador y su agencia de aduanas.
- No extrapole de un país al otro: misma mercancía, tributos y aperturas distintos.
- No use el arancel preferencial en la liquidación sin decir que depende del certificado de origen.
- No complete con memoria lo que la fuente no devolvió.
