# Perú — cómo se liquida y qué no muestra el arancel

Las **tasas** salen siempre de `sunat_arancel.py perfil`. Este archivo explica la mecánica y lista lo que hay que revisar aparte. Las cifras que aparecen aquí son de orientación y pueden haber cambiado: confírmelas en la norma vigente antes de usarlas.

## Cascada de tributos

| # | Tributo | Base | De dónde sale la tasa |
|---|---|---|---|
| 1 | Ad valorem | Valor en aduana (CIF) | `Ad / Valorem` (general) o `convenios` (preferencial por origen) |
| 2 | Derechos específicos | Por unidad (franja de precios) | `Derecho Específicos` |
| 3 | Derechos antidumping / compensatorios | Según la resolución de INDECOPI | `Derecho Antidumping` |
| 4 | ISC | Al valor: CIF + ad valorem. También hay sistema específico y sobre precio de venta al público | `Impuesto Selectivo al Consumo` |
| 5 | IGV | CIF + ad valorem + derechos específicos + ISC + demás derechos | `Impuesto General a las Ventas` |
| 6 | IPM | La misma del IGV | `Impuesto de Promoción Municipal` |
| 7 | Percepción del IGV | CIF + todos los tributos de la importación | **No sale en la consulta** — ver abajo |

Notas de mecánica:

- **IGV + IPM suman 18 %**, pero el reparto entre los dos ha cambiado por ley. Use los dos porcentajes tal como los devuelve SUNAT; no asuma 16 + 2.
- **`medidas_impositivas` puede traer varios bloques** (`tipo_producto`): la misma subpartida puede tener tratamientos distintos según el tipo de producto o una ley especial. Si hay más de uno, explique cuál aplica a la mercancía y por qué.
- **`Seguro`** es la tasa de la tabla que SUNAT aplica sobre el FOB cuando no se presenta póliza. Con póliza, se usa la prima real.
- **Tipo de cambio**: la liquidación se hace en dólares y se paga en soles al tipo de cambio venta publicado por la SBS, según la fecha que fije la norma aduanera.
- **Ad valorem**: el arancel peruano tiene pocos niveles (0 %, 4 %, 6 % y 11 % en el arancel vigente al escribir esto); la gran mayoría de insumos está en 0 % o 6 %.

## Percepción del IGV en la importación

No es un impuesto adicional sino un **pago anticipado del IGV** que el importador usa luego como crédito. Afecta la caja, no el costo. Régimen de la Ley 29173; verifique los porcentajes vigentes:

- tasa general para la mayoría de importadores (orientación por confirmar: 3,5 %);
- tasa agravada cuando el importador está en situaciones como primera importación, RUC con domicilio no habido, baja de inscripción o no afecto al IGV (orientación por confirmar: 10 %);
- tasa especial para bienes usados (orientación por confirmar: 5 %);
- hay mercancías y sujetos excluidos (por ejemplo, agentes de retención y ciertos bienes listados).

Pregunte la condición del importador si necesita liquidarla; si no la sabe, calcule con la tasa general, rotúlela "por confirmar" y repórtela aparte de los tributos (`liquidar.py --percepcion` ya la separa).

## Origen y acuerdos

- `convenios` trae una fila por país y acuerdo. Lectura de columnas:
  - `ARANCEL BASE/PREFERENCIAL` = `6%/0%` significa base 6 %, preferencial 0 %.
  - `PORCENTAJE LIBERADO ADV` = porcentaje del ad valorem que se libera: 100 % → paga 0; 32 % sobre base 25 % → paga 25 % × (1 − 0,32). Cuando el arancel general actual es menor que el resultado, aplica el menor.
  - `P.NALADISA` y `OBSERVACION` restringen la fila a una mercancía específica o a un contingente.
  - `FECHA DE VIGENCIA` con rango de un año indica cronograma de desgravación: el próximo año cambia.
- Perú tiene acuerdos, entre otros, con la CAN, Alianza del Pacífico, Mercosur, Chile, México, EE. UU., Canadá, Unión Europea, Reino Unido, AELC, **China**, Corea, Japón, Singapur, Australia, CPTPP, Hong Kong, y varios de Centroamérica. A diferencia de Colombia, **sí hay TLC con China**: revise siempre la fila.
- Para usar el preferencial: mercancía originaria según el acuerdo, certificado o declaración de origen válidos y transporte directo. Sin eso, aplica el ad valorem general.
- Los nombres de país vienen truncados a 10 caracteres (`PAISES BAJ`, `REINO UNID`, `NEW ZEALAN`, `EE.UU.`). El filtro `--pais` lo maneja, pero revise `convenios_paises_disponibles` si no devuelve filas.

## Requisitos no tributarios

- `restricciones`: mercancías restringidas, con la entidad que controla (DIGESA para alimentos industrializados, DIGEMID para productos farmacéuticos y dietéticos, SENASA para productos agropecuarios, SANIPES, PRODUCE, MTC, etc.) y la base legal. Una subpartida puede listar varias descripciones: aplique la que corresponde a la mercancía concreta.
- `descripciones_minimas`: los datos que la declaración (DAM) debe llevar para esa subpartida. Úselos como lista de lo que hay que pedirle al proveedor.
- Prohibiciones de ingreso y exoneración de inspección aparecen al final de `restricciones`.

## Otros cargos a tener presentes

Fuera de los tributos de la subpartida pueden aplicar la tasa de despacho aduanero y, para ciertos productos, el impuesto al rodaje. No son parte de la consulta arancelaria por subpartida salvo el rodaje, que sí aparece en `medidas_impositivas`.

## Precedentes

`sunat_arancel.py resoluciones <palabra o subpartida>` devuelve mercancías concretas ya clasificadas por SUNAT, con número de resolución y fecha. Busque por la subpartida candidata: es lo que da precedentes pertinentes. La búsqueda por texto es por subcadena en todo el arancel (TAPA devuelve también ETAPA) y sirve solo como último recurso, con una palabra poco común.

## Si necesita ir a la fuente manualmente

Portal: http://www.aduanet.gob.pe/itarancel/arancelS01Alias → digitar la subpartida nacional de 10 dígitos → "Consultar". Convenios, restricciones y descripciones mínimas abren desde los botones del detalle.
