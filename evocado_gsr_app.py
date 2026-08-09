"""
╔═══════════════════════════════════════════════════════════════════════════════╗
║                         EVOCADO GSR - ANÁLISIS EDA/PULSO                      ║
║                    Aplicación Interactiva con Interfaz Gráfica                ║
╠═══════════════════════════════════════════════════════════════════════════════╣
║  Características:                                                              ║
║  • Carga de archivos TXT/CSV con señales EDA y Pulso                          ║
║  • SELECCIÓN DE COLUMNAS personalizada                                        ║
║  • Filtrado de señales (paso bajo, paso alto, paso banda)                     ║
║  • Detección automática de picos con parámetros ajustables                    ║
║  • Análisis PTA (Peak-Triggered Average / Promedio Activado por Pico)         ║
║  • Visualización interactiva en tiempo real                                   ║
║  • Exportación de resultados (CSV, Excel, Figuras)                            ║
╚═══════════════════════════════════════════════════════════════════════════════╝

Dependencias:
    pip install numpy scipy matplotlib PyQt5 pandas openpyxl

Uso:
    python evocado_gsr_app.py
"""

import hashlib
import platform
import sys
from importlib.metadata import PackageNotFoundError, version as package_version
import numpy as np
from scipy import signal
from scipy.signal import find_peaks, butter, filtfilt, iirnotch
from scipy.stats import shapiro
import pandas as pd
from pathlib import Path

# Importaciones de PyQt5
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGroupBox, QLabel, QPushButton, QSpinBox, QDoubleSpinBox,
    QComboBox, QFileDialog, QTabWidget, QStatusBar,
    QMessageBox, QCheckBox, QFrame, QGridLayout,
    QLineEdit, QSizePolicy, QDialog, QDialogButtonBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QScrollArea
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QColor

# Matplotlib con backend Qt5
import matplotlib
matplotlib.use('Qt5Agg')
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure


__version__ = "1.0.0"
__authors__ = (
    "Angie Sidney Naranjo Garcia; Carlos Arturo Conde Cotes"
)
__affiliation__ = (
    "Universidad Industrial de Santander - "
    "Grupo Neurociencias y Comportamiento UIS - UPB"
)


def obtener_versiones_dependencias():
    """Devuelve las versiones relevantes para documentar la reproducibilidad."""
    versiones = {}
    for paquete in ("numpy", "scipy", "pandas", "matplotlib", "PyQt5", "openpyxl"):
        try:
            versiones[paquete] = package_version(paquete)
        except PackageNotFoundError:
            versiones[paquete] = "no instalada"
    return versiones


def calcular_sha256(filepath):
    """Calcula el SHA-256 del archivo de entrada sin cargarlo entero en memoria."""
    digest = hashlib.sha256()
    with open(filepath, "rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


# =============================================================================
# DIÁLOGO PARA SELECCIONAR COLUMNAS
# =============================================================================
class ColumnSelectorDialog(QDialog):
    """Diálogo para seleccionar qué columnas usar como EDA y Pulso."""
    
    def __init__(self, data, headers=None, parent=None, etiquetas_marcador=None):
        super().__init__(parent)
        self.data = data
        self.headers = headers
        self.col_eda = 0
        self.col_pulso = 1
        self.etiquetas_marcador = etiquetas_marcador or []
        self.init_ui()
        
    def init_ui(self):
        self.setWindowTitle("Seleccionar Columnas")
        self.setMinimumWidth(620)
        self.setMinimumHeight(420)
        
        layout = QVBoxLayout(self)
        
        # Instrucciones
        instructions = QLabel(
            "Tu archivo tiene múltiples columnas. Selecciona cuáles usar:\n"
            "• EDA: Señal de conductancia de la piel (GSR)\n"
            "• Pulso: Señal cardíaca (PPG, ECG, etc.)"
        )
        instructions.setStyleSheet("color: #a6adc8; margin-bottom: 6px;")
        layout.addWidget(instructions)

        # Panel de marcadores detectados (si hay)
        if self.etiquetas_marcador:
            marcador_frame = QFrame()
            marcador_frame.setStyleSheet(
                "QFrame { background-color: #1e3a2e; border: 1px solid #40a060; "
                "border-radius: 6px; padding: 4px; }"
            )
            marcador_layout = QHBoxLayout(marcador_frame)
            marcador_layout.setContentsMargins(10, 6, 10, 6)
            icono = QLabel("🏷️")
            icono.setStyleSheet("font-size: 16px; border: none;")
            marcador_layout.addWidget(icono)
            etqs = "  |  ".join(self.etiquetas_marcador)
            texto_marcador = QLabel(
                f"<b>Marcadores de eventos detectados:</b>  {etqs}\n"
                f"Se cargarán automáticamente como sincronizadores."
            )
            texto_marcador.setStyleSheet("color: #a6e3a1; border: none;")
            texto_marcador.setWordWrap(True)
            marcador_layout.addWidget(texto_marcador, 1)
            layout.addWidget(marcador_frame)
        
        # Vista previa de datos
        preview_label = QLabel("Vista previa de las primeras 10 filas:")
        preview_label.setStyleSheet("color: #cdd6f4; font-weight: bold;")
        layout.addWidget(preview_label)
        
        # Tabla de vista previa
        self.table = QTableWidget()
        self.table.setRowCount(min(10, self.data.shape[0]))
        self.table.setColumnCount(self.data.shape[1])
        
        # Configurar encabezados
        if self.headers is not None:
            self.table.setHorizontalHeaderLabels(self.headers)
        else:
            headers = [f"Col {i}" for i in range(self.data.shape[1])]
            self.table.setHorizontalHeaderLabels(headers)
        
        # Llenar tabla con datos
        for i in range(min(10, self.data.shape[0])):
            for j in range(self.data.shape[1]):
                item = QTableWidgetItem(f"{self.data[i, j]:.4f}")
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(i, j, item)
        
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setMaximumHeight(250)
        layout.addWidget(self.table)
        
        # Selectores de columnas
        selector_layout = QHBoxLayout()

        # --- Autodetectar columnas por nombre ---
        def _best_col(keywords, n_cols, headers, default):
            if headers:
                for kw in keywords:
                    for i, h in enumerate(headers):
                        if kw in h.lower():
                            return i
            return default

        default_eda = _best_col(
            ['conductancia', 'gsr', 'eda', 'sc', 'skin'], self.data.shape[1], self.headers, 0)
        default_pulso = _best_col(
            ['pulso', 'ppg', 'ecg', 'electrocardiograma', 'cardiograma', 'pulse', 'heart'],
            self.data.shape[1], self.headers, min(1, self.data.shape[1] - 1))
        # Si ambos quedaron en el mismo índice, usar defaults 0 y 1
        if default_eda == default_pulso:
            default_eda, default_pulso = 0, min(1, self.data.shape[1] - 1)

        # Selector EDA
        eda_group = QGroupBox("Columna EDA (Conductancia)")
        eda_layout = QVBoxLayout()
        self.combo_eda = QComboBox()
        for i in range(self.data.shape[1]):
            if self.headers is not None:
                self.combo_eda.addItem(f"{i}: {self.headers[i]}")
            else:
                self.combo_eda.addItem(f"Columna {i}")
        self.combo_eda.setCurrentIndex(default_eda)
        self.combo_eda.currentIndexChanged.connect(self.update_preview)
        eda_layout.addWidget(self.combo_eda)
        eda_group.setLayout(eda_layout)
        selector_layout.addWidget(eda_group)

        # Selector Pulso
        pulso_group = QGroupBox("Columna Pulso (PPG/ECG)")
        pulso_layout = QVBoxLayout()
        self.combo_pulso = QComboBox()
        for i in range(self.data.shape[1]):
            if self.headers is not None:
                self.combo_pulso.addItem(f"{i}: {self.headers[i]}")
            else:
                self.combo_pulso.addItem(f"Columna {i}")
        self.combo_pulso.setCurrentIndex(default_pulso)
        self.combo_pulso.currentIndexChanged.connect(self.update_preview)
        pulso_layout.addWidget(self.combo_pulso)
        pulso_group.setLayout(pulso_layout)
        selector_layout.addWidget(pulso_group)
        
        layout.addLayout(selector_layout)
        
        # Mini vista previa de las señales seleccionadas
        self.preview_canvas = FigureCanvas(Figure(figsize=(8, 2)))
        self.preview_canvas.figure.set_facecolor('#1e1e2e')
        layout.addWidget(self.preview_canvas)
        
        # Botones
        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        
        # Aplicar estilo
        self.setStyleSheet("""
            QDialog {
                background-color: #1e1e2e;
                color: #cdd6f4;
            }
            QGroupBox {
                font-weight: bold;
                border: 1px solid #45475a;
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 10px;
                color: #cdd6f4;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
            QComboBox {
                background-color: #313244;
                border: 1px solid #45475a;
                border-radius: 4px;
                padding: 8px;
                color: #cdd6f4;
                min-height: 20px;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QTableWidget {
                background-color: #313244;
                border: 1px solid #45475a;
                border-radius: 4px;
                color: #cdd6f4;
                gridline-color: #45475a;
            }
            QTableWidget::item {
                padding: 4px;
            }
            QHeaderView::section {
                background-color: #45475a;
                color: #cdd6f4;
                padding: 6px;
                border: none;
                font-weight: bold;
            }
            QPushButton {
                background-color: #45475a;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                color: #cdd6f4;
            }
            QPushButton:hover {
                background-color: #585b70;
            }
        """)
        
        # Dibujar vista previa inicial
        self.update_preview()
        
    def update_preview(self):
        """Actualiza la vista previa de las señales seleccionadas."""
        self.preview_canvas.figure.clear()
        ax = self.preview_canvas.figure.add_subplot(111)
        ax.set_facecolor('#1e1e2e')
        
        col_eda = self.combo_eda.currentIndex()
        col_pulso = self.combo_pulso.currentIndex()
        
        # Mostrar primeras 500 muestras
        n_samples = min(500, self.data.shape[0])
        x = np.arange(n_samples)
        
        # Normalizar para visualización
        eda = self.data[:n_samples, col_eda]
        pulso = self.data[:n_samples, col_pulso]
        
        eda_norm = (eda - np.min(eda)) / (np.max(eda) - np.min(eda) + 1e-10)
        pulso_norm = (pulso - np.min(pulso)) / (np.max(pulso) - np.min(pulso) + 1e-10)
        
        ax.plot(x, eda_norm, color='#a6e3a1', linewidth=0.8, label='EDA')
        ax.plot(x, pulso_norm + 1.2, color='#89b4fa', linewidth=0.8, label='Pulso')
        
        ax.set_xlim(0, n_samples)
        ax.set_ylim(-0.1, 2.5)
        ax.set_xlabel('Muestras', color='#a6adc8', fontsize=9)
        ax.tick_params(colors='#6c7086', labelsize=8)
        ax.legend(loc='upper right', facecolor='#1e1e2e', 
                  edgecolor='#45475a', labelcolor='#cdd6f4', fontsize=8)
        
        for spine in ax.spines.values():
            spine.set_color('#45475a')
        
        self.preview_canvas.figure.tight_layout()
        self.preview_canvas.draw()
        
        # Resaltar columnas seleccionadas en la tabla
        for j in range(self.data.shape[1]):
            for i in range(self.table.rowCount()):
                item = self.table.item(i, j)
                if item:
                    if j == col_eda:
                        item.setBackground(QColor('#2d4a3e'))
                    elif j == col_pulso:
                        item.setBackground(QColor('#2d3a4a'))
                    else:
                        item.setBackground(QColor('#313244'))
    
    def get_selected_columns(self):
        """Retorna las columnas seleccionadas."""
        return self.combo_eda.currentIndex(), self.combo_pulso.currentIndex()

    def accept(self):
        """Impide asignar la misma columna a EDA y al sincronizador."""
        if self.combo_eda.currentIndex() == self.combo_pulso.currentIndex():
            QMessageBox.warning(
                self,
                "Selección inválida",
                "Selecciona columnas diferentes para EDA y para la señal "
                "sincronizadora (ECG, pulso o marcador binario).",
            )
            return
        super().accept()


# =============================================================================
# CLASE PRINCIPAL DE PROCESAMIENTO
# =============================================================================
class SignalProcessor:
    """Clase para procesamiento de señales EDA y Pulso."""
    
    def __init__(self):
        self.reset()
        
    def reset(self):
        """Reinicia todos los datos."""
        self.fs = 1000
        self.data_raw = None
        self.eda_raw = None
        self.pulso_raw = None
        self.eda = None
        self.pulso = None
        self.tiempo = None
        self.picos_indices = None
        self.picos_valores = None
        self.z_diff_eda = None
        self.pta_promedio = None
        self.pta_ee = None
        self.tiempos_offset_ms = None
        self.valores_z_por_pico = None
        self.filtros_aplicados = []
        self.col_eda = 0
        self.col_pulso = 1
        self.headers = None
        self.col_marcador_texto = None
        self.marcadores_texto = {}
        self.marcadores_eventos = []
        self.etiquetas_marcador = []
        self.skip_header_biopac = 1
        self.modo_sincronizador = 'picos'
        self.fc_por_pico = None
        self.fc_eda_resultados = None
        self.eda_por_pico = None
        self.diff_por_pico = None
        self.tiempos_offset_ms_diff = None
        self.pta_acumulado = None
        self.pta_acumulado_ee = None
        self.acumulado_por_pico = None
        self.eda_por_pico_norm = None
        self.tiempo_absoluto = None
        self.archivo_entrada = None
        self.archivo_sha256 = None
        self.col_eda_nombre = None
        self.col_pulso_nombre = None
        self.num_picos_validos = 0
        self.num_picos_excluidos = 0
        self.ultimo_error_carga = None

    @staticmethod
    def _dataframe_a_numerico(dataframe):
        """Convierte punto o coma decimal de forma coherente y explícita."""
        return dataframe.apply(
            lambda columna: pd.to_numeric(
                columna.astype(str)
                .str.strip()
                .str.replace(',', '.', regex=False),
                errors='coerce',
            )
        )
        
    def cargar_datos_preview(self, filepath, delimiter='\t', skip_header=1):
        """Carga datos para vista previa y selección de columnas.
        Compatible con archivos BIOPAC/AcqKnowledge:
        - Múltiples filas de metadata al inicio (Interval=, ChannelTitle=, etc.)
        - Fila de conteo de muestras numérica tras el encabezado de canales
        - Tabulación extra al final de cada línea de datos
        - Saltos de línea Windows (\\r\\n)
        - Columna extra de texto con marcadores de eventos (#* basal, #4 Event Marker)
        """
        try:
            self.ultimo_error_carga = None
            import pandas as pd

            # --- Leer y limpiar líneas ---
            with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
                raw_lines = []
                for indice, linea in enumerate(f):
                    raw_lines.append(linea)
                    if indice >= 49:
                        break

            lines_clean = []
            for ln in raw_lines:
                ln = ln.replace('\r', '').strip()
                # Conservar la posición de líneas vacías para que skiprows siga
                # correspondiendo al archivo original.
                lines_clean.append(ln)

            if not any(lines_clean):
                return False, None, None, None

            # --- Detectar delimitador por la mayor estructura de columnas ---
            conteos_delimitador = {
                candidato: max(
                    (ln.count(candidato) for ln in lines_clean[:20] if ln),
                    default=0,
                )
                for candidato in ('\t', ';', ',')
            }
            # Tab y punto y coma tienen prioridad porque la coma también puede
            # ser separador decimal.
            for candidato in ('\t', ';', ','):
                if conteos_delimitador[candidato] > 0:
                    delimiter = candidato
                    break

            # --- Detectar encabezados y filas a saltar ---
            # BIOPAC exporta varias filas de metadata con formato "Clave=\tvalor"
            # La fila de nombres de canal contiene "ChannelTitle=" o simplemente
            # nombres de canal sin "=" y sin ser todos numéricos.
            headers = None
            headers_all = None   # encabezados incluyendo col tiempo y col marcador
            skip_header = 0
            for i, ln in enumerate(lines_clean[:15]):
                parts = [p.strip() for p in ln.split(delimiter)]
                parts = [p for p in parts if p]
                if not parts:
                    continue

                # Detectar fila ChannelTitle de BIOPAC
                if parts[0].startswith('ChannelTitle=') or parts[0].startswith('ChannelTitle\t'):
                    # El primer elemento es "ChannelTitle=", el resto son nombres de canal
                    channel_names = [p for p in parts[1:] if p]
                    headers_all = channel_names
                    skip_header = i + 1
                    continue

                # Detectar otras filas de metadata BIOPAC (contienen "=")
                if '=' in parts[0] and not self._is_number(parts[0]):
                    skip_header = i + 1
                    continue

                # Fila completamente numérica: ¿metadata de conteo de muestras?
                try:
                    vals = [float(p) for p in parts if p]
                    if vals:
                        all_equal = len(set(vals)) == 1
                        all_large = all(abs(v) > 10000 for v in vals)
                        # BIOPAC puede incluir una fila de conteos repetidos y grandes.
                        # Una muestra fisiológica válida como 0,0 NO es metadata.
                        if all_equal and all_large:
                            skip_header = i + 1
                            continue
                except:
                    pass

                # ¿Fila de encabezado de columnas sin "="?
                if any(not self._is_number(p) for p in parts):
                    headers_all = parts
                    skip_header = i + 1
                    continue

                # Primera fila de datos reales → parar
                break

            # --- Detectar número máximo de columnas en el archivo ---
            # Algunas filas tienen una columna extra con texto de marcador de evento.
            # Para no perderlas con on_bad_lines='skip', pre-detectamos el máximo
            # de columnas y leemos con names=range(max_cols).
            max_cols = 0
            # Los marcadores pueden aparecer en cualquier lugar: una sola pasada
            # completa determina el número máximo real de columnas.
            with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
                for idx, ln in enumerate(f):
                    if idx < skip_header:
                        continue
                    n = len(ln.rstrip('\r\n').split(delimiter))
                    if n > max_cols:
                        max_cols = n
            max_cols = max(max_cols, 1)

            # --- Cargar datos como texto con número fijo de columnas ---
            df_raw = pd.read_csv(
                filepath,
                sep=delimiter,
                skiprows=skip_header,
                header=None,
                names=range(max_cols),
                encoding='utf-8',
                encoding_errors='replace',
                engine='python',
                dtype=str,
                on_bad_lines='warn'
            )
            df_raw = df_raw.dropna(axis=1, how='all')

            # --- Identificar columna de marcadores de texto ---
            # Es la columna que en ALGUNAS filas tiene texto no numérico
            self.col_marcador_texto = None
            self.marcadores_texto = {}   # {indice_fila: texto_marcador}

            n_cols_raw = df_raw.shape[1]
            candidatos_marcador = []
            for col_idx in range(n_cols_raw):
                col_vals = df_raw.iloc[:, col_idx].fillna('').astype(str)
                no_vacios = col_vals[col_vals.str.strip() != '']
                texto_encontrado = col_vals[
                    col_vals.apply(lambda v: bool(v.strip()) and not self._is_number(v.strip()))
                ]
                n_num = no_vacios.apply(lambda v: self._is_number(v.strip())).sum()
                proporcion_numerica = n_num / max(len(no_vacios), 1)
                if len(texto_encontrado) > 0 and proporcion_numerica <= 0.2:
                    candidatos_marcador.append(
                        (proporcion_numerica, col_idx, texto_encontrado)
                    )

            if candidatos_marcador:
                _, col_idx, texto_encontrado = min(candidatos_marcador)
                self.col_marcador_texto = col_idx
                for row_idx, txt in texto_encontrado.items():
                    self.marcadores_texto[int(row_idx)] = txt.strip()

            # --- Separar columnas numéricas de la columna de texto ---
            numeric_col_indices = []
            for col_idx in range(n_cols_raw):
                if col_idx == self.col_marcador_texto:
                    continue
                col_vals = df_raw.iloc[:, col_idx].fillna('').astype(str)
                no_vacios = col_vals[col_vals.str.strip() != '']
                # Considerar numérica si al menos el 80% de valores son numéricos
                n_num = no_vacios.apply(lambda v: self._is_number(v.strip())).sum()
                if n_num / max(len(no_vacios), 1) >= 0.8:
                    numeric_col_indices.append(col_idx)

            df_num = df_raw.iloc[:, numeric_col_indices].copy()
            df_num = self._dataframe_a_numerico(df_num)
            df_num = df_num.dropna(how='all')

            # Eliminar filas de metadata restantes (todos valores iguales y > 10000)
            if df_num.shape[0] > 0:
                mask_meta = (df_num.nunique(axis=1) == 1) & (df_num.iloc[:, 0].abs() > 10000)
                df_num = df_num[~mask_meta]

            # --- Detectar y excluir columna de TIEMPO ---
            # La columna de tiempo BIOPAC tiene valores crecientes con paso constante
            # y muy distinto rango del de las señales fisiológicas.
            col_tiempo_local = None
            self.tiempo_absoluto = None
            if df_num.shape[1] > 2:
                primera_col = df_num.iloc[:, 0].dropna().values
                if len(primera_col) > 100:
                    diffs = np.diff(primera_col[:500])
                    diffs_pos = diffs[diffs > 0]
                    if len(diffs_pos) > 0:
                        es_monotono = (diffs >= -1e-6).mean() > 0.98
                        paso_constante = np.std(diffs_pos) / (np.mean(diffs_pos) + 1e-12) < 0.05
                        if es_monotono and paso_constante:
                            col_tiempo_local = 0
                            self.tiempo_absoluto = df_num.iloc[:, 0].values
                            df_num = df_num.iloc[:, 1:]  # excluir col tiempo

            data = df_num.values.astype(float)
            if data.ndim == 1:
                data = data.reshape(-1, 1)

            # --- Construir lista de nombres de columnas numéricas ---
            # headers_all viene de ChannelTitle= y NO incluye el tiempo
            # (BIOPAC pone solo los canales en ChannelTitle)
            # numeric_col_indices incluye la col tiempo si existía en df_raw.
            # Después de excluir col_tiempo_local, los headers deben alinearse.
            if headers_all:
                # headers_all tiene exactamente los nombres de los canales de BIOPAC
                # (sin incluir tiempo). Puede tener menos entradas que numeric_col_indices.
                h_canales = list(headers_all)
                if col_tiempo_local is not None:
                    # col tiempo fue excluida de data → headers_all ya es la alineación correcta
                    headers = h_canales[:data.shape[1]]
                else:
                    headers = h_canales[:data.shape[1]]
                while len(headers) < data.shape[1]:
                    headers.append(f"Col {len(headers)}")
            else:
                headers = [f"Col {i}" for i in range(data.shape[1])]

            # Guardar nombres de marcadores únicos para el diálogo
            etiquetas_unicas = sorted(set(self.marcadores_texto.values()))
            self.etiquetas_marcador = etiquetas_unicas
            self.skip_header_biopac = skip_header   # guardar para usar en cargar_datos
            self.headers = headers

            return True, data, headers, delimiter

        except Exception as e:
            self.ultimo_error_carga = str(e)
            return False, None, None, None
    
    def _is_number(self, s):
        """Verifica si un string es un número."""
        try:
            float(s.replace(',', '.'))
            return True
        except:
            return False
    
    def cargar_datos(self, filepath, delimiter='\t', skip_header=1,
                     col_eda=0, col_pulso=1):
        """Carga datos desde archivo. Usa pandas para robustez con archivos BIOPAC.
        Conserva marcadores de texto como sincronizadores de eventos."""
        try:
            import pandas as pd

            # Detectar número máximo de columnas (para no perder filas con col extra de texto)
            max_cols = 0
            with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
                for idx, ln in enumerate(f):
                    if idx < skip_header:
                        continue
                    n = len(ln.rstrip('\r\n').split(delimiter))
                    if n > max_cols:
                        max_cols = n
            max_cols = max(max_cols, 1)

            df_raw = pd.read_csv(
                filepath,
                sep=delimiter,
                skiprows=skip_header,
                header=None,
                names=range(max_cols),
                encoding='utf-8',
                encoding_errors='replace',
                engine='python',
                dtype=str,
                on_bad_lines='warn'
            )
            df_raw = df_raw.dropna(axis=1, how='all')

            # Separar columna de texto (marcadores) de columnas numéricas
            col_marcador = getattr(self, 'col_marcador_texto', None)
            numeric_col_indices = []
            for c in range(df_raw.shape[1]):
                if c == col_marcador:
                    continue
                col_vals = df_raw.iloc[:, c].fillna('')
                n_num = col_vals.apply(lambda v: self._is_number(str(v).strip())).sum()
                if n_num / max(len(col_vals), 1) > 0.8:
                    numeric_col_indices.append(c)

            df_num = df_raw.iloc[:, numeric_col_indices].copy()
            df_num = self._dataframe_a_numerico(df_num)
            df_num = df_num.dropna(how='all')

            # Eliminar filas de metadata residuales
            if df_num.shape[0] > 0:
                mask_meta = (df_num.nunique(axis=1) == 1) & (df_num.iloc[:, 0].abs() > 10000)
                df_num = df_num[~mask_meta]
                df_num = df_num.reset_index(drop=True)

            # Excluir columna de tiempo si fue detectada en cargar_datos_preview
            if getattr(self, 'tiempo_absoluto', None) is not None and df_num.shape[1] > 2:
                primera_col = df_num.iloc[:, 0].dropna().values
                if len(primera_col) > 100:
                    diffs = np.diff(primera_col[:500])
                    diffs_pos = diffs[diffs > 0]
                    if len(diffs_pos) > 0:
                        es_monotono = (diffs >= -1e-6).mean() > 0.98
                        paso_constante = np.std(diffs_pos) / (np.mean(diffs_pos) + 1e-12) < 0.05
                        if es_monotono and paso_constante:
                            self.tiempo_absoluto = df_num.iloc[:, 0].values
                            df_num = df_num.iloc[:, 1:].reset_index(drop=True)

            data = df_num.values.astype(float)

            if data.ndim != 2 or data.shape[0] == 0 or data.shape[1] < 2:
                raise ValueError("El archivo debe tener al menos 2 columnas numéricas")
            if col_eda == col_pulso:
                raise ValueError("EDA y el sincronizador deben usar columnas diferentes")
            if not (0 <= col_eda < data.shape[1]) or not (0 <= col_pulso < data.shape[1]):
                raise ValueError("La selección de columnas está fuera del rango disponible")

            eda_seleccionada = data[:, col_eda]
            pulso_seleccionado = data[:, col_pulso]
            n_eda_invalidos = int(np.sum(~np.isfinite(eda_seleccionada)))
            n_pulso_invalidos = int(np.sum(~np.isfinite(pulso_seleccionado)))
            if n_eda_invalidos or n_pulso_invalidos:
                raise ValueError(
                    "Las columnas seleccionadas contienen valores ausentes o no finitos "
                    f"(EDA: {n_eda_invalidos}; sincronizador: {n_pulso_invalidos}). "
                    "Corrige esos valores antes de analizar para evitar imputaciones ocultas."
                )

            self.data_raw = data
            self.col_eda = col_eda
            self.col_pulso = col_pulso
            self.eda_raw = eda_seleccionada.copy()
            self.pulso_raw = pulso_seleccionado.copy()
            self.eda = self.eda_raw.copy()
            self.pulso = self.pulso_raw.copy()
            self.archivo_entrada = str(Path(filepath).name)
            self.archivo_sha256 = calcular_sha256(filepath)
            if self.headers and len(self.headers) > max(col_eda, col_pulso):
                self.col_eda_nombre = self.headers[col_eda]
                self.col_pulso_nombre = self.headers[col_pulso]
            else:
                self.col_eda_nombre = f"Col {col_eda}"
                self.col_pulso_nombre = f"Col {col_pulso}"

            n = len(self.eda)
            self.tiempo = np.arange(n) / self.fs

            # --- Construir tabla de marcadores con tiempo real ---
            # Los índices de marcadores_texto corresponden al df_raw antes del reset;
            # necesitamos mapearlos a índices de df_num (filas de datos válidas).
            marcadores_raw = getattr(self, 'marcadores_texto', {})
            self.marcadores_eventos = []   # lista de dicts {tiempo_s, etiqueta}
            if marcadores_raw and n > 0:
                # Construir mapa de fila_raw → fila_data usando los mismos filtros
                df_check = df_raw.iloc[:, numeric_col_indices].copy()
                df_check = self._dataframe_a_numerico(df_check)
                validas_mask = ~df_check.isna().all(axis=1)
                if df_num.shape[0] > 0:
                    meta_vals = df_check[validas_mask]
                    meta_mask = (meta_vals.nunique(axis=1) == 1) & (meta_vals.iloc[:, 0].abs() > 10000)
                    filas_validas = validas_mask[validas_mask].index[~meta_mask].tolist()
                else:
                    filas_validas = []

                for raw_idx, etiqueta in sorted(marcadores_raw.items()):
                    # Encontrar posición de raw_idx en filas_validas
                    try:
                        pos = filas_validas.index(raw_idx)
                        tiempo_s = pos / self.fs
                        self.marcadores_eventos.append({
                            'tiempo_s': tiempo_s,
                            'indice': pos,
                            'etiqueta': etiqueta
                        })
                    except ValueError:
                        pass

            n_marcadores = len(self.marcadores_eventos)
            msg = f"Datos cargados: {n:,} muestras, {self.tiempo[-1]:.1f} s"
            if n_marcadores:
                etiquetas = sorted(set(m['etiqueta'] for m in self.marcadores_eventos))
                msg += f" | {n_marcadores} marcadores: {', '.join(etiquetas)}"
            return True, msg

        except Exception as e:
            return False, f"Error: {str(e)}"
    
    def normalizar(self):
        """Normaliza las señales restando el mínimo."""
        if self.eda is not None:
            self.eda = self.eda - np.min(self.eda)
        if self.pulso is not None:
            self.pulso = self.pulso - np.min(self.pulso)

    def _validar_filtro(self, senal, order=1):
        """Valida datos y parámetros básicos antes del filtrado."""
        if self.fs <= 0:
            raise ValueError("La frecuencia de muestreo debe ser mayor que cero")
        if order < 1:
            raise ValueError("El orden del filtro debe ser al menos 1")
        if senal is None or len(senal) < 4:
            raise ValueError("La señal es demasiado corta para filtrar")
        if not np.all(np.isfinite(senal)):
            raise ValueError("La señal contiene NaN o valores infinitos")
        return self.fs / 2
            
    def filtro_paso_bajo(self, senal, cutoff, order=4):
        """Aplica filtro paso bajo Butterworth."""
        nyq = self._validar_filtro(senal, order)
        if not 0 < cutoff < nyq:
            raise ValueError(f"El corte debe estar entre 0 y Nyquist ({nyq:g} Hz)")
        sos = butter(order, cutoff, btype='low', fs=self.fs, output='sos')
        return signal.sosfiltfilt(sos, senal)
    
    def filtro_paso_alto(self, senal, cutoff, order=4):
        """Aplica filtro paso alto Butterworth."""
        nyq = self._validar_filtro(senal, order)
        if not 0 < cutoff < nyq:
            raise ValueError(f"El corte debe estar entre 0 y Nyquist ({nyq:g} Hz)")
        sos = butter(order, cutoff, btype='high', fs=self.fs, output='sos')
        return signal.sosfiltfilt(sos, senal)
    
    def filtro_paso_banda(self, senal, low_cutoff, high_cutoff, order=4):
        """Aplica filtro paso banda Butterworth."""
        nyq = self._validar_filtro(senal, order)
        if not 0 < low_cutoff < high_cutoff < nyq:
            raise ValueError(
                f"Se requiere 0 < corte bajo < corte alto < Nyquist ({nyq:g} Hz)"
            )
        sos = butter(
            order,
            [low_cutoff, high_cutoff],
            btype='band',
            fs=self.fs,
            output='sos',
        )
        return signal.sosfiltfilt(sos, senal)
    
    def filtro_notch(self, senal, freq=50, Q=30):
        """Aplica filtro notch para eliminar ruido de línea eléctrica."""
        nyq = self._validar_filtro(senal)
        if not 0 < freq < nyq:
            raise ValueError(
                f"La frecuencia notch debe estar entre 0 y Nyquist ({nyq:g} Hz)"
            )
        if Q <= 0:
            raise ValueError("El factor Q debe ser mayor que cero")
        b, a = iirnotch(freq, Q, self.fs)
        return filtfilt(b, a, senal)
    
    def aplicar_filtros(self, config_eda, config_pulso):
        """Aplica filtros de forma atómica: si uno falla, no altera las señales."""
        if self.eda_raw is None or self.pulso_raw is None:
            raise ValueError("No hay señales cargadas")

        def aplicar_uno(senal, config, nombre):
            tipo = config['tipo']
            orden = config['order']
            if tipo == 'none':
                return senal, None
            if tipo == 'lowpass':
                corte = config['cutoff_high']
                return (
                    self.filtro_paso_bajo(senal, corte, orden),
                    f"{nombre}: Paso bajo {corte} Hz, orden {orden}",
                )
            if tipo == 'highpass':
                corte = config['cutoff_low']
                return (
                    self.filtro_paso_alto(senal, corte, orden),
                    f"{nombre}: Paso alto {corte} Hz, orden {orden}",
                )
            if tipo == 'bandpass':
                corte_bajo = config['cutoff_low']
                corte_alto = config['cutoff_high']
                return (
                    self.filtro_paso_banda(
                        senal, corte_bajo, corte_alto, orden
                    ),
                    f"{nombre}: Paso banda {corte_bajo}-{corte_alto} Hz, "
                    f"orden {orden}",
                )
            if tipo == 'notch':
                frecuencia = config['notch_freq']
                return (
                    self.filtro_notch(senal, frecuencia),
                    f"{nombre}: Notch {frecuencia} Hz, Q 30",
                )
            raise ValueError(f"Tipo de filtro no reconocido: {tipo}")

        eda_nueva, descripcion_eda = aplicar_uno(
            self.eda_raw.copy(), config_eda, "EDA"
        )
        pulso_nuevo, descripcion_pulso = aplicar_uno(
            self.pulso_raw.copy(), config_pulso, "Sincronizador"
        )

        eda_nueva = eda_nueva - np.min(eda_nueva)
        pulso_nuevo = pulso_nuevo - np.min(pulso_nuevo)
        filtros = [
            descripcion
            for descripcion in (descripcion_eda, descripcion_pulso)
            if descripcion is not None
        ]

        self.eda = eda_nueva
        self.pulso = pulso_nuevo
        self.filtros_aplicados = filtros
        return list(filtros)
    
    def detectar_picos(self, min_distance_ms=50, min_prominence=0.1, min_height=None):
        """Detecta picos en la señal de pulso, o flancos de subida si la señal es binaria (0/1)."""
        if self.pulso is None:
            return False, "No hay datos de pulso cargados"

        # --- Detectar si la señal es binaria (sincronizador 0/1) ---
        senal = self.pulso
        if not np.all(np.isfinite(senal)):
            return False, "La señal sincronizadora contiene NaN o valores infinitos"
        vals_unicos = np.unique(np.round(senal, 6))
        # Considerar binaria si tiene ≤ 3 valores distintos y rango ≤ 1.5
        rango = float(np.ptp(senal))
        es_binaria = 2 <= len(vals_unicos) <= 3 and 0 < rango <= 1.5

        if es_binaria:
            # Umbral adaptativo entre niveles: funciona con 0/1, 0/0.2, etc.
            umbral = (float(vals_unicos.min()) + float(vals_unicos.max())) / 2
            binaria = (senal > umbral).astype(int)
            # Flancos de subida: posición donde pasa de 0 a 1
            flancos = np.where(np.diff(binaria) == 1)[0] + 1
            if len(flancos) == 0:
                return False, "No se detectaron flancos de subida en la señal binaria"
            self.picos_indices = flancos
            self.picos_valores = senal[flancos]
            self.modo_sincronizador = 'binario'
            return True, f"Flancos de subida detectados: {len(flancos)} eventos (señal binaria 0/1)"
        else:
            # Señal analógica normal → buscar picos
            self.modo_sincronizador = 'picos'
            min_distance = max(1, int(round(min_distance_ms * self.fs / 1000)))
            kwargs = {'distance': min_distance, 'prominence': min_prominence}
            if min_height is not None:
                kwargs['height'] = min_height
            self.picos_indices, _ = find_peaks(senal, **kwargs)
            self.picos_valores = senal[self.picos_indices]
            if len(self.picos_indices) == 0:
                return False, "No se detectaron picos"
            return True, f"Picos detectados: {len(self.picos_indices)}"
    
    def calcular_zscore(self):
        """Ya no se usa - el Z-score se calcula dentro de calcular_pta."""
        return True, "Z-score se calcula en PTA"
    
    def calcular_pta(self, tiempo_pre_ms=-500, tiempo_post_ms=300, paso_ms=100,
                     metodo_zscore='por_pico', escalar_mad=True):
        """
        Calcula el Promedio Activado por Pico (PTA).
        
        Parámetros:
        -----------
        metodo_zscore : str
            'por_pico' - Z-score usando μ y σ de cada pico individual
            'global' - Z-score usando μ y σ de todas las diferencias
            'por_ventana' - Z-score usando μ y σ de cada ventana temporal
        """
        if self.picos_indices is None or len(self.picos_indices) == 0:
            return False, "No hay picos detectados"

        # Evitar que una ejecución fallida deje accesibles resultados anteriores.
        for atributo in (
            'pta_promedio', 'pta_ee', 'pta_acumulado', 'pta_acumulado_ee',
            'valores_z_por_pico', 'acumulado_por_pico', 'eda_por_pico',
            'eda_por_pico_norm', 'diff_por_pico', 'tiempos_offset_ms',
            'tiempos_offset_ms_diff', 'fc_eda_resultados',
        ):
            setattr(self, atributo, None)
        self.num_picos_validos = 0
        self.num_picos_excluidos = 0

        metodos_validos = {
            'por_pico': 'Z por pico',
            'global': 'Z global',
            'por_ventana': 'Z por ventana',
            'z_mediana_global': 'Z-mediana global',
            'z_mediana_por_pico': 'Z-mediana por pico',
        }
        if metodo_zscore not in metodos_validos:
            return False, f"Método Z no reconocido: {metodo_zscore}"
        if self.eda is None or not np.all(np.isfinite(self.eda)):
            return False, "La señal EDA contiene valores ausentes o no finitos"
        if paso_ms <= 0 or tiempo_pre_ms > tiempo_post_ms:
            return False, "La ventana PTA o su resolución no son válidas"

        # Tiempos de muestreo sin sobrepasar el límite posterior solicitado.
        self.tiempos_offset_ms = np.arange(
            tiempo_pre_ms, tiempo_post_ms + 1, paso_ms, dtype=float
        )
        num_offsets = len(self.tiempos_offset_ms)
        if num_offsets < 2:
            return False, "La ventana PTA necesita al menos dos puntos temporales"

        # Convertir tiempos a muestras
        offset_samples = np.round(self.tiempos_offset_ms * self.fs / 1000).astype(int)
        if len(np.unique(offset_samples)) != len(offset_samples):
            periodo_ms = 1000 / self.fs
            return False, (
                "La resolución temporal es menor que el periodo de muestreo "
                f"({periodo_ms:g} ms) y genera muestras duplicadas"
            )

        num_picos = len(self.picos_indices)

        # Matriz para valores de EDA crudos por pico
        eda_por_pico = np.full((num_picos, num_offsets), np.nan)

        # PASO 1: Extraer valores de EDA en cada tiempo para cada pico
        for i, pico_idx in enumerate(self.picos_indices):
            for k, offset in enumerate(offset_samples):
                target_idx = pico_idx + offset
                if 0 <= target_idx < len(self.eda):
                    eda_por_pico[i, k] = self.eda[target_idx]

        ventanas_validas = np.all(np.isfinite(eda_por_pico), axis=1)
        self.num_picos_validos = int(np.sum(ventanas_validas))
        self.num_picos_excluidos = num_picos - self.num_picos_validos
        if self.num_picos_validos == 0:
            return False, (
                "Ningún pico tiene una ventana PTA completa. Reduce los tiempos "
                "pre/post o revisa la posición de los sincronizadores."
            )

        # PASO 1b: Desplazar al mínimo global de EDA (equivalente a col E del Excel: E = C - MIN(C))
        # Usar el mínimo global preserva la varianza inter-latido, coherente con Z global.
        eda_min_global = np.min(self.eda)
        eda_por_pico_norm = eda_por_pico - eda_min_global

        # PASO 2: Calcular diferencias consecutivas para cada pico
        num_diffs = num_offsets - 1
        diff_por_pico = np.full((num_picos, num_diffs), np.nan)
        diff_por_pico[ventanas_validas, :] = np.diff(
            eda_por_pico_norm[ventanas_validas, :], axis=1
        )

        # PASO 3: Calcular Z-score según el método elegido
        self.valores_z_por_pico = np.full((num_picos, num_diffs), np.nan)
        self.metodo_zscore_usado = metodo_zscore
        self.escalar_mad_usado = escalar_mad

        if metodo_zscore == 'por_pico':
            # Método A: Z-score por pico (cada pico con su propia μ y σ)
            for i in np.flatnonzero(ventanas_validas):
                diffs = diff_por_pico[i, :]
                mu = np.mean(diffs)
                sigma = np.std(diffs)
                if sigma > 0:
                    self.valores_z_por_pico[i, :] = (diffs - mu) / sigma
                else:
                    self.valores_z_por_pico[i, :] = 0.0

        elif metodo_zscore == 'global':
            # Método B: Z-score global (μ y σ de TODAS las diferencias)
            todas_las_diffs = diff_por_pico[ventanas_validas, :].ravel()
            mu_global = np.mean(todas_las_diffs)
            sigma_global = np.std(todas_las_diffs)

            if sigma_global > 0:
                self.valores_z_por_pico[ventanas_validas, :] = (
                    diff_por_pico[ventanas_validas, :] - mu_global
                ) / sigma_global
            else:
                self.valores_z_por_pico[ventanas_validas, :] = 0.0

        elif metodo_zscore == 'por_ventana':
            # Método C: Z-score por ventana temporal (μ y σ por cada columna/tiempo)
            for j in range(num_diffs):
                valores_validos = diff_por_pico[ventanas_validas, j]
                mu_ventana = np.mean(valores_validos)
                sigma_ventana = np.std(valores_validos)
                if sigma_ventana > 0:
                    self.valores_z_por_pico[ventanas_validas, j] = (
                        valores_validos - mu_ventana
                    ) / sigma_ventana
                else:
                    self.valores_z_por_pico[ventanas_validas, j] = 0.0

        elif metodo_zscore == 'z_mediana_global':
            # Método D: Z-mediana global — (x − mediana) / MAD de TODAS las diferencias
            # MAD escalado × 1.4826 → consistente con σ bajo normalidad
            todas_las_diffs = diff_por_pico[ventanas_validas, :].ravel()
            med_global = np.median(todas_las_diffs)
            mad_global = np.median(np.abs(todas_las_diffs - med_global))
            if escalar_mad:
                mad_global *= 1.4826

            if mad_global > 0:
                self.valores_z_por_pico[ventanas_validas, :] = (
                    diff_por_pico[ventanas_validas, :] - med_global
                ) / mad_global
            else:
                self.valores_z_por_pico[ventanas_validas, :] = 0.0

        elif metodo_zscore == 'z_mediana_por_pico':
            # Método E: Z-mediana por pico — (x − mediana) / MAD de cada pico individual
            for i in np.flatnonzero(ventanas_validas):
                diffs = diff_por_pico[i, :]
                med = np.median(diffs)
                mad = np.median(np.abs(diffs - med))
                if escalar_mad:
                    mad *= 1.4826
                if mad > 0:
                    self.valores_z_por_pico[i, :] = (diffs - med) / mad
                else:
                    self.valores_z_por_pico[i, :] = 0.0

        # PASO 4: Promediar los Z-scores de todos los picos
        self.pta_promedio = np.nanmean(self.valores_z_por_pico, axis=0)

        # Calcular error estándar de las diferencias
        n_validos = np.sum(~np.isnan(self.valores_z_por_pico), axis=0)
        self.pta_ee = np.full(num_diffs, np.nan)
        columnas_con_ee = n_validos > 1
        self.pta_ee[columnas_con_ee] = (
            np.nanstd(
                self.valores_z_por_pico[:, columnas_con_ee], axis=0, ddof=1
            )
            / np.sqrt(n_validos[columnas_con_ee])
        )

        # PASO 5: Calcular el acumulado por pico (cumsum de Z) y su promedio/EE
        # acumulado[pico, k] = sum(Z[pico, 0..k])
        acumulado_por_pico = np.full_like(self.valores_z_por_pico, np.nan)
        acumulado_por_pico[ventanas_validas, :] = np.cumsum(
            self.valores_z_por_pico[ventanas_validas, :], axis=1
        )

        self.pta_acumulado = np.nanmean(acumulado_por_pico, axis=0)
        n_acu = np.sum(~np.isnan(acumulado_por_pico), axis=0)
        self.pta_acumulado_ee = np.full(num_diffs, np.nan)
        columnas_acu_con_ee = n_acu > 1
        self.pta_acumulado_ee[columnas_acu_con_ee] = (
            np.nanstd(
                acumulado_por_pico[:, columnas_acu_con_ee], axis=0, ddof=1
            )
            / np.sqrt(n_acu[columnas_acu_con_ee])
        )
        self.acumulado_por_pico = acumulado_por_pico

        # Tiempos para las diferencias: usar el tiempo FINAL de cada par
        # Así la diferencia entre t[i] y t[i+1] se etiqueta como t[i+1]
        # Ejemplo: diff entre -100ms y 0ms se etiqueta como "0ms"
        self.tiempos_offset_ms_diff = self.tiempos_offset_ms[1:]
        
        # Guardar también los datos crudos para referencia
        self.eda_por_pico = eda_por_pico           # valores brutos extraídos
        self.eda_por_pico_norm = eda_por_pico_norm  # desplazados al mínimo global
        self.diff_por_pico = diff_por_pico
        
        # Calcular frecuencia cardíaca para cada pico
        self.calcular_frecuencia_cardiaca()

        msg = (
            f"PTA calculado ({metodos_validos[metodo_zscore]}): "
            f"{self.num_picos_validos}/{num_picos} ventanas válidas, "
            f"{num_diffs} diferencias"
        )
        if metodo_zscore == 'por_ventana':
            msg += " | El promedio global tiende a 0 por construcción"
        return True, msg
    
    def calcular_frecuencia_cardiaca(self):
        """
        Calcula la frecuencia cardíaca instantánea para cada pico.
        FC = 60000 / Intervalo_PP (en ms)
        """
        if self.picos_indices is None or len(self.picos_indices) < 2:
            self.fc_por_pico = None
            return
        if self.fs <= 0:
            self.fc_por_pico = None
            return
        
        # Calcular intervalos entre picos consecutivos (en muestras)
        intervalos_muestras = np.diff(self.picos_indices)
        
        # Convertir a milisegundos
        intervalos_ms = intervalos_muestras * (1000 / self.fs)
        
        # Calcular FC en latidos por minuto (lpm)
        # FC = 60000 ms/min / intervalo_ms
        fc_valores = 60000 / intervalos_ms
        
        # El primer pico no tiene FC previa, así que asignamos NaN
        # Para cada pico i, la FC es calculada con el intervalo hacia el pico anterior
        self.fc_por_pico = np.full(len(self.picos_indices), np.nan)
        self.fc_por_pico[1:] = fc_valores  # FC[i] = intervalo entre pico[i-1] y pico[i]
        
    def calcular_fc_vs_eda(self, fc_min=40, fc_max=120, fc_step=5):
        """
        Agrupa los Z-scores de las diferencias de conductancia por rangos de frecuencia cardíaca.
        
        Parámetros:
        -----------
        fc_min : float
            Frecuencia cardíaca mínima a considerar (lpm)
        fc_max : float
            Frecuencia cardíaca máxima a considerar (lpm)
        fc_step : float
            Tamaño del bin de FC (lpm)
        
        Retorna:
        --------
        dict con los resultados del análisis
        """
        if self.fc_por_pico is None or self.valores_z_por_pico is None:
            return None
        if fc_step <= 0 or fc_min >= fc_max:
            return None
        
        # Crear bins de frecuencia cardíaca
        fc_bins = np.arange(fc_min, fc_max, fc_step, dtype=float)
        fc_bins = np.append(fc_bins, float(fc_max))
        fc_centers = (fc_bins[:-1] + fc_bins[1:]) / 2
        
        num_bins = len(fc_centers)
        num_ventanas = self.valores_z_por_pico.shape[1]
        
        # Matrices para promedios y errores estándar
        promedios = np.full((num_bins, num_ventanas), np.nan)
        errores = np.full((num_bins, num_ventanas), np.nan)
        conteos = np.zeros(num_bins)
        filas_z_validas = np.all(np.isfinite(self.valores_z_por_pico), axis=1)
        
        # Para cada bin de FC
        for i in range(num_bins):
            fc_low = fc_bins[i]
            fc_high = fc_bins[i + 1]
            
            # Encontrar picos en este rango de FC
            limite_superior = (
                self.fc_por_pico <= fc_high
                if i == num_bins - 1
                else self.fc_por_pico < fc_high
            )
            mask = (
                (self.fc_por_pico >= fc_low)
                & limite_superior
                & filas_z_validas
            )
            
            if np.sum(mask) > 0:
                conteos[i] = np.sum(mask)
                
                # Obtener Z-scores para estos picos
                zscores_en_bin = self.valores_z_por_pico[mask, :]
                
                # Calcular promedio y error estándar para cada ventana temporal
                for j in range(num_ventanas):
                    valores = zscores_en_bin[:, j]
                    valores_validos = valores[~np.isnan(valores)]
                    
                    if len(valores_validos) > 0:
                        promedios[i, j] = np.mean(valores_validos)
                        if len(valores_validos) > 1:
                            errores[i, j] = np.std(valores_validos, ddof=1) / np.sqrt(len(valores_validos))
        
        self.fc_eda_resultados = {
            'fc_centers': fc_centers,
            'fc_bins': fc_bins,
            'ventanas_ms': self.tiempos_offset_ms_diff,
            'promedios': promedios,
            'errores': errores,
            'conteos': conteos
        }
        
        return self.fc_eda_resultados
    
    def exportar_csv(self, filepath):
        """Exporta resultados a CSV."""
        if self.pta_promedio is None:
            return False, "No hay resultados PTA para exportar"
        
        df = pd.DataFrame({
            'Offset_ms': self.tiempos_offset_ms_diff,
            'PTA_Promedio': self.pta_promedio,
            'Error_Estandar': self.pta_ee
        })
        
        df.to_csv(filepath, index=False)
        return True, f"Exportado a {filepath}"
    
    def exportar_excel(self, filepath):
        """Exporta resultados completos a Excel."""
        if self.pta_promedio is None:
            return False, "No hay resultados para exportar"
        
        with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
            # Hoja 1: PTA resumido (diferencias + acumulado)
            # Estadísticos por posición temporal sobre la matriz de Z por pico
            def _shapiro_por_columna(matriz):
                """Shapiro-Wilk por cada columna temporal; requiere n >= 3."""
                n_cols = matriz.shape[1]
                W_arr = np.full(n_cols, np.nan)
                p_arr = np.full(n_cols, np.nan)
                norm_arr = np.full(n_cols, '', dtype=object)
                for j in range(n_cols):
                    col = matriz[:, j]
                    validos = col[~np.isnan(col)]
                    if len(validos) >= 3:
                        W, p = shapiro(validos)
                        W_arr[j] = round(W, 4)
                        p_arr[j] = round(p, 4)
                        norm_arr[j] = (
                            'No se rechaza H0' if p > 0.05 else 'Se rechaza H0'
                        )
                return W_arr, p_arr, norm_arr

            z = self.valores_z_por_pico  # shape: (n_picos, n_diffs)
            dif_n       = np.sum(~np.isnan(z), axis=0)
            dif_mediana = np.nanmedian(z, axis=0)
            dif_q1      = np.nanpercentile(z, 25, axis=0)
            dif_q3      = np.nanpercentile(z, 75, axis=0)
            dif_iqr     = dif_q3 - dif_q1
            dif_W, dif_p, dif_norm = _shapiro_por_columna(z)

            df_pta_dict = {
                'Offset_ms':       self.tiempos_offset_ms_diff,
                'Dif_N':           dif_n,
                'Dif_Promedio':    self.pta_promedio,
                'Dif_EE':          self.pta_ee,
                'Dif_Mediana':     dif_mediana,
                'Dif_Q1':          dif_q1,
                'Dif_Q3':          dif_q3,
                'Dif_IQR':         dif_iqr,
                'Dif_SW_W':        dif_W,
                'Dif_SW_p':        dif_p,
                'Dif_Normal':      dif_norm,
            }

            if self.pta_acumulado is not None and hasattr(self, 'acumulado_por_pico'):
                a = self.acumulado_por_pico  # shape: (n_picos, n_diffs)
                acu_n       = np.sum(~np.isnan(a), axis=0)
                acu_mediana = np.nanmedian(a, axis=0)
                acu_q1      = np.nanpercentile(a, 25, axis=0)
                acu_q3      = np.nanpercentile(a, 75, axis=0)
                acu_iqr     = acu_q3 - acu_q1
                acu_W, acu_p, acu_norm = _shapiro_por_columna(a)

                df_pta_dict.update({
                    'Acu_N':        acu_n,
                    'Acu_Promedio': self.pta_acumulado,
                    'Acu_EE':       self.pta_acumulado_ee,
                    'Acu_Mediana':  acu_mediana,
                    'Acu_Q1':       acu_q1,
                    'Acu_Q3':       acu_q3,
                    'Acu_IQR':      acu_iqr,
                    'Acu_SW_W':     acu_W,
                    'Acu_SW_p':     acu_p,
                    'Acu_Normal':   acu_norm,
                })

            df_pta = pd.DataFrame(df_pta_dict)
            df_pta.to_excel(writer, sheet_name='PTA_Resumen', index=False)
            
            # Hoja 2: Z-scores por pico (diferencias)
            df_picos = pd.DataFrame(
                self.valores_z_por_pico,
                columns=[f'{t:.0f}ms' for t in self.tiempos_offset_ms_diff]
            )
            df_picos.insert(0, 'Pico_Num', range(1, len(self.picos_indices) + 1))
            df_picos.insert(1, 'Pico_Tiempo_s', self.tiempo[self.picos_indices])
            df_picos.insert(
                2, 'Ventana_PTA_Valida', np.all(np.isfinite(self.eda_por_pico), axis=1)
            )
            df_picos.to_excel(writer, sheet_name='ZDif_Por_Pico', index=False)

            # Hoja 3: Acumulado de Z por pico
            if hasattr(self, 'acumulado_por_pico') and self.acumulado_por_pico is not None:
                df_acu = pd.DataFrame(
                    self.acumulado_por_pico,
                    columns=[f'{t:.0f}ms' for t in self.tiempos_offset_ms_diff]
                )
                df_acu.insert(0, 'Pico_Num', range(1, len(self.picos_indices) + 1))
                df_acu.insert(1, 'Pico_Tiempo_s', self.tiempo[self.picos_indices])
                df_acu.to_excel(writer, sheet_name='ZAcu_Por_Pico', index=False)
            
            # Hoja 4: Valores EDA por pico (brutos y normalizados por mínimo global)
            df_eda = pd.DataFrame(
                self.eda_por_pico,
                columns=[f'{t:.0f}ms' for t in self.tiempos_offset_ms]
            )
            df_eda.insert(0, 'Pico_Num', range(1, len(self.picos_indices) + 1))
            df_eda.insert(1, 'Pico_Tiempo_s', self.tiempo[self.picos_indices])
            df_eda.to_excel(writer, sheet_name='EDA_Crudo_Por_Pico', index=False)

            if hasattr(self, 'eda_por_pico_norm') and self.eda_por_pico_norm is not None:
                df_eda_norm = pd.DataFrame(
                    self.eda_por_pico_norm,
                    columns=[f'{t:.0f}ms' for t in self.tiempos_offset_ms]
                )
                df_eda_norm.insert(0, 'Pico_Num', range(1, len(self.picos_indices) + 1))
                df_eda_norm.insert(1, 'Pico_Tiempo_s', self.tiempo[self.picos_indices])
                df_eda_norm.to_excel(writer, sheet_name='EDA_Norm_Por_Pico', index=False)
            
            # Hoja 4: Diferencias por pico
            df_diff = pd.DataFrame(
                self.diff_por_pico,
                columns=[f'{t:.0f}ms' for t in self.tiempos_offset_ms_diff]
            )
            df_diff.insert(0, 'Pico_Num', range(1, len(self.picos_indices) + 1))
            df_diff.insert(1, 'Pico_Tiempo_s', self.tiempo[self.picos_indices])
            df_diff.to_excel(writer, sheet_name='Diferencias_Por_Pico', index=False)
            
            # Hoja 5: Frecuencia cardíaca por pico
            if self.fc_por_pico is not None:
                df_fc = pd.DataFrame({
                    'Pico_Num': range(1, len(self.picos_indices) + 1),
                    'Pico_Tiempo_s': self.tiempo[self.picos_indices],
                    'FC_lpm': self.fc_por_pico
                })
                df_fc.to_excel(writer, sheet_name='FC_Por_Pico', index=False)
            
            # Hoja 6: FC vs EDA (si está calculado)
            if self.fc_eda_resultados is not None:
                # Crear tabla con FC como filas y ventanas como columnas
                fc_centers = self.fc_eda_resultados['fc_centers']
                ventanas = self.fc_eda_resultados['ventanas_ms']
                promedios = self.fc_eda_resultados['promedios']
                conteos = self.fc_eda_resultados['conteos']
                
                df_fc_eda = pd.DataFrame(promedios, 
                                         columns=[f'{v:.0f}ms' for v in ventanas])
                df_fc_eda.insert(0, 'FC_lpm', fc_centers)
                df_fc_eda.insert(1, 'N_picos', conteos)
                df_fc_eda.to_excel(writer, sheet_name='FC_vs_EDA', index=False)
            
            # Hoja 7: Información del análisis y procedencia reproducible
            versiones = obtener_versiones_dependencias()
            metodo_nombre = {
                'por_pico': 'Z por pico',
                'global': 'Z global',
                'por_ventana': 'Z por ventana temporal',
                'z_mediana_global': 'Z-mediana global',
                'z_mediana_por_pico': 'Z-mediana por pico',
            }.get(self.metodo_zscore_usado, self.metodo_zscore_usado)
            parametros = [
                'Aplicación', 'Versión', 'Autores', 'Afiliación',
                'Archivo de entrada', 'SHA-256 del archivo',
                'Frecuencia de muestreo (Hz)', 'Número total de picos',
                'Ventanas PTA válidas', 'Ventanas PTA excluidas',
                'Duración total (s)', 'Columna EDA', 'Columna sincronizador',
                'Modo de sincronizador', 'Filtros aplicados',
                'Tiempos de muestreo (ms)', 'Método de normalización Z',
                'MAD escalado ×1.4826', 'Proceso aplicado', 'Versión de Python',
            ]
            valores = [
                'EVOCADO GSR', __version__, __authors__, __affiliation__,
                self.archivo_entrada or '', self.archivo_sha256 or '',
                self.fs, len(self.picos_indices), self.num_picos_validos,
                self.num_picos_excluidos, self.tiempo[-1],
                f'{self.col_eda}: {self.col_eda_nombre}',
                f'{self.col_pulso}: {self.col_pulso_nombre}',
                self.modo_sincronizador,
                '; '.join(self.filtros_aplicados) or 'Ninguno',
                ', '.join([f'{t:.0f}' for t in self.tiempos_offset_ms]),
                metodo_nombre,
                self.escalar_mad_usado
                if self.metodo_zscore_usado.startswith('z_mediana') else 'No aplica',
                '1) Extraer EDA; 2) diferencias consecutivas; '
                f'3) {metodo_nombre}; 4) promedio y error estándar',
                platform.python_version(),
            ]
            for paquete, version_instalada in versiones.items():
                parametros.append(f'Versión de {paquete}')
                valores.append(version_instalada)
            info = pd.DataFrame({
                'Parámetro': parametros,
                'Valor': valores,
            })
            info.to_excel(writer, sheet_name='Info_Analisis', index=False)
        
        return True, f"Exportado a {filepath}"


# =============================================================================
# WIDGET DE GRÁFICO MATPLOTLIB
# =============================================================================
class MplCanvas(FigureCanvas):
    """Widget de canvas de Matplotlib."""
    
    def __init__(self, parent=None, width=8, height=6, dpi=100):
        self.fig = Figure(figsize=(width, height), dpi=dpi)
        self.fig.set_facecolor('#1e1e2e')
        super().__init__(self.fig)
        self.setParent(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)


# =============================================================================
# VENTANA PRINCIPAL
# =============================================================================
class MainWindow(QMainWindow):
    """Ventana principal de la aplicación."""
    
    def __init__(self):
        super().__init__()
        self.processor = SignalProcessor()
        self.archivo_actual = None
        self.delimiter_actual = '\t'
        self.skip_header_actual = 1
        self.dark_theme = True  # Estado del tema
        self.init_ui()
        
    def init_ui(self):
        """Inicializa la interfaz de usuario."""
        self.setWindowTitle(f"EVOCADO GSR v{__version__} - Análisis EDA/Pulso")
        self.setMinimumSize(1400, 900)
        
        self.apply_dark_theme()
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)
        
        # =====================================================================
        # PANEL IZQUIERDO - CONTROLES (con scroll)
        # =====================================================================
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setMaximumWidth(420)
        scroll_area.setMinimumWidth(380)
        scroll_area.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")
        
        control_panel = QWidget()
        control_layout = QVBoxLayout(control_panel)
        control_layout.setSpacing(10)
        control_layout.setContentsMargins(5, 5, 5, 5)
        
        # ----- Sección: Archivo -----
        file_group = self.create_group("📁 ARCHIVO DE DATOS")
        file_layout = QVBoxLayout()
        file_layout.setSpacing(8)
        
        fs_layout = QHBoxLayout()
        fs_layout.addWidget(QLabel("Frecuencia (Hz):"))
        self.fs_spin = QSpinBox()
        self.fs_spin.setRange(1, 10000)
        self.fs_spin.setValue(1000)
        self.fs_spin.valueChanged.connect(self.on_fs_changed)
        fs_layout.addWidget(self.fs_spin)
        file_layout.addLayout(fs_layout)
        
        self.btn_cargar = QPushButton("📂 Cargar Archivo")
        self.btn_cargar.clicked.connect(self.cargar_archivo)
        self.btn_cargar.setMinimumHeight(40)
        file_layout.addWidget(self.btn_cargar)
        
        # Info de columnas seleccionadas
        self.lbl_archivo = QLabel("No hay archivo cargado")
        self.lbl_archivo.setWordWrap(True)
        self.lbl_archivo.setStyleSheet("color: #888; font-style: italic;")
        file_layout.addWidget(self.lbl_archivo)
        
        self.lbl_columnas = QLabel("")
        self.lbl_columnas.setWordWrap(True)
        self.lbl_columnas.setStyleSheet("color: #89b4fa; font-size: 11px;")
        file_layout.addWidget(self.lbl_columnas)
        
        file_group.setLayout(file_layout)
        control_layout.addWidget(file_group)
        
        # ----- Sección: Filtros -----
        filter_group = self.create_group("🔧 FILTROS DE SEÑAL")
        filter_layout = QVBoxLayout()
        filter_layout.setSpacing(6)
        
        # Grid para filtros
        filter_grid = QGridLayout()
        filter_grid.setSpacing(6)
        
        filter_grid.addWidget(QLabel("Filtro EDA:"), 0, 0)
        self.combo_filtro_eda = QComboBox()
        self.combo_filtro_eda.addItems(["Sin filtro", "Paso bajo", "Paso alto", 
                                         "Paso banda", "Notch (50/60 Hz)"])
        filter_grid.addWidget(self.combo_filtro_eda, 0, 1)
        
        filter_grid.addWidget(QLabel("Filtro Pulso:"), 1, 0)
        self.combo_filtro_pulso = QComboBox()
        self.combo_filtro_pulso.addItems(["Sin filtro", "Paso bajo", "Paso alto", 
                                           "Paso banda", "Notch (50/60 Hz)"])
        filter_grid.addWidget(self.combo_filtro_pulso, 1, 1)
        
        filter_grid.addWidget(QLabel("Corte bajo (Hz):"), 2, 0)
        self.spin_cutoff_low = QDoubleSpinBox()
        self.spin_cutoff_low.setRange(0.01, 500)
        self.spin_cutoff_low.setValue(0.5)
        self.spin_cutoff_low.setDecimals(2)
        filter_grid.addWidget(self.spin_cutoff_low, 2, 1)
        
        filter_grid.addWidget(QLabel("Corte alto (Hz):"), 3, 0)
        self.spin_cutoff_high = QDoubleSpinBox()
        self.spin_cutoff_high.setRange(0.01, 500)
        self.spin_cutoff_high.setValue(5.0)
        self.spin_cutoff_high.setDecimals(2)
        filter_grid.addWidget(self.spin_cutoff_high, 3, 1)
        
        filter_grid.addWidget(QLabel("Notch (Hz):"), 4, 0)
        self.spin_notch_freq = QDoubleSpinBox()
        self.spin_notch_freq.setRange(1.0, 100.0)
        self.spin_notch_freq.setValue(60.0)
        self.spin_notch_freq.setDecimals(1)
        self.spin_notch_freq.setToolTip(
            "Usa 60 Hz en Colombia y otros países con red de 60 Hz; "
            "usa 50 Hz donde corresponda."
        )
        filter_grid.addWidget(self.spin_notch_freq, 4, 1)

        filter_grid.addWidget(QLabel("Orden:"), 5, 0)
        self.spin_order = QSpinBox()
        self.spin_order.setRange(1, 10)
        self.spin_order.setValue(4)
        filter_grid.addWidget(self.spin_order, 5, 1)
        
        filter_layout.addLayout(filter_grid)
        
        self.btn_aplicar_filtros = QPushButton("⚡ Aplicar Filtros")
        self.btn_aplicar_filtros.clicked.connect(self.aplicar_filtros)
        self.btn_aplicar_filtros.setEnabled(False)
        filter_layout.addWidget(self.btn_aplicar_filtros)
        
        self.btn_reset_filtros = QPushButton("🔄 Restaurar Original")
        self.btn_reset_filtros.clicked.connect(self.reset_filtros)
        self.btn_reset_filtros.setEnabled(False)
        filter_layout.addWidget(self.btn_reset_filtros)
        
        # Botón de normalizar
        self.btn_normalizar = QPushButton("📏 Normalizar (restar mínimo)")
        self.btn_normalizar.clicked.connect(self.normalizar_senales)
        self.btn_normalizar.setEnabled(False)
        filter_layout.addWidget(self.btn_normalizar)
        
        filter_group.setLayout(filter_layout)
        control_layout.addWidget(filter_group)
        
        # ----- Sección: Detección de Picos -----
        peak_group = self.create_group("📍 DETECCIÓN DE PICOS")
        peak_layout = QVBoxLayout()
        
        peak_grid = QGridLayout()
        peak_grid.addWidget(QLabel("Distancia mín (ms):"), 0, 0)
        self.spin_peak_dist = QSpinBox()
        self.spin_peak_dist.setRange(10, 2000)
        self.spin_peak_dist.setValue(300)
        peak_grid.addWidget(self.spin_peak_dist, 0, 1)
        
        peak_grid.addWidget(QLabel("Prominencia mín:"), 1, 0)
        self.spin_peak_prom = QDoubleSpinBox()
        self.spin_peak_prom.setRange(0.01, 10)
        self.spin_peak_prom.setValue(0.1)
        self.spin_peak_prom.setDecimals(3)
        peak_grid.addWidget(self.spin_peak_prom, 1, 1)
        
        peak_layout.addLayout(peak_grid)
        
        self.btn_detectar = QPushButton("🔍 Detectar Picos")
        self.btn_detectar.clicked.connect(self.detectar_picos)
        self.btn_detectar.setEnabled(False)
        peak_layout.addWidget(self.btn_detectar)
        
        self.lbl_picos = QLabel("Picos: --")
        self.lbl_picos.setStyleSheet("color: #f9e2af; font-weight: bold;")
        peak_layout.addWidget(self.lbl_picos)
        
        peak_group.setLayout(peak_layout)
        control_layout.addWidget(peak_group)
        
        # ----- Sección: Análisis PTA -----
        pta_group = self.create_group("📊 ANÁLISIS PTA")
        pta_layout = QVBoxLayout()
        
        pta_grid = QGridLayout()
        pta_grid.addWidget(QLabel("Tiempo pre (ms):"), 0, 0)
        self.spin_pre = QSpinBox()
        self.spin_pre.setRange(-2000, 0)
        self.spin_pre.setValue(-500)
        pta_grid.addWidget(self.spin_pre, 0, 1)
        
        pta_grid.addWidget(QLabel("Tiempo post (ms):"), 1, 0)
        self.spin_post = QSpinBox()
        self.spin_post.setRange(0, 2000)
        self.spin_post.setValue(300)
        pta_grid.addWidget(self.spin_post, 1, 1)
        
        pta_grid.addWidget(QLabel("Resolución (ms):"), 2, 0)
        self.spin_paso = QSpinBox()
        self.spin_paso.setRange(1, 100)
        self.spin_paso.setValue(10)
        pta_grid.addWidget(self.spin_paso, 2, 1)
        
        pta_layout.addLayout(pta_grid)
        
        # Selector de método Z-score
        pta_layout.addWidget(QLabel("Método Z-score:"))
        self.combo_zscore = QComboBox()
        self.combo_zscore.addItems([
            "Por pico (cada pico con su μ y σ)",
            "Global (μ y σ de todas las diff)",
            "Por ventana (μ y σ por tiempo)",
            "Z-mediana global (mediana/MAD de todas las diff)",
            "Z-mediana por pico (mediana/MAD de cada pico)"
        ])
        self.combo_zscore.setCurrentIndex(0)
        pta_layout.addWidget(self.combo_zscore)

        self.chk_mad_escalar = QCheckBox("Escalar MAD (×1.4826, consistente con σ)")
        self.chk_mad_escalar.setChecked(True)
        self.chk_mad_escalar.setVisible(False)
        self.chk_mad_escalar.setToolTip(
            "Activado: MAD × 1.4826 → comparable con σ bajo normalidad.\n"
            "Desactivado: Z en unidades de MAD crudo (más conservador)."
        )
        pta_layout.addWidget(self.chk_mad_escalar)

        # Mostrar/ocultar el checkbox según si el método elegido usa MAD
        self.lbl_zscore_info = QLabel("")
        self.lbl_zscore_info.setWordWrap(True)
        self.lbl_zscore_info.setStyleSheet("color: #f9e2af; font-size: 10px;")
        pta_layout.addWidget(self.lbl_zscore_info)

        def _actualizar_visibilidad_mad(idx):
            self.chk_mad_escalar.setVisible(idx in (3, 4))
            if idx == 2:
                self.lbl_zscore_info.setText(
                    "Nota: al estandarizar cada ventana, el promedio global de "
                    "cada tiempo tiende a cero por construcción. Este método es "
                    "útil para comparar subgrupos, por ejemplo rangos de FC."
                )
            else:
                self.lbl_zscore_info.setText("")
        self.combo_zscore.currentIndexChanged.connect(_actualizar_visibilidad_mad)

        self.btn_calcular_pta = QPushButton("📈 Calcular PTA")
        self.btn_calcular_pta.clicked.connect(self.calcular_pta)
        self.btn_calcular_pta.setEnabled(False)
        pta_layout.addWidget(self.btn_calcular_pta)
        
        pta_group.setLayout(pta_layout)
        control_layout.addWidget(pta_group)
        
        # ----- Sección: Análisis FC vs EDA -----
        fc_group = self.create_group("💓 FC vs EDA")
        fc_layout = QVBoxLayout()
        
        fc_grid = QGridLayout()
        fc_grid.setSpacing(6)
        
        fc_grid.addWidget(QLabel("FC mín (lpm):"), 0, 0)
        self.spin_fc_min = QSpinBox()
        self.spin_fc_min.setRange(30, 100)
        self.spin_fc_min.setValue(40)
        fc_grid.addWidget(self.spin_fc_min, 0, 1)
        
        fc_grid.addWidget(QLabel("FC máx (lpm):"), 1, 0)
        self.spin_fc_max = QSpinBox()
        self.spin_fc_max.setRange(60, 200)
        self.spin_fc_max.setValue(120)
        fc_grid.addWidget(self.spin_fc_max, 1, 1)
        
        fc_grid.addWidget(QLabel("Intervalo (lpm):"), 2, 0)
        self.spin_fc_step = QSpinBox()
        self.spin_fc_step.setRange(1, 20)
        self.spin_fc_step.setValue(5)
        fc_grid.addWidget(self.spin_fc_step, 2, 1)
        
        fc_layout.addLayout(fc_grid)
        
        # Selector de ventanas temporales como campo de texto
        fc_layout.addWidget(QLabel("Ventanas (ms, separadas por coma):"))
        self.txt_ventanas = QLineEdit()
        self.txt_ventanas.setPlaceholderText("-200,-100,0,100,200")
        self.txt_ventanas.setText("-200,-100,0,100,200")
        fc_layout.addWidget(self.txt_ventanas)
        
        # Botones rápidos para seleccionar ventanas
        quick_layout = QHBoxLayout()
        quick_layout.setSpacing(4)
        btn_todas = QPushButton("Todas")
        btn_todas.clicked.connect(self.seleccionar_todas_ventanas)
        btn_clasicas = QPushButton("8 pts")
        btn_clasicas.clicked.connect(lambda: self.txt_ventanas.setText("-350,-250,-150,-50,50,150,250,350"))
        btn_pocas = QPushButton("5 pts")
        btn_pocas.clicked.connect(lambda: self.txt_ventanas.setText("-200,-100,0,100,200"))
        quick_layout.addWidget(btn_todas)
        quick_layout.addWidget(btn_clasicas)
        quick_layout.addWidget(btn_pocas)
        fc_layout.addLayout(quick_layout)
        
        # Opciones de gráfico
        options_layout = QHBoxLayout()
        self.chk_curvas = QCheckBox("Suavizar")
        self.chk_curvas.setChecked(True)
        self.chk_error = QCheckBox("Error Est.")
        self.chk_error.setChecked(True)
        options_layout.addWidget(self.chk_curvas)
        options_layout.addWidget(self.chk_error)
        fc_layout.addLayout(options_layout)
        
        self.btn_calcular_fc = QPushButton("💓 Calcular FC vs EDA")
        self.btn_calcular_fc.clicked.connect(self.calcular_fc_vs_eda)
        self.btn_calcular_fc.setEnabled(False)
        fc_layout.addWidget(self.btn_calcular_fc)
        
        self.lbl_fc_info = QLabel("FC: --")
        self.lbl_fc_info.setStyleSheet("color: #f9e2af; font-size: 10px;")
        self.lbl_fc_info.setWordWrap(True)
        fc_layout.addWidget(self.lbl_fc_info)
        
        fc_group.setLayout(fc_layout)
        control_layout.addWidget(fc_group)
        
        # ----- Sección: EDA por FC (nueva) -----
        eda_fc_group = self.create_group("📊 EDA POR FC")
        eda_fc_layout = QVBoxLayout()
        eda_fc_layout.setSpacing(6)
        
        eda_fc_layout.addWidget(QLabel("Rangos de FC (ej: 60-70,70-80,80-90):"))
        self.txt_rangos_fc = QLineEdit()
        self.txt_rangos_fc.setPlaceholderText("60-70,70-80,80-90,90-100")
        self.txt_rangos_fc.setText("60-75,75-90,90-105")
        eda_fc_layout.addWidget(self.txt_rangos_fc)
        
        # Botones rápidos
        rangos_layout = QHBoxLayout()
        rangos_layout.setSpacing(4)
        btn_rangos_10 = QPushButton("c/10")
        btn_rangos_10.clicked.connect(lambda: self.txt_rangos_fc.setText("50-60,60-70,70-80,80-90,90-100,100-110"))
        btn_rangos_15 = QPushButton("c/15")
        btn_rangos_15.clicked.connect(lambda: self.txt_rangos_fc.setText("60-75,75-90,90-105"))
        btn_rangos_20 = QPushButton("c/20")
        btn_rangos_20.clicked.connect(lambda: self.txt_rangos_fc.setText("60-80,80-100,100-120"))
        rangos_layout.addWidget(btn_rangos_10)
        rangos_layout.addWidget(btn_rangos_15)
        rangos_layout.addWidget(btn_rangos_20)
        eda_fc_layout.addLayout(rangos_layout)
        
        # Opciones
        eda_fc_options = QHBoxLayout()
        self.chk_eda_fc_suavizar = QCheckBox("Suavizar")
        self.chk_eda_fc_suavizar.setChecked(True)
        self.chk_eda_fc_error = QCheckBox("Error Est.")
        self.chk_eda_fc_error.setChecked(True)
        eda_fc_options.addWidget(self.chk_eda_fc_suavizar)
        eda_fc_options.addWidget(self.chk_eda_fc_error)
        eda_fc_layout.addLayout(eda_fc_options)
        
        self.btn_calcular_eda_fc = QPushButton("📊 Graficar EDA por FC")
        self.btn_calcular_eda_fc.clicked.connect(self.calcular_eda_por_fc)
        self.btn_calcular_eda_fc.setEnabled(False)
        eda_fc_layout.addWidget(self.btn_calcular_eda_fc)
        
        self.lbl_eda_fc_info = QLabel("")
        self.lbl_eda_fc_info.setStyleSheet("color: #a6e3a1; font-size: 10px;")
        self.lbl_eda_fc_info.setWordWrap(True)
        eda_fc_layout.addWidget(self.lbl_eda_fc_info)
        
        eda_fc_group.setLayout(eda_fc_layout)
        control_layout.addWidget(eda_fc_group)
        
        # ----- Sección: Exportar -----
        export_group = self.create_group("💾 EXPORTAR RESULTADOS")
        export_layout = QVBoxLayout()
        
        self.btn_export_csv = QPushButton("📄 Exportar CSV")
        self.btn_export_csv.clicked.connect(self.exportar_csv)
        self.btn_export_csv.setEnabled(False)
        export_layout.addWidget(self.btn_export_csv)
        
        self.btn_export_excel = QPushButton("📊 Exportar Excel")
        self.btn_export_excel.clicked.connect(self.exportar_excel)
        self.btn_export_excel.setEnabled(False)
        export_layout.addWidget(self.btn_export_excel)
        
        self.btn_export_fig = QPushButton("🖼️ Guardar Figuras")
        self.btn_export_fig.clicked.connect(self.exportar_figuras)
        self.btn_export_fig.setEnabled(False)
        export_layout.addWidget(self.btn_export_fig)
        
        export_group.setLayout(export_layout)
        control_layout.addWidget(export_group)
        
        # ----- Sección: Tema -----
        theme_group = self.create_group("🎨 APARIENCIA")
        theme_layout = QVBoxLayout()
        
        self.btn_toggle_theme = QPushButton("☀️ Cambiar a Tema Claro")
        self.btn_toggle_theme.clicked.connect(self.toggle_theme)
        theme_layout.addWidget(self.btn_toggle_theme)
        
        theme_group.setLayout(theme_layout)
        control_layout.addWidget(theme_group)
        
        control_layout.addStretch()
        
        # Agregar panel de controles al scroll area
        scroll_area.setWidget(control_panel)
        main_layout.addWidget(scroll_area)
        
        # =====================================================================
        # PANEL DERECHO - GRÁFICOS
        # =====================================================================
        graph_panel = QWidget()
        graph_layout = QVBoxLayout(graph_panel)
        graph_layout.setContentsMargins(0, 0, 0, 0)
        
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        
        # Tab 1: Señales
        tab_signals = QWidget()
        tab_signals_layout = QVBoxLayout(tab_signals)
        self.canvas_signals = MplCanvas(self, width=10, height=8)
        self.toolbar_signals = NavigationToolbar(self.canvas_signals, self)
        self.toolbar_signals.setStyleSheet("background-color: #2d2d3d;")
        tab_signals_layout.addWidget(self.toolbar_signals)
        tab_signals_layout.addWidget(self.canvas_signals)
        self.tabs.addTab(tab_signals, "📊 Señales")
        
        # Tab 2: PTA
        tab_pta = QWidget()
        tab_pta_layout = QVBoxLayout(tab_pta)
        self.canvas_pta = MplCanvas(self, width=10, height=8)
        self.toolbar_pta = NavigationToolbar(self.canvas_pta, self)
        self.toolbar_pta.setStyleSheet("background-color: #2d2d3d;")
        tab_pta_layout.addWidget(self.toolbar_pta)
        tab_pta_layout.addWidget(self.canvas_pta)
        self.tabs.addTab(tab_pta, "📈 PTA")
        
        # Tab 3: Comparación
        tab_compare = QWidget()
        tab_compare_layout = QVBoxLayout(tab_compare)
        self.canvas_compare = MplCanvas(self, width=10, height=8)
        self.toolbar_compare = NavigationToolbar(self.canvas_compare, self)
        self.toolbar_compare.setStyleSheet("background-color: #2d2d3d;")
        tab_compare_layout.addWidget(self.toolbar_compare)
        tab_compare_layout.addWidget(self.canvas_compare)
        self.tabs.addTab(tab_compare, "🔄 Comparación")
        
        # Tab 4: FC vs EDA (Frecuencia Cardíaca vs Cambios de Conductancia)
        tab_fc = QWidget()
        tab_fc_layout = QVBoxLayout(tab_fc)
        self.canvas_fc = MplCanvas(self, width=10, height=8)
        self.toolbar_fc = NavigationToolbar(self.canvas_fc, self)
        self.toolbar_fc.setStyleSheet("background-color: #2d2d3d;")
        tab_fc_layout.addWidget(self.toolbar_fc)
        tab_fc_layout.addWidget(self.canvas_fc)
        self.tabs.addTab(tab_fc, "💓 FC vs EDA")
        
        # Tab 5: EDA por FC (Z-score promediado por rangos de FC)
        tab_eda_fc = QWidget()
        tab_eda_fc_layout = QVBoxLayout(tab_eda_fc)
        self.canvas_eda_fc = MplCanvas(self, width=10, height=8)
        self.toolbar_eda_fc = NavigationToolbar(self.canvas_eda_fc, self)
        self.toolbar_eda_fc.setStyleSheet("background-color: #2d2d3d;")
        tab_eda_fc_layout.addWidget(self.toolbar_eda_fc)
        tab_eda_fc_layout.addWidget(self.canvas_eda_fc)
        self.tabs.addTab(tab_eda_fc, "📊 EDA por FC")
        
        graph_layout.addWidget(self.tabs)
        main_layout.addWidget(graph_panel, stretch=1)
        
        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)
        self.statusBar.showMessage("Listo. Cargue un archivo para comenzar.")
        
        self.plot_empty()
        
    def create_group(self, title):
        """Crea un grupo estilizado."""
        group = QGroupBox(title)
        group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 11px;
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        return group
    
    def apply_dark_theme(self):
        """Aplica tema oscuro estilo Catppuccin."""
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #1e1e2e;
                color: #cdd6f4;
                font-family: -apple-system, 'Segoe UI', sans-serif;
                font-size: 12px;
            }
            QPushButton {
                background-color: #45475a;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                color: #cdd6f4;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #585b70;
            }
            QPushButton:pressed {
                background-color: #313244;
            }
            QPushButton:disabled {
                background-color: #313244;
                color: #6c7086;
            }
            QSpinBox, QDoubleSpinBox, QComboBox, QLineEdit {
                background-color: #313244;
                border: 1px solid #45475a;
                border-radius: 4px;
                padding: 6px 8px;
                color: #cdd6f4;
                min-height: 18px;
                font-size: 13px;
            }
            QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
                border: 1px solid #89b4fa;
            }
            QSpinBox::up-button, QSpinBox::down-button,
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
                width: 20px;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #cdd6f4;
                margin-right: 5px;
            }
            QTabWidget::pane {
                border: 1px solid #45475a;
                border-radius: 8px;
                background-color: #1e1e2e;
            }
            QTabBar::tab {
                background-color: #313244;
                color: #cdd6f4;
                padding: 10px 20px;
                margin-right: 2px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }
            QTabBar::tab:selected {
                background-color: #45475a;
                color: #89b4fa;
            }
            QTabBar::tab:hover:!selected {
                background-color: #3d3d52;
            }
            QStatusBar {
                background-color: #181825;
                color: #a6adc8;
                border-top: 1px solid #313244;
            }
            QLabel {
                color: #bac2de;
            }
            QScrollBar:vertical {
                background-color: #1e1e2e;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #45475a;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #585b70;
            }
        """)
        # Colores para gráficos en tema oscuro
        self.plot_colors = {
            'bg': '#1e1e2e',
            'grid': '#45475a',
            'eda': '#a6e3a1',
            'pulso': '#89b4fa',
            'picos': '#f38ba8',
            'text': '#cdd6f4',
            'line': '#89b4fa',
            'fill': '#89b4fa',
            'traces': '#6c7086',
            'zero': '#f38ba8',
            'peak': '#f9e2af',
            'original': '#6c7086',
            'filtered_eda': '#a6e3a1',
            'filtered_pulso': '#89b4fa',
            'empty_text': '#6c7086'
        }
    
    def apply_light_theme(self):
        """Aplica tema claro."""
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #f5f5f5;
                color: #333333;
                font-family: -apple-system, 'Segoe UI', sans-serif;
                font-size: 12px;
            }
            QPushButton {
                background-color: #e0e0e0;
                border: 1px solid #cccccc;
                border-radius: 6px;
                padding: 8px 16px;
                color: #333333;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #d0d0d0;
            }
            QPushButton:pressed {
                background-color: #c0c0c0;
            }
            QPushButton:disabled {
                background-color: #f0f0f0;
                color: #aaaaaa;
            }
            QSpinBox, QDoubleSpinBox, QComboBox, QLineEdit {
                background-color: #ffffff;
                border: 1px solid #cccccc;
                border-radius: 4px;
                padding: 6px 8px;
                color: #333333;
                min-height: 18px;
                font-size: 13px;
            }
            QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
                border: 1px solid #2196F3;
            }
            QSpinBox::up-button, QSpinBox::down-button,
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
                width: 20px;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #666666;
                margin-right: 5px;
            }
            QTabWidget::pane {
                border: 1px solid #cccccc;
                border-radius: 8px;
                background-color: #ffffff;
            }
            QTabBar::tab {
                background-color: #e8e8e8;
                color: #333333;
                padding: 10px 20px;
                margin-right: 2px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }
            QTabBar::tab:selected {
                background-color: #ffffff;
                color: #2196F3;
            }
            QTabBar::tab:hover:!selected {
                background-color: #f0f0f0;
            }
            QStatusBar {
                background-color: #e8e8e8;
                color: #666666;
                border-top: 1px solid #cccccc;
            }
            QLabel {
                color: #444444;
            }
            QGroupBox {
                font-weight: bold;
                font-size: 11px;
                color: #333333;
                border: 1px solid #cccccc;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
            QScrollBar:vertical {
                background-color: #f0f0f0;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background-color: #cccccc;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #aaaaaa;
            }
        """)
        # Colores para gráficos en tema claro
        self.plot_colors = {
            'bg': '#ffffff',
            'grid': '#e0e0e0',
            'eda': '#4CAF50',
            'pulso': '#2196F3',
            'picos': '#f44336',
            'text': '#333333',
            'line': '#2196F3',
            'fill': '#2196F3',
            'traces': '#cccccc',
            'zero': '#f44336',
            'peak': '#FF9800',
            'original': '#999999',
            'filtered_eda': '#4CAF50',
            'filtered_pulso': '#2196F3',
            'empty_text': '#999999'
        }
    
    def toggle_theme(self):
        """Cambia entre tema oscuro y claro."""
        self.dark_theme = not self.dark_theme
        
        if self.dark_theme:
            self.apply_dark_theme()
            self.btn_toggle_theme.setText("☀️ Cambiar a Tema Claro")
        else:
            self.apply_light_theme()
            self.btn_toggle_theme.setText("🌙 Cambiar a Tema Oscuro")
        
        # Actualizar colores de los canvas
        for canvas in [self.canvas_signals, self.canvas_pta, self.canvas_compare, self.canvas_fc, self.canvas_eda_fc]:
            canvas.fig.set_facecolor(self.plot_colors['bg'])
        
        # Redibujar gráficos si hay datos
        if self.processor.eda is not None:
            self.plot_signals()
            self.plot_comparison()
            if self.processor.pta_promedio is not None:
                self.plot_pta()
            if self.processor.fc_eda_resultados is not None:
                self.plot_fc_vs_eda()
        else:
            self.plot_empty()
    
    def plot_empty(self):
        """Dibuja gráficos vacíos iniciales."""
        colors = self.plot_colors
        
        self.canvas_signals.fig.clear()
        self.canvas_signals.fig.set_facecolor(colors['bg'])
        ax = self.canvas_signals.fig.add_subplot(111)
        ax.set_facecolor(colors['bg'])
        ax.text(0.5, 0.5, 'Cargue un archivo para visualizar las señales',
                ha='center', va='center', fontsize=14, color=colors['empty_text'],
                transform=ax.transAxes)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        self.canvas_signals.draw()
        
        self.canvas_pta.fig.clear()
        self.canvas_pta.fig.set_facecolor(colors['bg'])
        ax = self.canvas_pta.fig.add_subplot(111)
        ax.set_facecolor(colors['bg'])
        ax.text(0.5, 0.5, 'Calcule el PTA para visualizar los resultados',
                ha='center', va='center', fontsize=14, color=colors['empty_text'],
                transform=ax.transAxes)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        self.canvas_pta.draw()
        
        self.canvas_compare.fig.clear()
        self.canvas_compare.fig.set_facecolor(colors['bg'])
        ax = self.canvas_compare.fig.add_subplot(111)
        ax.set_facecolor(colors['bg'])
        ax.text(0.5, 0.5, 'Aplique filtros para comparar con la señal original',
                ha='center', va='center', fontsize=14, color=colors['empty_text'],
                transform=ax.transAxes)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        self.canvas_compare.draw()
        
        self.canvas_fc.fig.clear()
        self.canvas_fc.fig.set_facecolor(colors['bg'])
        ax = self.canvas_fc.fig.add_subplot(111)
        ax.set_facecolor(colors['bg'])
        ax.text(0.5, 0.5, 'Calcule FC vs EDA para ver la relación\nentre frecuencia cardíaca y conductancia',
                ha='center', va='center', fontsize=14, color=colors['empty_text'],
                transform=ax.transAxes)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        self.canvas_fc.draw()
        
        self.canvas_eda_fc.fig.clear()
        self.canvas_eda_fc.fig.set_facecolor(colors['bg'])
        ax = self.canvas_eda_fc.fig.add_subplot(111)
        ax.set_facecolor(colors['bg'])
        ax.text(0.5, 0.5, 'Grafique EDA por FC para ver el Z-score\npromediado por rangos de frecuencia cardíaca',
                ha='center', va='center', fontsize=14, color=colors['empty_text'],
                transform=ax.transAxes)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        self.canvas_eda_fc.draw()
    
    def invalidar_resultados_derivados(self, conservar_picos=False):
        """Evita mezclar resultados calculados con parámetros o señales anteriores."""
        if not conservar_picos:
            self.processor.picos_indices = None
            self.processor.picos_valores = None
            self.processor.fc_por_pico = None
            self.lbl_picos.setText("Picos: --")

        for atributo in (
            'pta_promedio', 'pta_ee', 'pta_acumulado', 'pta_acumulado_ee',
            'valores_z_por_pico', 'acumulado_por_pico', 'eda_por_pico',
            'eda_por_pico_norm', 'diff_por_pico', 'tiempos_offset_ms',
            'tiempos_offset_ms_diff', 'fc_eda_resultados',
        ):
            setattr(self.processor, atributo, None)
        self.processor.num_picos_validos = 0
        self.processor.num_picos_excluidos = 0

        self.lbl_fc_info.setText("FC: --")
        self.lbl_eda_fc_info.setText("")
        self.btn_calcular_pta.setEnabled(
            conservar_picos
            and self.processor.picos_indices is not None
            and len(self.processor.picos_indices) > 0
        )
        self.btn_calcular_fc.setEnabled(False)
        self.btn_calcular_eda_fc.setEnabled(False)
        self.btn_export_csv.setEnabled(False)
        self.btn_export_excel.setEnabled(False)
        self.btn_export_fig.setEnabled(False)

    def on_fs_changed(self, value):
        """Callback cuando cambia la frecuencia de muestreo."""
        self.processor.fs = value
        if self.processor.tiempo is not None:
            n = len(self.processor.eda)
            self.processor.tiempo = np.arange(n) / value
            for marcador in self.processor.marcadores_eventos:
                marcador['tiempo_s'] = marcador['indice'] / value
            self.invalidar_resultados_derivados(conservar_picos=False)
            self.plot_signals()
            self.plot_comparison()
            self.statusBar.showMessage(
                "Frecuencia de muestreo actualizada; vuelve a detectar los picos"
            )
    
    def cargar_archivo(self):
        """Carga un archivo de datos con selector de columnas."""
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Seleccionar archivo de datos",
            "", "Archivos de texto (*.txt);;CSV (*.csv);;Todos (*.*)"
        )
        
        if not filepath:
            return
        
        # Cargar vista previa
        success, data, headers, delimiter = self.processor.cargar_datos_preview(filepath)
        
        if not success:
            detalle = self.processor.ultimo_error_carga or "Formato no reconocido"
            QMessageBox.warning(
                self, "Error", f"No se pudo cargar el archivo:\n{detalle}"
            )
            return
        
        # Siempre mostrar el selector de columnas si hay 2 o más columnas
        etiquetas = getattr(self.processor, 'etiquetas_marcador', [])
        dialog = ColumnSelectorDialog(data, headers, self, etiquetas_marcador=etiquetas)
        if dialog.exec_() == QDialog.Accepted:
            col_eda, col_pulso = dialog.get_selected_columns()
        else:
            return

        # Usar el skip_header real detectado por cargar_datos_preview (ej: 9 para BIOPAC)
        skip_header = getattr(self.processor, 'skip_header_biopac', 1 if headers else 0)
        
        # Cargar datos con columnas seleccionadas
        self.processor.fs = self.fs_spin.value()
        success, msg = self.processor.cargar_datos(
            filepath, delimiter=delimiter, skip_header=skip_header,
            col_eda=col_eda, col_pulso=col_pulso
        )
        
        if success:
            self.archivo_actual = filepath
            self.delimiter_actual = delimiter
            self.skip_header_actual = skip_header
            
            self.invalidar_resultados_derivados(conservar_picos=False)
            
            self.lbl_archivo.setText(f"✓ {Path(filepath).name}")
            self.lbl_archivo.setStyleSheet("color: #a6e3a1;")
            
            # Calcular info del archivo
            n_muestras = len(self.processor.eda)
            duracion_s = n_muestras / self.processor.fs
            duracion_min = duracion_s / 60
            
            # Mostrar columnas seleccionadas y estadísticas
            if headers:
                self.lbl_columnas.setText(
                    f"EDA: Col {col_eda} ({headers[col_eda]})\n"
                    f"Pulso: Col {col_pulso} ({headers[col_pulso]})\n"
                    f"📊 {n_muestras:,} muestras ({duracion_min:.1f} min)"
                )
            else:
                self.lbl_columnas.setText(
                    f"EDA: Columna {col_eda}\nPulso: Columna {col_pulso}\n"
                    f"📊 {n_muestras:,} muestras ({duracion_min:.1f} min)"
                )
            
            self.statusBar.showMessage(msg)
            
            self.btn_aplicar_filtros.setEnabled(True)
            self.btn_reset_filtros.setEnabled(True)
            self.btn_normalizar.setEnabled(True)
            self.btn_detectar.setEnabled(True)
            
            self.processor.normalizar()
            self.plot_signals()
            self.plot_comparison()
        else:
            self.lbl_archivo.setText(f"✗ Error al cargar")
            self.lbl_archivo.setStyleSheet("color: #f38ba8;")
            self.lbl_columnas.setText("")
            self.statusBar.showMessage(msg)
            QMessageBox.warning(self, "Error", msg)
    
    def aplicar_filtros(self):
        """Aplica los filtros seleccionados."""
        tipo_map = {
            "Sin filtro": "none",
            "Paso bajo": "lowpass",
            "Paso alto": "highpass",
            "Paso banda": "bandpass",
            "Notch (50/60 Hz)": "notch"
        }
        
        config_eda = {
            'tipo': tipo_map[self.combo_filtro_eda.currentText()],
            'cutoff_low': self.spin_cutoff_low.value(),
            'cutoff_high': self.spin_cutoff_high.value(),
            'order': self.spin_order.value(),
            'notch_freq': self.spin_notch_freq.value()
        }
        
        config_pulso = {
            'tipo': tipo_map[self.combo_filtro_pulso.currentText()],
            'cutoff_low': self.spin_cutoff_low.value(),
            'cutoff_high': self.spin_cutoff_high.value(),
            'order': self.spin_order.value(),
            'notch_freq': self.spin_notch_freq.value()
        }
        
        try:
            filtros = self.processor.aplicar_filtros(config_eda, config_pulso)
            self.invalidar_resultados_derivados(conservar_picos=False)
            if filtros:
                self.statusBar.showMessage(f"Filtros aplicados: {', '.join(filtros)}")
            else:
                self.statusBar.showMessage("Sin filtros aplicados")
            
            self.plot_signals()
            self.plot_comparison()
            
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Error al aplicar filtros: {str(e)}")
    
    def reset_filtros(self):
        """Restaura las señales originales."""
        if self.processor.eda_raw is not None:
            self.processor.eda = self.processor.eda_raw.copy()
            self.processor.pulso = self.processor.pulso_raw.copy()
            self.processor.normalizar()
            self.processor.filtros_aplicados = []
            self.invalidar_resultados_derivados(conservar_picos=False)
            
            self.combo_filtro_eda.setCurrentIndex(0)
            self.combo_filtro_pulso.setCurrentIndex(0)
            
            self.plot_signals()
            self.plot_comparison()
            self.statusBar.showMessage("Señales restauradas a su estado original")
    
    def normalizar_senales(self):
        """Normaliza las señales restando su valor mínimo."""
        if self.processor.eda is not None:
            # Guardar valores antes de normalizar para mostrar
            min_eda = np.min(self.processor.eda)
            min_pulso = np.min(self.processor.pulso)
            
            # Normalizar
            self.processor.normalizar()
            
            # Actualizar gráficos
            self.plot_signals()
            self.plot_comparison()
            
            self.statusBar.showMessage(
                f"Señales normalizadas: EDA restó {min_eda:.4f}, Pulso restó {min_pulso:.4f}"
            )
    
    def detectar_picos(self):
        """Detecta picos o flancos de subida en la señal de pulso/sincronizador."""
        self.invalidar_resultados_derivados(conservar_picos=False)
        success, msg = self.processor.detectar_picos(
            min_distance_ms=self.spin_peak_dist.value(),
            min_prominence=self.spin_peak_prom.value()
        )

        if success:
            n = len(self.processor.picos_indices)
            self.invalidar_resultados_derivados(conservar_picos=True)
            modo = getattr(self.processor, 'modo_sincronizador', 'picos')
            if modo == 'binario':
                self.lbl_picos.setText(f"🔲 Flancos detectados: {n}")
                self.lbl_picos.setStyleSheet("color: #89b4fa; font-weight: bold;")
            else:
                self.lbl_picos.setText(f"Picos detectados: {n}")
                self.lbl_picos.setStyleSheet("color: #a6e3a1; font-weight: bold;")
            self.btn_calcular_pta.setEnabled(True)
            self.plot_signals()
        else:
            self.lbl_picos.setText("Picos: Error")
            self.lbl_picos.setStyleSheet("color: #f38ba8;")
            QMessageBox.warning(self, "Advertencia", msg)

        self.statusBar.showMessage(msg)
    
    def calcular_pta(self):
        """Calcula el Promedio Activado por Pico."""
        # Obtener método Z-score seleccionado
        metodos = ['por_pico', 'global', 'por_ventana', 'z_mediana_global', 'z_mediana_por_pico']
        metodo_zscore = metodos[self.combo_zscore.currentIndex()]
        escalar_mad = self.chk_mad_escalar.isChecked()
        self.invalidar_resultados_derivados(conservar_picos=True)

        try:
            success, msg = self.processor.calcular_pta(
                tiempo_pre_ms=self.spin_pre.value(),
                tiempo_post_ms=self.spin_post.value(),
                paso_ms=self.spin_paso.value(),
                metodo_zscore=metodo_zscore,
                escalar_mad=escalar_mad
            )
        except Exception as exc:
            success, msg = False, f"No se pudo calcular el PTA: {exc}"
        
        if success:
            self.btn_export_csv.setEnabled(True)
            self.btn_export_excel.setEnabled(True)
            self.btn_export_fig.setEnabled(True)
            self.btn_calcular_fc.setEnabled(True)
            self.btn_calcular_eda_fc.setEnabled(True)
            
            # Mostrar info de FC
            if self.processor.fc_por_pico is not None:
                fc_valid = self.processor.fc_por_pico[~np.isnan(self.processor.fc_por_pico)]
                if len(fc_valid) > 0:
                    self.lbl_fc_info.setText(
                        f"FC: {np.mean(fc_valid):.1f} ± {np.std(fc_valid):.1f} lpm\n"
                        f"Rango: {np.min(fc_valid):.0f} - {np.max(fc_valid):.0f} lpm"
                    )
            
            self.plot_pta()
            self.tabs.setCurrentIndex(1)
        else:
            QMessageBox.warning(self, "Error", msg)
        
        self.statusBar.showMessage(msg)
    
    def seleccionar_todas_ventanas(self):
        """Pone todas las ventanas disponibles en el campo de texto."""
        if self.processor.tiempos_offset_ms_diff is not None:
            ventanas = self.processor.tiempos_offset_ms_diff
            texto = ','.join([f"{int(v)}" for v in ventanas])
            self.txt_ventanas.setText(texto)
    
    def obtener_ventanas_seleccionadas(self):
        """Parsea el campo de texto y devuelve lista de ventanas."""
        texto = self.txt_ventanas.text().strip()
        if not texto:
            return []
        
        ventanas = []
        for parte in texto.split(','):
            try:
                v = float(parte.strip())
                ventanas.append(v)
            except ValueError:
                pass
        return ventanas
    
    def calcular_fc_vs_eda(self):
        """Calcula y grafica la relación FC vs cambios de EDA."""
        resultados = self.processor.calcular_fc_vs_eda(
            fc_min=self.spin_fc_min.value(),
            fc_max=self.spin_fc_max.value(),
            fc_step=self.spin_fc_step.value()
        )
        
        if resultados is not None:
            self.plot_fc_vs_eda()
            self.tabs.setCurrentIndex(3)  # Ir a la pestaña FC vs EDA
            
            # Actualizar info
            conteos = resultados['conteos']
            total = np.sum(conteos)
            self.statusBar.showMessage(f"FC vs EDA calculado: {int(total)} picos analizados")
        else:
            QMessageBox.warning(self, "Error", "No hay datos suficientes para el análisis FC vs EDA")
    
    def parsear_rangos_fc(self):
        """Parsea los rangos de FC del campo de texto."""
        texto = self.txt_rangos_fc.text().strip()
        if not texto:
            return []
        
        rangos = []
        for parte in texto.split(','):
            parte = parte.strip()
            if '-' in parte:
                try:
                    inicio, fin = parte.split('-')
                    inicio = float(inicio.strip())
                    fin = float(fin.strip())
                    if inicio < fin:
                        rangos.append((inicio, fin))
                except (TypeError, ValueError):
                    pass
        return rangos
    
    def calcular_eda_por_fc(self):
        """Calcula y grafica el Z-score de EDA promediado por rangos de FC."""
        if self.processor.valores_z_por_pico is None or self.processor.fc_por_pico is None:
            QMessageBox.warning(self, "Error", "Primero calcula el PTA")
            return
        
        rangos = self.parsear_rangos_fc()
        if not rangos:
            QMessageBox.warning(self, "Error", "Define rangos de FC válidos (ej: 60-70,70-80)")
            return
        
        self.plot_eda_por_fc(rangos)
        self.tabs.setCurrentIndex(4)  # Ir a la pestaña EDA por FC
        self.btn_calcular_eda_fc.setEnabled(True)
    
    def plot_eda_por_fc(self, rangos):
        """Grafica el Z-score de diferencias de EDA promediado por rangos de FC."""
        self.canvas_eda_fc.fig.clear()
        
        colors = self.plot_colors
        ax = self.canvas_eda_fc.fig.add_subplot(111)
        ax.set_facecolor(colors['bg'])
        ax.tick_params(colors=colors['text'])
        ax.xaxis.label.set_color(colors['text'])
        ax.yaxis.label.set_color(colors['text'])
        ax.title.set_color(colors['text'])
        for spine in ax.spines.values():
            spine.set_color(colors['grid'])
        ax.grid(True, alpha=0.3, color=colors['grid'])
        
        # Datos
        tiempos = self.processor.tiempos_offset_ms_diff
        z_por_pico = self.processor.valores_z_por_pico
        fc_por_pico = self.processor.fc_por_pico
        filas_z_validas = np.all(np.isfinite(z_por_pico), axis=1)
        
        # Colores para cada rango
        if self.dark_theme:
            colores = ['#89b4fa', '#fab387', '#f38ba8', '#f9e2af', '#a6e3a1', 
                       '#cba6f7', '#94e2d5', '#eba0ac', '#89dceb', '#b4befe']
        else:
            colores = ['#1e90ff', '#ff8c00', '#dc143c', '#ffd700', '#32cd32',
                       '#9370db', '#20b2aa', '#ff69b4', '#00ced1', '#6495ed']
        
        usar_suavizar = self.chk_eda_fc_suavizar.isChecked()
        mostrar_error = self.chk_eda_fc_error.isChecked()
        
        info_rangos = []
        
        for i, (fc_min, fc_max) in enumerate(rangos):
            # Encontrar picos en este rango de FC
            mask = (
                (fc_por_pico >= fc_min)
                & (fc_por_pico < fc_max)
                & filas_z_validas
            )
            n_picos = np.sum(mask)
            
            if n_picos < 2:
                continue
            
            # Obtener Z-scores para estos picos
            z_en_rango = z_por_pico[mask, :]
            
            # Calcular promedio y error estándar
            promedio = np.nanmean(z_en_rango, axis=0)
            ee = np.nanstd(z_en_rango, axis=0, ddof=1) / np.sqrt(n_picos)
            
            color = colores[i % len(colores)]
            label = f"{int(fc_min)}-{int(fc_max)} lpm (n={n_picos})"
            info_rangos.append(f"{int(fc_min)}-{int(fc_max)}: n={n_picos}")
            
            # Graficar
            if usar_suavizar and len(tiempos) > 3:
                from scipy.interpolate import make_interp_spline
                try:
                    x_smooth = np.linspace(tiempos.min(), tiempos.max(), 100)
                    spl = make_interp_spline(tiempos, promedio, k=min(3, len(tiempos)-1))
                    y_smooth = spl(x_smooth)
                    
                    ax.plot(x_smooth, y_smooth, color=color, linewidth=2, label=label)
                    ax.scatter(tiempos, promedio, color=color, s=25, zorder=5)
                    
                    if mostrar_error:
                        ax.errorbar(tiempos, promedio, yerr=ee, fmt='none',
                                   ecolor=color, alpha=0.5, capsize=3, capthick=1)
                except:
                    ax.plot(tiempos, promedio, color=color, linewidth=2, 
                           marker='o', markersize=4, label=label)
                    if mostrar_error:
                        ax.errorbar(tiempos, promedio, yerr=ee, fmt='none',
                                   ecolor=color, alpha=0.5, capsize=3, capthick=1)
            else:
                ax.plot(tiempos, promedio, color=color, linewidth=2, 
                       marker='o', markersize=4, label=label)
                if mostrar_error:
                    ax.fill_between(tiempos, promedio - ee, promedio + ee,
                                  color=color, alpha=0.2)
        
        # Líneas de referencia
        ax.axhline(y=0, color=colors['text'], linestyle='-', linewidth=0.8, alpha=0.5)
        ax.axvline(x=0, color=colors['peak'], linestyle='--', linewidth=1.5, alpha=0.7)
        
        ax.set_xlabel('Tiempo relativo al pico de pulso (ms)', fontsize=11)
        ax.set_ylabel('Z-Score de Diferencias de EDA', fontsize=11)
        ax.set_title('Z-Score de Diferencias de EDA por Rango de Frecuencia Cardíaca', 
                     fontsize=12, fontweight='bold')
        
        ax.legend(loc='best', facecolor=colors['bg'],
                  edgecolor=colors['grid'], labelcolor=colors['text'], fontsize=9)
        
        try:
            self.canvas_eda_fc.fig.tight_layout()
        except:
            pass
        
        self.canvas_eda_fc.fig.set_facecolor(colors['bg'])
        self.canvas_eda_fc.draw()
        
        # Actualizar info
        self.lbl_eda_fc_info.setText(" | ".join(info_rangos))
        self.statusBar.showMessage(f"EDA por FC: {len(info_rangos)} rangos graficados")
    
    def plot_signals(self):
        """Grafica las señales de EDA y Pulso."""
        self.canvas_signals.fig.clear()
        
        colors = self.plot_colors
        
        ax1 = self.canvas_signals.fig.add_subplot(211)
        ax2 = self.canvas_signals.fig.add_subplot(212, sharex=ax1)
        
        for ax in [ax1, ax2]:
            ax.set_facecolor(colors['bg'])
            ax.tick_params(colors=colors['text'])
            ax.xaxis.label.set_color(colors['text'])
            ax.yaxis.label.set_color(colors['text'])
            ax.title.set_color(colors['text'])
            for spine in ax.spines.values():
                spine.set_color(colors['grid'])
            ax.grid(True, alpha=0.3, color=colors['grid'])
        
        ax1.plot(self.processor.tiempo, self.processor.eda, 
                 color=colors['eda'], linewidth=0.8, label='EDA')
        ax1.set_ylabel('Amplitud (normalizada)', fontsize=10)
        ax1.set_title('Señal de Conductancia (EDA)', fontsize=11, fontweight='bold')
        ax1.legend(loc='upper right', facecolor=colors['bg'], 
                   edgecolor=colors['grid'], labelcolor=colors['text'])
        
        ax2.plot(self.processor.tiempo, self.processor.pulso, 
                 color=colors['pulso'], linewidth=0.8, label='Pulso')
        
        if self.processor.picos_indices is not None:
            ax2.scatter(self.processor.tiempo[self.processor.picos_indices],
                       self.processor.pulso[self.processor.picos_indices],
                       color=colors['picos'], s=30, zorder=5,
                       label=f'Picos (n={len(self.processor.picos_indices)})')
        
        ax2.set_xlabel('Tiempo (s)', fontsize=10)
        ax2.set_ylabel('Amplitud (normalizada)', fontsize=10)
        ax2.set_title('Señal de Pulso (PPG/ECG)', fontsize=11, fontweight='bold')
        ax2.legend(loc='upper right', facecolor=colors['bg'],
                   edgecolor=colors['grid'], labelcolor=colors['text'])

        # --- Dibujar marcadores de eventos en ambos paneles ---
        marcadores = getattr(self.processor, 'marcadores_eventos', [])
        if marcadores:
            # Colores distintos por etiqueta
            etiquetas_unicas = sorted(set(m['etiqueta'] for m in marcadores))
            paleta = ['#f38ba8', '#fab387', '#f9e2af', '#a6e3a1',
                      '#89dceb', '#89b4fa', '#cba6f7', '#eba0ac']
            color_map = {etq: paleta[i % len(paleta)]
                         for i, etq in enumerate(etiquetas_unicas)}
            etiquetas_dibujadas = set()
            for m in marcadores:
                t = m['tiempo_s']
                etq = m['etiqueta']
                color_m = color_map[etq]
                lbl = etq if etq not in etiquetas_dibujadas else None
                for ax in [ax1, ax2]:
                    ax.axvline(x=t, color=color_m, linestyle=':', linewidth=1.2,
                               alpha=0.85, label=lbl, zorder=4)
                    lbl = None  # solo poner label en ax1
                etiquetas_dibujadas.add(etq)
            ax1.legend(loc='upper right', facecolor=colors['bg'],
                       edgecolor=colors['grid'], labelcolor=colors['text'],
                       fontsize=8)

        self.canvas_signals.fig.tight_layout()
        self.canvas_signals.fig.set_facecolor(colors['bg'])
        self.canvas_signals.draw()
    
    def plot_pta(self):
        """Grafica el PTA: diferencias Z (arriba) y acumulado (abajo)."""
        self.canvas_pta.fig.clear()
        colors = self.plot_colors
        shade_color = '#cba6f7' if self.dark_theme else '#E3D0FF'

        tiempos_plot = self.processor.tiempos_offset_ms_diff
        metodo = getattr(self.processor, 'metodo_zscore_usado', '')
        metodo_label = {
            'por_pico':           'Z por pico',
            'global':             'Z global',
            'por_ventana':        'Z por ventana',
            'z_mediana_global':   'Z-mediana global',
            'z_mediana_por_pico': 'Z-mediana por pico',
        }.get(metodo, metodo)

        def _estilizar(ax):
            ax.set_facecolor(colors['bg'])
            ax.tick_params(colors=colors['text'])
            ax.xaxis.label.set_color(colors['text'])
            ax.yaxis.label.set_color(colors['text'])
            ax.title.set_color(colors['text'])
            for spine in ax.spines.values():
                spine.set_color(colors['grid'])
            ax.grid(True, alpha=0.3, color=colors['grid'])

        # ── Subgráfica superior: PTA de diferencias Z ──────────────────────
        ax1 = self.canvas_pta.fig.add_subplot(211)
        _estilizar(ax1)

        n_traces = min(100, self.processor.valores_z_por_pico.shape[0])
        for i in range(n_traces):
            ax1.plot(tiempos_plot,
                     self.processor.valores_z_por_pico[i, :],
                     color=colors['traces'], alpha=0.12, linewidth=0.5)

        ax1.fill_between(tiempos_plot,
                         self.processor.pta_promedio - self.processor.pta_ee,
                         self.processor.pta_promedio + self.processor.pta_ee,
                         alpha=0.3, color=colors['fill'], label='± 1 EE')
        ax1.plot(tiempos_plot, self.processor.pta_promedio,
                 color=colors['line'], linewidth=2.5, label='Promedio Z')
        ax1.axhline(y=0, color=colors['zero'], linestyle='--',
                    linewidth=1.2, alpha=0.8)
        ax1.axvline(x=0, color=colors['peak'], linestyle='--',
                    linewidth=1.8, alpha=0.9, label='Pico de Pulso')
        ax1.axvspan(tiempos_plot[0], 0, alpha=0.08, color=shade_color)
        es_mediana = metodo in ('z_mediana_global', 'z_mediana_por_pico')
        escalar_mad = getattr(self.processor, 'escalar_mad_usado', True)
        if es_mediana:
            ylabel_dif = 'Z-mediana (MAD escalado)' if escalar_mad else 'Z-mediana (MAD crudo)'
            ylabel_acu = 'Acumulado Z-mediana (Σ)' 
        else:
            ylabel_dif = 'Z (diferencias EDA)'
            ylabel_acu = 'Acumulado Z (Σ diferencias)'
        ax1.set_ylabel(ylabel_dif, fontsize=10)
        ax1.set_title(f'PTA — Diferencias consecutivas ({metodo_label})',
                      fontsize=11, fontweight='bold')
        ax1.legend(loc='upper right', facecolor=colors['bg'],
                   edgecolor=colors['grid'], labelcolor=colors['text'],
                   fontsize=9)

        # ── Subgráfica inferior: Acumulado de Z ────────────────────────────
        ax2 = self.canvas_pta.fig.add_subplot(212, sharex=ax1)
        _estilizar(ax2)

        if self.processor.pta_acumulado is not None:
            acu = self.processor.pta_acumulado
            acu_ee = self.processor.pta_acumulado_ee

            # Trazas individuales del acumulado
            n_traces_acu = min(100, self.processor.acumulado_por_pico.shape[0])
            for i in range(n_traces_acu):
                fila = self.processor.acumulado_por_pico[i, :]
                if not np.any(np.isnan(fila)):
                    ax2.plot(tiempos_plot, fila,
                             color=colors['traces'], alpha=0.12, linewidth=0.5)

            ax2.fill_between(tiempos_plot, acu - acu_ee, acu + acu_ee,
                             alpha=0.3, color=colors['fill'], label='± 1 EE')
            ax2.plot(tiempos_plot, acu,
                     color=colors['line'], linewidth=2.5, label='Acumulado promedio')
            ax2.axhline(y=0, color=colors['zero'], linestyle='--',
                        linewidth=1.2, alpha=0.8)
            ax2.axvline(x=0, color=colors['peak'], linestyle='--',
                        linewidth=1.8, alpha=0.9, label='Pico de Pulso')
            ax2.axvspan(tiempos_plot[0], 0, alpha=0.08, color=shade_color)
            ax2.set_ylabel(ylabel_acu, fontsize=10)
            ax2.set_title('PTA — Acumulado de diferencias Z',
                          fontsize=11, fontweight='bold')
            ax2.legend(loc='upper right', facecolor=colors['bg'],
                       edgecolor=colors['grid'], labelcolor=colors['text'],
                       fontsize=9)

        ax2.set_xlabel('Offset respecto al Pico de Pulso (ms)', fontsize=10)

        self.canvas_pta.fig.tight_layout(h_pad=2.5)
        self.canvas_pta.fig.set_facecolor(colors['bg'])
        self.canvas_pta.draw()
    
    def plot_comparison(self):
        """Grafica comparación entre señal original y filtrada."""
        if self.processor.eda_raw is None:
            return
            
        self.canvas_compare.fig.clear()
        
        colors = self.plot_colors
        
        ax1 = self.canvas_compare.fig.add_subplot(211)
        ax2 = self.canvas_compare.fig.add_subplot(212, sharex=ax1)
        
        for ax in [ax1, ax2]:
            ax.set_facecolor(colors['bg'])
            ax.tick_params(colors=colors['text'])
            ax.xaxis.label.set_color(colors['text'])
            ax.yaxis.label.set_color(colors['text'])
            ax.title.set_color(colors['text'])
            for spine in ax.spines.values():
                spine.set_color(colors['grid'])
            ax.grid(True, alpha=0.3, color=colors['grid'])
        
        eda_raw_norm = self.processor.eda_raw - np.min(self.processor.eda_raw)
        ax1.plot(self.processor.tiempo, eda_raw_norm, 
                 color=colors['original'], linewidth=0.8, alpha=0.6, label='Original')
        ax1.plot(self.processor.tiempo, self.processor.eda, 
                 color=colors['filtered_eda'], linewidth=1, label='Procesada')
        ax1.set_ylabel('Amplitud', fontsize=10)
        ax1.set_title('Comparación EDA: Original vs Procesada', fontsize=11, fontweight='bold')
        ax1.legend(loc='upper right', facecolor=colors['bg'],
                   edgecolor=colors['grid'], labelcolor=colors['text'])
        
        pulso_raw_norm = self.processor.pulso_raw - np.min(self.processor.pulso_raw)
        ax2.plot(self.processor.tiempo, pulso_raw_norm, 
                 color=colors['original'], linewidth=0.8, alpha=0.6, label='Original')
        ax2.plot(self.processor.tiempo, self.processor.pulso, 
                 color=colors['filtered_pulso'], linewidth=1, label='Procesada')
        ax2.set_xlabel('Tiempo (s)', fontsize=10)
        ax2.set_ylabel('Amplitud', fontsize=10)
        ax2.set_title('Comparación Pulso: Original vs Procesada', fontsize=11, fontweight='bold')
        ax2.legend(loc='upper right', facecolor=colors['bg'],
                   edgecolor=colors['grid'], labelcolor=colors['text'])
        
        self.canvas_compare.fig.tight_layout()
        self.canvas_compare.fig.set_facecolor(colors['bg'])
        self.canvas_compare.draw()
    
    def plot_fc_vs_eda(self):
        """Grafica la relación entre frecuencia cardíaca y cambios de conductancia."""
        if self.processor.fc_eda_resultados is None:
            return
        
        self.canvas_fc.fig.clear()
        
        colors = self.plot_colors
        resultados = self.processor.fc_eda_resultados
        
        ax = self.canvas_fc.fig.add_subplot(111)
        ax.set_facecolor(colors['bg'])
        ax.tick_params(colors=colors['text'])
        ax.xaxis.label.set_color(colors['text'])
        ax.yaxis.label.set_color(colors['text'])
        ax.title.set_color(colors['text'])
        for spine in ax.spines.values():
            spine.set_color(colors['grid'])
        ax.grid(True, alpha=0.3, color=colors['grid'])
        
        fc_centers = resultados['fc_centers']
        ventanas_ms = resultados['ventanas_ms']
        promedios = resultados['promedios']
        errores = resultados['errores']
        conteos = resultados['conteos']
        
        # Obtener ventanas seleccionadas del campo de texto
        ventanas_seleccionadas = self.obtener_ventanas_seleccionadas()
        
        # Si no hay ventanas especificadas, mostrar todas
        if not ventanas_seleccionadas:
            ventanas_seleccionadas = list(ventanas_ms)
        
        # Encontrar las ventanas más cercanas a las seleccionadas
        ventanas_a_graficar = []
        for vs in ventanas_seleccionadas:
            # Encontrar la ventana más cercana en ventanas_ms
            diferencias = np.abs(ventanas_ms - vs)
            idx_cercano = np.argmin(diferencias)
            if diferencias[idx_cercano] < 50:  # tolerancia de 50ms
                if idx_cercano not in ventanas_a_graficar:
                    ventanas_a_graficar.append(idx_cercano)
        
        # Si no se encontró ninguna, graficar todas
        if not ventanas_a_graficar:
            ventanas_a_graficar = list(range(len(ventanas_ms)))
        
        # Colores para cada ventana temporal
        if self.dark_theme:
            colores_lineas = ['#89b4fa', '#fab387', '#f38ba8', '#f9e2af', '#a6e3a1', 
                              '#cba6f7', '#94e2d5', '#eba0ac', '#89dceb', '#b4befe']
        else:
            colores_lineas = ['#1e90ff', '#ff8c00', '#dc143c', '#ffd700', '#32cd32',
                              '#9370db', '#20b2aa', '#ff69b4', '#00ced1', '#6495ed']
        
        usar_curvas = self.chk_curvas.isChecked()
        mostrar_error = self.chk_error.isChecked()
        
        color_idx = 0
        ventanas_graficadas = 0
        
        # Graficar una línea por cada ventana temporal seleccionada
        for j in ventanas_a_graficar:
            ventana = ventanas_ms[j]
            
            # Obtener datos válidos
            y_data = promedios[:, j]
            y_error = errores[:, j]
            mask = ~np.isnan(y_data)
            
            if np.sum(mask) > 1:
                x_valid = fc_centers[mask]
                y_valid = y_data[mask]
                e_valid = y_error[mask]
                
                # Etiqueta para la leyenda
                if ventana < 0:
                    label = f"{int(ventana)} ms"
                elif ventana == 0:
                    label = "0 ms"
                else:
                    label = f"+{int(ventana)} ms"
                
                color = colores_lineas[color_idx % len(colores_lineas)]
                color_idx += 1
                
                if usar_curvas and len(x_valid) > 3:
                    # Interpolación spline para curvas suaves
                    from scipy.interpolate import make_interp_spline
                    try:
                        # Crear puntos suaves
                        x_smooth = np.linspace(x_valid.min(), x_valid.max(), 100)
                        spl = make_interp_spline(x_valid, y_valid, k=min(3, len(x_valid)-1))
                        y_smooth = spl(x_smooth)
                        
                        # Graficar línea suave
                        ax.plot(x_smooth, y_smooth, color=color, linewidth=2, label=label)
                        
                        # Puntos originales
                        ax.scatter(x_valid, y_valid, color=color, s=25, zorder=5)
                        
                        # Error estándar: usar barras de error en puntos originales (no interpolar)
                        if mostrar_error and not np.all(np.isnan(e_valid)):
                            ax.errorbar(x_valid, y_valid, yerr=e_valid, fmt='none',
                                       ecolor=color, alpha=0.5, capsize=3, capthick=1)
                    except:
                        # Si falla la interpolación, usar línea recta
                        ax.plot(x_valid, y_valid, color=color, linewidth=2, 
                               marker='o', markersize=4, label=label)
                        if mostrar_error and not np.all(np.isnan(e_valid)):
                            ax.errorbar(x_valid, y_valid, yerr=e_valid, fmt='none',
                                       ecolor=color, alpha=0.5, capsize=3, capthick=1)
                else:
                    # Línea recta con marcadores
                    ax.plot(x_valid, y_valid, color=color, linewidth=2, 
                           marker='o', markersize=4, label=label)
                    if mostrar_error and not np.all(np.isnan(e_valid)):
                        ax.fill_between(x_valid, y_valid - e_valid, y_valid + e_valid,
                                      color=color, alpha=0.2)
                
                ventanas_graficadas += 1
        
        # Línea de referencia en y=0
        ax.axhline(y=0, color=colors['text'], linestyle='-', linewidth=0.8, alpha=0.5)
        
        ax.set_xlabel('Frecuencia de Pulso (lpm)', fontsize=11)
        ax.set_ylabel('Z-Score de Diferencias de EDA', fontsize=11)
        
        # Título con estadísticas
        n_total = int(np.sum(conteos))
        ax.set_title(f'Z-Score de Diferencias de EDA vs Frecuencia Cardíaca (n={n_total} picos)', 
                     fontsize=12, fontweight='bold')
        
        # Leyenda
        if ventanas_graficadas > 6:
            ax.legend(loc='center left', bbox_to_anchor=(1.02, 0.5),
                      facecolor=colors['bg'], edgecolor=colors['grid'], 
                      labelcolor=colors['text'], fontsize=8, title='Ventana')
            self.canvas_fc.fig.subplots_adjust(right=0.82)
        else:
            ax.legend(loc='best', facecolor=colors['bg'],
                      edgecolor=colors['grid'], labelcolor=colors['text'],
                      fontsize=9, title='Ventana')
            try:
                self.canvas_fc.fig.tight_layout()
            except:
                pass
        
        self.canvas_fc.fig.set_facecolor(colors['bg'])
        self.canvas_fc.draw()
    
    def exportar_csv(self):
        """Exporta resultados a CSV."""
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Guardar CSV", "resultados_pta.csv", "CSV (*.csv)"
        )
        if filepath:
            try:
                success, msg = self.processor.exportar_csv(filepath)
                self.statusBar.showMessage(msg)
                if success:
                    QMessageBox.information(self, "Éxito", msg)
            except Exception as exc:
                QMessageBox.warning(self, "Error", f"No se pudo exportar el CSV: {exc}")
    
    def exportar_excel(self):
        """Exporta resultados a Excel."""
        filepath, _ = QFileDialog.getSaveFileName(
            self, "Guardar Excel", "resultados_pta.xlsx", "Excel (*.xlsx)"
        )
        if filepath:
            try:
                success, msg = self.processor.exportar_excel(filepath)
                self.statusBar.showMessage(msg)
                if success:
                    QMessageBox.information(self, "Éxito", msg)
            except Exception as exc:
                QMessageBox.warning(self, "Error", f"No se pudo exportar Excel: {exc}")
    
    def exportar_figuras(self):
        """Exporta las figuras actuales."""
        folder = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta")
        if folder:
            try:
                self.canvas_signals.fig.savefig(
                    f"{folder}/senales.png", dpi=300, 
                    facecolor='#1e1e2e', edgecolor='none', bbox_inches='tight'
                )
                
                if self.processor.pta_promedio is not None:
                    self.canvas_pta.fig.savefig(
                        f"{folder}/pta.png", dpi=300,
                        facecolor='#1e1e2e', edgecolor='none', bbox_inches='tight'
                    )
                
                self.canvas_compare.fig.savefig(
                    f"{folder}/comparacion.png", dpi=300,
                    facecolor='#1e1e2e', edgecolor='none', bbox_inches='tight'
                )
                
                self.statusBar.showMessage(f"Figuras guardadas en {folder}")
                QMessageBox.information(self, "Éxito", f"Figuras guardadas en:\n{folder}")
                
            except Exception as e:
                QMessageBox.warning(self, "Error", f"Error al guardar figuras: {str(e)}")


# =============================================================================
# PUNTO DE ENTRADA
# =============================================================================
def main():
    """Función principal."""
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    # Usar fuente del sistema (compatible con Mac, Windows, Linux)
    if platform.system() == 'Darwin':  # macOS
        font = QFont(".AppleSystemUIFont", 10)  # Fuente del sistema macOS
    elif platform.system() == 'Windows':
        font = QFont("Segoe UI", 10)
    else:  # Linux
        font = QFont("Ubuntu", 10)
    app.setFont(font)
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
