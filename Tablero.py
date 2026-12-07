import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import openpyxl
import zipfile
import gc

# 1. CONFIGURACIÓN DE LA PÁGINA WEB
st.set_page_config(page_title="Tablero Competitivo", layout="wide", initial_sidebar_state="expanded")
st.title("Inteligencia Competitiva: Top 5 + Proximidad BanCoppel")

# ==============================================================================
# 2. CONFIGURACIÓN EDITABLE DE GRUPOS BANCARIOS (ACTUALIZAR CADA BIMESTRE)
# ==============================================================================
BANCOS_G7 = {
    'BBVA': ['BBVA'],
    'Banorte': ['BANORTE'],
    'Santander': ['SANTANDER'],
    'Citibanamex / Banamex': ['CITIBANAMEX', 'BANAMEX'],
    'HSBC': ['HSBC'],
    'Scotiabank': ['SCOTIABANK'],
    'Inbursa': ['INBURSA'],
}

BANCOS_NEOBANCOS = {
    'Bineo': ['BINEO'],
    'Plata': ['PLATA'],
    'Ualá': ['UALÁ', 'UALA'],
    'Bankaool': ['BANKAOOL', 'BANKOOL'],
    'Hey Banco': ['HEY'],
    'Kapital': ['KAPITAL'],
    'Openbank': ['OPENBANK', 'OPEN BANK'],
    'Revolut': ['REVOLUT'],
}

SIMILARES_POR_CARTERA = {
    'TARJETAS DE CRÉDITO': {
        'Inbursa': ['INBURSA'],
        'Revolut': ['REVOLUT'],
        'Banco Azteca': ['AZTECA'],
        'Ualá': ['UALÁ', 'UALA'],
        'Openbank': ['OPENBANK', 'OPEN BANK'],
    },
    'NÓMINA': {
        'Bankaool': ['BANKAOOL', 'BANKOOL'],
        'Banregio': ['BANREGIO', 'BANCO REGIONAL'],
        'Multiva': ['MULTIVA'],
    },
    'HIPOTECARIO': {
        'Banco del Bajío': ['BAJÍO', 'BAJIO'],
        'Afirme': ['AFIRME'],
        'Banca Mifel': ['MIFEL'],
        'Multiva': ['MULTIVA'],
    },
    'PERSONALES': {
        'Multiva': ['MULTIVA'],
        'Scotiabank': ['SCOTIABANK'],
        'Compartamos': ['COMPARTAMOS'],
        'Ualá': ['UALÁ', 'UALA'],
        'Hey Banco': ['HEY'],
        'Banco Azteca': ['AZTECA'],
        'Banfeliz': ['BANFELIZ'],
    },
    'AUTOMOTRIZ': {
        'Actinver': ['ACTINVER'],
        'Ford Credit': ['FORD'],
        'Autoexpress': ['AUTOEXPRESS'],
        'Kapital': ['KAPITAL'],
    },
}

BANCOS_DESARROLLO = {
    'BANOBRAS', 'SOCIEDAD HIPOTECARIA FEDERAL', 'NAFIN',
    'BANCOMEXT', 'BANCO DEL BIENESTAR', 'BANJÉRCITO', 'BANJERCITO'
}
CARTERAS_VALIDAS = {'HIPOTECARIO', 'AUTOMOTRIZ', 'NÓMINA', 'PERSONALES', 'TARJETAS DE CRÉDITO'}


def obtener_grupo_origen(institucion_upper):
    if 'BANCOPPEL' in institucion_upper:
        return 'BanCoppel'
    if any(pat in institucion_upper for patrones in BANCOS_G7.values() for pat in patrones):
        return 'G7'
    if any(pat in institucion_upper for patrones in BANCOS_NEOBANCOS.values() for pat in patrones):
        return 'Neobanco'
    return 'Resto del Mercado'


def clasificar_institucion(institucion, cartera):
    inst_upper = str(institucion).upper().strip()
    grupo_origen = obtener_grupo_origen(inst_upper)

    if grupo_origen == 'BanCoppel':
        return 'BanCoppel', 'BanCoppel'

    similares_cartera = SIMILARES_POR_CARTERA.get(cartera, {})
    es_similar = any(pat in inst_upper for patrones in similares_cartera.values() for pat in patrones)

    if es_similar:
        return 'Similares Seleccionados', grupo_origen

    if grupo_origen == 'Neobanco':
        return 'Neobancos', 'Neobanco'

    return grupo_origen, grupo_origen


def construir_aviso_traslape(cartera):
    similares_cartera = SIMILARES_POR_CARTERA.get(cartera, {})
    menciones = []

    for nombre_legible, patrones in similares_cartera.items():
        if any(pat in p_g7 for pat in patrones for p_list in BANCOS_G7.values() for p_g7 in p_list):
            menciones.append(f"**{nombre_legible}** (G7)")
        elif any(pat in p_neo for pat in patrones for p_list in BANCOS_NEOBANCOS.values() for p_neo in p_list):
            menciones.append(f"**{nombre_legible}** (Neobanco)")

    if not menciones:
        return None

    if len(menciones) == 1:
        lista_txt = menciones[0]
        verbo = "se considera"
    else:
        lista_txt = ", ".join(menciones[:-1]) + f" y {menciones[-1]}"
        verbo = "se consideran"

    return (
        f"ℹ️ **Criterio de agrupación ({cartera}):** Para esta cartera, {lista_txt} {verbo} "
        f"dentro del grupo **Similares Seleccionados**."
    )


def a_flotante(valor):
    if valor is None:
        return 0.0
    if isinstance(valor, (int, float)):
        return 0.0 if np.isnan(valor) else float(valor)
    limpio = str(valor).replace('$', '').replace(',', '').strip()
    try:
        return float(limpio)
    except ValueError:
        return 0.0


def limpiar_serie_numerica(serie):
    if pd.api.types.is_numeric_dtype(serie):
        return serie.fillna(0).astype('float32')
    limpia = (
        serie.astype(str)
        .str.replace('$', '', regex=False)
        .str.replace(',', '', regex=False)
        .str.strip()
    )
    return pd.to_numeric(limpia, errors='coerce').fillna(0).astype('float32')


def leer_vivienda_streaming(archivo):
    """Lee archivos Excel grandes fila por fila sin cargar todo el XML en RAM."""
    wb = openpyxl.load_workbook(archivo, read_only=True, data_only=True)
    ws = wb['Base_Maestra'] if 'Base_Maestra' in wb.sheetnames else wb.active
    filas = ws.iter_rows(values_only=True)

    encabezados = [str(h).strip() if h is not None else '' for h in next(filas)]
    idx_map = {nombre: i for i, nombre in enumerate(encabezados)}

    idx_periodo = idx_map.get('Periodo')
    idx_estado = idx_map.get('Estado')
    idx_sector = idx_map.get('Sector')
    idx_inst = idx_map.get('Institución', idx_map.get('Institucion'))
    idx_cartera = idx_map.get('Tipo de Cartera')
    idx_genero = idx_map.get('Género', idx_map.get('Genero'))
    idx_etapa = idx_map.get('Etapa de Deterioro')
    idx_saldo = idx_map.get('Saldo Total')
    idx_cred = idx_map.get('Número de Créditos', idx_map.get('Numero de Creditos'))

    acumulado = {}
    for fila in filas:
        if idx_sector is not None and fila[idx_sector] is not None:
            if str(fila[idx_sector]).upper().strip() == 'BANCA DE DESARROLLO':
                continue

        inst_raw = fila[idx_inst] if idx_inst is not None else None
        if inst_raw is None:
            continue
        inst_str = str(inst_raw).strip()
        if inst_str.upper() in BANCOS_DESARROLLO:
            continue

        cart_raw = fila[idx_cartera] if idx_cartera is not None else None
        if cart_raw is None:
            continue
        cartera = str(cart_raw).upper().strip()
        if cartera not in CARTERAS_VALIDAS:
            continue

        per_raw = fila[idx_periodo] if idx_periodo is not None else None
        if per_raw is None:
            continue
        periodo = str(per_raw).replace('.0', '').strip()

        est_raw = fila[idx_estado] if idx_estado is not None else None
        estado = str(est_raw).upper().strip() if est_raw is not None else 'DESCONOCIDO'

        gen_raw = fila[idx_genero] if idx_genero is not None else None
        genero = str(gen_raw).strip() if gen_raw is not None else 'Desconocido'

        etapa = int(a_flotante(fila[idx_etapa])) if idx_etapa is not None else 0
        saldo = a_flotante(fila[idx_saldo]) if idx_saldo is not None else 0.0
        creditos = a_flotante(fila[idx_cred]) if idx_cred is not None else 0.0

        llave = (periodo, estado, inst_str, cartera, genero, etapa)
        if llave in acumulado:
            acumulado[llave][0] += saldo
            acumulado[llave][1] += creditos
        else:
            acumulado[llave] = [saldo, creditos]

    wb.close()

    registros = [
        (k[0], k[1], k[2], k[3], k[4], k[5], v[0], v[1])
        for k, v in acumulado.items()
    ]
    df_res = pd.DataFrame(
        registros,
        columns=[
            'Periodo', 'Estado', 'Institución', 'Tipo de Cartera',
            'Género', 'Etapa de Deterioro', 'Saldo Total', 'Número de Créditos'
        ]
    )
    df_res['Saldo Total'] = df_res['Saldo Total'].astype('float32')
    df_res['Número de Créditos'] = df_res['Número de Créditos'].astype('float32')
    return df_res


# ==============================================================================
# 3. CARGA DE DATOS ULTRALIGERA (2025 + 2026)
# ==============================================================================
@st.cache_data
def cargar_datos():
    # --- VIVIENDA (Streaming sin cargar XML completo) ---
    archivos_viv = [
        'Base_Maestra_Vivienda_2025_VF4.xlsx',
        'Base_Maestra_Vivienda_2026_VF4.xlsx'
    ]
    dfs_viv = []
    for archivo in archivos_viv:
        try:
            dfs_viv.append(leer_vivienda_streaming(archivo))
            gc.collect()
        except Exception as e:
            st.warning(f"No se pudo cargar {archivo}: {e}")

    df_viv = pd.concat(dfs_viv, ignore_index=True) if dfs_viv else pd.DataFrame()
    del dfs_viv
    gc.collect()

    # --- CONSUMO RC_ALL (Lectura por bloques de 40,000 filas) ---
    cols_rc = {
        'Periodo', 'Estado', 'Sector', 'Institución', 'Institucion',
        'Tipo de Cartera', 'Total de Saldo', 'Saldo Etapa 3',
        'Saldo Total H', 'Saldo Etapa 3 H', 'Saldo Total M', 'Saldo Etapa 3 M',
        'Número de Créditos', 'Total Creditos H', 'Total Creditos M'
    }
    num_cols_rc = [
        'Total de Saldo', 'Saldo Etapa 3',
        'Saldo Total H', 'Saldo Etapa 3 H', 'Saldo Total M', 'Saldo Etapa 3 M',
        'Número de Créditos', 'Total Creditos H', 'Total Creditos M'
    ]
    archivos_rc = [
        'RC_ALL_Cruce_Demografico(VF4)_2025.csv.zip',
        'RC_ALL_Cruce_Demografico(VF4)_2026.csv.zip'
    ]
    bloques_agrupados = []

    for archivo_zip in archivos_rc:
        try:
            with zipfile.ZipFile(archivo_zip, 'r') as z:
                archivo_csv = [f for f in z.namelist() if f.endswith('.csv') and '__MACOSX' not in f][0]
                with z.open(archivo_csv) as f:
                    lector = pd.read_csv(
                        f,
                        low_memory=False,
                        chunksize=40000,
                        usecols=lambda c: str(c).strip() in cols_rc
                    )
                    for chunk in lector:
                        chunk.columns = [str(c).strip() for c in chunk.columns]
                        if 'Institucion' in chunk.columns:
                            chunk = chunk.rename(columns={'Institucion': 'Institución'})

                        if 'Sector' in chunk.columns:
                            chunk = chunk[chunk['Sector'].astype(str).str.upper().str.strip() != 'BANCA DE DESARROLLO']
                            chunk = chunk.drop(columns=['Sector'])

                        inst_upper = chunk['Institución'].astype(str).str.upper().str.strip()
                        chunk = chunk[~inst_upper.isin(BANCOS_DESARROLLO)]

                        chunk['Tipo de Cartera'] = chunk['Tipo de Cartera'].fillna('DESCONOCIDO').astype(str).str.upper().str.strip()
                        chunk = chunk[chunk['Tipo de Cartera'].isin(CARTERAS_VALIDAS)]

                        if chunk.empty:
                            continue

                        chunk['Periodo'] = chunk['Periodo'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
                        chunk['Estado'] = chunk['Estado'].fillna('DESCONOCIDO').astype(str).str.upper().str.strip()
                        chunk['Institución'] = chunk['Institución'].astype(str).str.strip()

                        cols_presentes = [c for c in num_cols_rc if c in chunk.columns]
                        for col in cols_presentes:
                            chunk[col] = limpiar_serie_numerica(chunk[col])

                        agrupado_chunk = (
                            chunk.groupby(['Periodo', 'Estado', 'Institución', 'Tipo de Cartera'], as_index=False)[cols_presentes]
                            .sum()
                        )
                        bloques_agrupados.append(agrupado_chunk)
                        del chunk
            gc.collect()
        except Exception as e:
            st.warning(f"No se pudo cargar {archivo_zip}: {e}")

    if bloques_agrupados:
        df_rc = pd.concat(bloques_agrupados, ignore_index=True)
        del bloques_agrupados
        gc.collect()

        cols_num_final = [c for c in num_cols_rc if c in df_rc.columns]
        df_rc = (
            df_rc.groupby(['Periodo', 'Estado', 'Institución', 'Tipo de Cartera'], as_index=False)[cols_num_final]
            .sum()
        )
        df_master = pd.concat([df_viv, df_rc], ignore_index=True)
        del df_viv, df_rc
    else:
        df_master = df_viv

    gc.collect()
    return df_master


df_master = cargar_datos()

# ==============================================================================
# 4. CONSTRUCCIÓN DE LA BARRA LATERAL
# ==============================================================================
st.sidebar.header("🎛️ Filtros del Tablero")

nivel = st.sidebar.radio("Nivel Geográfico", ["Nacional", "Estatal"])

estado_seleccionado = None
if nivel == "Estatal":
    estados_disponibles = [est for est in df_master['Estado'].unique() if est != 'DESCONOCIDO']
    estado_seleccionado = st.sidebar.selectbox("Selecciona un Estado", sorted(estados_disponibles))

periodo_seleccionado = st.sidebar.selectbox("Periodo", sorted(df_master['Periodo'].unique(), reverse=True))
cartera_seleccionada = st.sidebar.selectbox("Tipo de Cartera (Producto)", sorted(df_master['Tipo de Cartera'].unique()))

metrica_seleccionada = st.sidebar.radio("Métrica a Evaluar", ["Saldo Total", "Número de Créditos", "IMOR"])
genero_seleccionado = st.sidebar.selectbox("Género", ["Total", "Hombres", "Mujeres"])

# ==============================================================================
# 5. MOTOR INTELIGENTE ON-THE-FLY (Calcula Rankings e IMOR en vivo)
# ==============================================================================
df_filtrado = df_master[
    (df_master['Periodo'] == periodo_seleccionado) &
    (df_master['Tipo de Cartera'] == cartera_seleccionada)
]

if nivel == "Estatal":
    df_filtrado = df_filtrado[df_filtrado['Estado'] == estado_seleccionado]

df_plot = df_filtrado.copy()
df_agrupado = pd.DataFrame()

if not df_plot.empty:

    if metrica_seleccionada == "IMOR":
        if cartera_seleccionada == "HIPOTECARIO":
            if genero_seleccionado == "Hombres":
                df_plot = df_plot[df_plot['Género'] == 'Hombre']
            elif genero_seleccionado == "Mujeres":
                df_plot = df_plot[df_plot['Género'] == 'Mujer']

            df_plot['Saldo_Eval'] = df_plot['Saldo Total'].fillna(0)
            df_plot['CV_Eval'] = np.where(df_plot['Etapa de Deterioro'] == 3, df_plot['Saldo Total'], 0)
        else:
            if genero_seleccionado == "Hombres":
                df_plot['Saldo_Eval'] = df_plot['Saldo Total H'].fillna(0)
                df_plot['CV_Eval'] = df_plot['Saldo Etapa 3 H'].fillna(0)
            elif genero_seleccionado == "Mujeres":
                df_plot['Saldo_Eval'] = df_plot['Saldo Total M'].fillna(0)
                df_plot['CV_Eval'] = df_plot['Saldo Etapa 3 M'].fillna(0)
            else:
                df_plot['Saldo_Eval'] = df_plot['Total de Saldo'].fillna(0)
                df_plot['CV_Eval'] = df_plot['Saldo Etapa 3'].fillna(0)

        df_agrupado = df_plot.groupby(['Institución'], as_index=False)[['Saldo_Eval', 'CV_Eval']].sum()
        df_agrupado = df_agrupado[df_agrupado['Saldo_Eval'] > 0]

        df_agrupado['Valor_Grafica'] = (df_agrupado['CV_Eval'] / df_agrupado['Saldo_Eval']) * 100
        df_agrupado = df_agrupado[df_agrupado['Valor_Grafica'] > 0]

        df_agrupado = df_agrupado.sort_values(by=['Valor_Grafica', 'Institución'], ascending=[False, True]).reset_index(drop=True)
        df_agrupado['Rank_Final'] = np.arange(1, len(df_agrupado) + 1)

    else:
        if cartera_seleccionada == "HIPOTECARIO":
            if genero_seleccionado == "Hombres":
                df_plot = df_plot[df_plot['Género'] == 'Hombre']
            elif genero_seleccionado == "Mujeres":
                df_plot = df_plot[df_plot['Género'] == 'Mujer']

            df_plot['Valor_Grafica'] = df_plot[metrica_seleccionada].fillna(0)
        else:
            if metrica_seleccionada == "Saldo Total":
                if genero_seleccionado == "Hombres":
                    df_plot['Valor_Grafica'] = df_plot['Saldo Total H'].fillna(0)
                elif genero_seleccionado == "Mujeres":
                    df_plot['Valor_Grafica'] = df_plot['Saldo Total M'].fillna(0)
                else:
                    df_plot['Valor_Grafica'] = df_plot['Total de Saldo'].fillna(0)
            else:
                if genero_seleccionado == "Hombres":
                    df_plot['Valor_Grafica'] = df_plot['Total Creditos H'].fillna(0)
                elif genero_seleccionado == "Mujeres":
                    df_plot['Valor_Grafica'] = df_plot['Total Creditos M'].fillna(0)
                else:
                    df_plot['Valor_Grafica'] = df_plot['Número de Créditos'].fillna(0)

        df_agrupado = df_plot.groupby(['Institución'], as_index=False)['Valor_Grafica'].sum()
        df_agrupado['Valor_Grafica'] = pd.to_numeric(df_agrupado['Valor_Grafica'], errors='coerce').fillna(0)
        df_agrupado = df_agrupado[df_agrupado['Valor_Grafica'] > 0]

        df_agrupado['Rank_Final'] = df_agrupado['Valor_Grafica'].rank(ascending=False, method='min')

    if not df_agrupado.empty:
        clasificaciones = df_agrupado['Institución'].apply(lambda x: clasificar_institucion(x, cartera_seleccionada))
        df_agrupado['Grupo Bancario'] = [c[0] for c in clasificaciones]
        df_agrupado['Grupo_Origen'] = [c[1] for c in clasificaciones]

# ==============================================================================
# 6. LÓGICA DE TOP 5 + PROXIMIDAD BANCOPPEL
# ==============================================================================
if not df_agrupado.empty:

    bancoppel_data = df_agrupado[df_agrupado['Grupo Bancario'] == 'BanCoppel']

    if metrica_seleccionada == "IMOR":
        top_5 = df_agrupado.nsmallest(5, 'Rank_Final').copy()
        df_final = top_5.copy()

        if not bancoppel_data.empty:
            rank_bancoppel = int(bancoppel_data['Rank_Final'].iloc[0])

            if rank_bancoppel > 5:
                rango_bancoppel = df_agrupado[
                    (df_agrupado['Rank_Final'] >= rank_bancoppel - 2) &
                    (df_agrupado['Rank_Final'] <= rank_bancoppel + 2)
                ].copy()
                df_final = pd.concat([top_5, rango_bancoppel], ignore_index=True).drop_duplicates(subset=['Institución'])

        df_final = df_final.sort_values(by='Rank_Final', ascending=True).copy()

    else:
        top_5 = df_agrupado[df_agrupado['Rank_Final'] <= 5].copy()
        df_final = top_5.copy()

        if not bancoppel_data.empty:
            rank_bancoppel = bancoppel_data['Rank_Final'].iloc[0]
            rango_bancoppel = df_agrupado[
                (df_agrupado['Rank_Final'] >= rank_bancoppel - 2) &
                (df_agrupado['Rank_Final'] <= rank_bancoppel + 2)
            ].copy()
            df_final = pd.concat([top_5, rango_bancoppel]).drop_duplicates(subset=['Institución'])

        df_final = df_final.sort_values(by='Rank_Final', ascending=True).copy()

    def formatear_etiqueta_barra(row):
        rank_str = f"# {int(row['Rank_Final'])}"
        if row['Grupo Bancario'] == 'Similares Seleccionados' and row['Grupo_Origen'] in ['G7', 'Neobanco']:
            return f"{rank_str} ({row['Grupo_Origen']})"
        return rank_str

    df_final['Etiqueta_Barra'] = df_final.apply(formatear_etiqueta_barra, axis=1)

    # ==========================================================================
    # 7. CONSTRUCCIÓN DE LA GRÁFICA + BANNER DINÁMICO
    # ==========================================================================
    if not df_final.empty:
        aviso_traslape = construir_aviso_traslape(cartera_seleccionada)
        if aviso_traslape:
            st.info(aviso_traslape)

        colores_grupos = {
            'G7': '#949494',
            'BanCoppel': '#0033A0',
            'Resto del Mercado': '#856798',
            'Similares Seleccionados': '#43A2CA',
            'Neobancos': '#9EBA58'
        }

        formato_hover = '%{x:.2f}%' if metrica_seleccionada == "IMOR" else '%{x:,.0f}'
        df_plot_visual = df_final.iloc[::-1].copy()
        max_valor = df_plot_visual['Valor_Grafica'].max()

        fig = px.bar(
            df_plot_visual,
            x='Valor_Grafica',
            y='Institución',
            orientation='h',
            text='Etiqueta_Barra',
            color='Grupo Bancario',
            custom_data=['Grupo Bancario', 'Grupo_Origen'],
            color_discrete_map=colores_grupos,
            title=f"Ranking {nivel} - {metrica_seleccionada} ({cartera_seleccionada} - {genero_seleccionado})"
        )

        fig.update_layout(
            yaxis={'categoryorder': 'array', 'categoryarray': df_plot_visual['Institución']},
            xaxis={'range': [0, max_valor * 1.18]},
            height=600,
            showlegend=True,
            xaxis_title=metrica_seleccionada + (" (%)" if metrica_seleccionada == "IMOR" else ""),
            yaxis_title=""
        )

        fig.update_traces(
            textposition='outside',
            texttemplate='%{text}',
            hovertemplate=(
                '<b>%{y}</b><br>'
                'Ranking: %{text}<br>'
                'Grupo en Gráfica: %{customdata[0]}<br>'
                'Clasificación Base: %{customdata[1]}<br>'
                'Valor: ' + formato_hover + '<extra></extra>'
            )
        )

        st.plotly_chart(fig, width='stretch')
    else:
        st.warning("No hay datos de instituciones con saldo mayor a cero para este filtro.")
else:
    st.warning("No hay datos de instituciones con saldo mayor a cero para este filtro.")
