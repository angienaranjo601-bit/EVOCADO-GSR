# EVOCADO GSR
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21863209.svg)](https://doi.org/10.5281/zenodo.21863209)

**Versión 1.0.0**

Aplicación de escritorio en Python para procesar señales de actividad
electrodérmica (EDA/GSR) sincronizadas con una señal fisiológica cardíaca
(ECG, PPG o pulso) o con un canal binario que represente ciclos cardíacos.
Calcula diferencias consecutivas de conductancia, normalizaciones Z,
Promedio Activado por Pico (Peak-Triggered Average, PTA) y frecuencia
cardíaca instantánea.

## Autores y afiliación

- Angie Sidney Naranjo Garcia
- Carlos Arturo Conde Cotes

Universidad Industrial de Santander — Grupo Neurociencias y Comportamiento
UIS–UPB.

## Funcionalidades

- Lectura de archivos TXT y CSV separados por tabulación, punto y coma o coma.
- Compatibilidad con punto o coma decimal y exportaciones de BIOPAC/AcqKnowledge.
- Selección independiente de la columna EDA y del canal sincronizador.
- Detección de picos analógicos o flancos ascendentes de señales binarias.
- Filtros Butterworth de paso bajo, paso alto y paso banda, aplicados en fase
  cero con secciones de segundo orden.
- Filtro notch configurable, por ejemplo 50 o 60 Hz.
- Ventanas PTA pre/post sincronizador y resolución temporal configurables.
- Cálculo de frecuencia cardíaca instantánea a partir de intervalos entre picos.
- Comparaciones de EDA por intervalos de frecuencia cardíaca.
- Exportación a CSV, Excel y figuras PNG a 300 DPI.
- Registro en Excel de parámetros, versiones, método aplicado y SHA-256 del
  archivo de entrada.

## Flujo metodológico

1. Se seleccionan dos columnas diferentes: EDA y sincronizador cardíaco.
2. Opcionalmente se filtran las señales.
3. Se detectan picos del canal cardíaco o flancos de subida del canal binario.
4. Para cada pico se extrae una ventana de EDA. Las ventanas que exceden los
   límites del registro se conservan como no válidas en la exportación, pero no
   participan en los cálculos.
5. Se calculan diferencias consecutivas:

   `ΔEDA(j) = EDA(t[j]) - EDA(t[j-1])`

6. Las diferencias pueden normalizarse mediante uno de estos métodos:

   - **Z por pico:** media y desviación estándar de cada ventana individual.
   - **Z global:** media y desviación estándar de todas las diferencias de las
     ventanas válidas.
   - **Z por ventana temporal:** media y desviación estándar entre picos para
     cada posición temporal.
   - **Z-mediana por pico:** mediana y desviación absoluta mediana (MAD) de cada
     ventana individual.
   - **Z-mediana global:** mediana y MAD de todas las diferencias válidas.

   Para los métodos robustos puede aplicarse `MAD × 1.4826`, lo cual permite
   compararlo con la desviación estándar bajo el supuesto de normalidad.

7. Se calcula el promedio y error estándar del PTA, así como el acumulado de las
   diferencias Z.
8. La frecuencia cardíaca de cada pico se calcula como:

   `FC = 60 × frecuencia_de_muestreo / intervalo_en_muestras`

### Nota sobre Z por ventana temporal

Al centrar cada posición temporal con su propia media, el promedio global de
cada ventana Z tiende a cero por construcción. Este método se mantiene para
comparar subconjuntos de picos, por ejemplo grupos definidos por frecuencia
cardíaca; no debe interpretarse como una curva PTA global con amplitud distinta
de cero.

## Requisitos

- Python 3.11 o posterior.
- Sistemas probados: macOS. La aplicación también utiliza componentes
  multiplataforma de Python, PyQt5 y Matplotlib.
- Dependencias indicadas en `requirements.txt`.

La versión 1.0.0 fue verificada con Python 3.14.6 y las versiones exactas
incluidas en `requirements.txt`.

## Instalación

### Método manual — macOS, Linux o Windows

```bash
python3 -m venv .venv
```

Activar el entorno:

```bash
# macOS o Linux
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

Instalar dependencias y ejecutar:

```bash
python -m pip install -r requirements.txt
python evocado_gsr_app.py
```

### Iniciador de macOS

El archivo `iniciar_EVOCADO_GSR.command` crea automáticamente un entorno
`.venv`, instala las dependencias si faltan y abre la aplicación:

```bash
chmod +x iniciar_EVOCADO_GSR.command
./iniciar_EVOCADO_GSR.command
```

También puede abrirse con doble clic desde Finder.

## Formato de entrada

El archivo debe contener por lo menos dos columnas numéricas y no puede tener
valores ausentes o infinitos en las columnas seleccionadas. Ejemplo con
tabulación:

```text
EDA\tPulso
0.523\t1.234
0.525\t1.456
0.527\t1.102
```

También se aceptan archivos como:

```text
EDA;Pulso
0,523;1,234
0,525;1,456
```

La frecuencia de muestreo debe configurarse antes de cargar el archivo. Si se
modifica posteriormente, deben detectarse nuevamente los picos.

## Uso

1. Indicar la frecuencia de muestreo en Hz.
2. Seleccionar **Cargar archivo** y asignar las columnas EDA y sincronizador.
3. Revisar visualmente las señales.
4. Aplicar filtros únicamente cuando el protocolo lo justifique. Las frecuencias
   de corte deben ser menores que la frecuencia de Nyquist.
5. Ajustar distancia y prominencia, y seleccionar **Detectar picos**.
6. Configurar ventana, resolución y método Z; seleccionar **Calcular PTA**.
7. Opcionalmente calcular los análisis FC–EDA.
8. Exportar CSV, Excel o figuras.

Si el sincronizador es binario, sus flancos deben corresponder a ciclos
cardíacos para interpretar los intervalos como frecuencia cardíaca.

## Contenido de la exportación Excel

- `PTA_Resumen`: estadísticos de diferencias y acumulados.
- `ZDif_Por_Pico`: diferencias Z individuales y validez de cada ventana.
- `ZAcu_Por_Pico`: acumulados Z individuales.
- `EDA_Crudo_Por_Pico`: valores EDA extraídos.
- `EDA_Norm_Por_Pico`: EDA desplazada al mínimo global.
- `Diferencias_Por_Pico`: diferencias consecutivas antes de normalización Z.
- `FC_Por_Pico`: frecuencia cardíaca instantánea.
- `FC_vs_EDA`: resultados agrupados, si fueron calculados.
- `Info_Analisis`: versión, archivo, SHA-256, parámetros, método y dependencias.

En la prueba de Shapiro–Wilk, “No se rechaza H0” no demuestra normalidad; solo
indica que la prueba no encontró evidencia suficiente para rechazarla con el
umbral empleado (`p > 0.05`).

## Pruebas

Las pruebas automatizadas no necesitan datos de participantes:

```bash
python -m unittest discover -s tests -v
```

## Reproducibilidad y protección de datos

- Registre la frecuencia de muestreo y todos los parámetros utilizados.
- Conserve el archivo Excel exportado junto con el resultado científico.
- Verifique el SHA-256 para identificar exactamente el archivo procesado.
- No publique registros fisiológicos identificables, datos clínicos ni
  información de participantes sin autorización ética y anonimización adecuada.
- Use señales sintéticas o datos explícitamente autorizados en ejemplos públicos.

## Citación y DOI

Para citar el proyecto y acceder siempre a su versión más reciente:

Naranjo Garcia, Angie Sidney, & Conde Cotes, Carlos Arturo. (2026).
*EVOCADO GSR: análisis de conductancia electrodérmica sincronizada con
señales cardíacas*. Zenodo.
https://doi.org/10.5281/zenodo.21863209

Para citar específicamente la versión 1.0.0:

https://doi.org/10.5281/zenodo.21863210

## Licencia

EVOCADO GSR se distribuye bajo **PolyForm Noncommercial License 1.0.0**.
Se permite su uso, modificación y distribución para investigación, educación y
otros propósitos no comerciales conforme al texto de `LICENSE`.

El uso comercial, la incorporación en productos o servicios comerciales y la
venta del software requieren una licencia escrita independiente otorgada por
ambos titulares de los derechos de autor. Debido a esta restricción, EVOCADO GSR
es software con código disponible para uso no comercial, no software de código
abierto según la definición de la Open Source Initiative.

## Alcance

EVOCADO GSR es software de investigación. No es un dispositivo médico ni debe
utilizarse para diagnóstico, tratamiento o decisiones clínicas sin validación
independiente y los permisos regulatorios correspondientes.
