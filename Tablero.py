import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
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


def limpiar_columna_numerica(serie):
    if pd.api.types.is_numeric_dtype(serie):
        return pd.to_numeric(serie, downcast='float').fillna(0)
    limpia = (
        serie.astype(str)
        .str.replace('$', '', regex=False)
        .str.replace(',', '', regex=False)
        .str.strip()
    )
    return pd.to_numeric(limpia, errors='coerce').fillna(0)


def filtrar_base_comun(df):
    if 'Institucion' in df.columns:
        df = df.rename(columns={'Institucion': 'Institución'})

    if 'Sector' in df.columns:
        df = df[df['Sector'].astype(str).str.upper().str.strip() != 'BANCA DE DESARROLLO']
        df = df.drop(columns=['Sector'])

    inst_limpia = df['Institución'].astype(str).str.upper().str.strip()
    df = df[~inst_limpia.isin(BANCOS_DESARROLLO)]

    df['Tipo de Cartera'] = df['Tipo de Cartera'].fillna('DESCONOCIDO').astype(str).str.upper().str.strip()
    df = df[df['Tipo de Cartera'].isin(CARTERAS_VALIDAS)]

    df['Periodo'] = df['Periodo'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
    df['Estado'] = df['Estado'].fillna('DESCONOCIDO').astype(str).str.upper().str.strip()
    df['Institución'] = df['Institución'].astype(str).str.strip()
    return df


# ==============================================================================
# 3. CARGA DE DATOS OPTIMIZADA EN MEMORIA (2025 + 2026)
# ==============================================================================
@st.cache_data
def cargar_datos():
    # --- VIVIENDA (Solo columnas necesarias + pre-agrupación) ---
    cols_viv = {
        'Periodo', 'Estado', 'Sector', 'Institución', 'Institucion',
        'Tipo de Cartera', 'Género', 'Etapa de Deterioro',
        'Saldo Total', 'Número de Créditos'
    }
    archivos_viv = [
        'Base_Maestra_Vivienda_2025_VF4.xlsx',
        'Base_Maestra_Vivienda_2026_VF4.xlsx'
    ]
    dfs_viv = []
    for archivo in archivos_viv:
        try:
            df_temp = pd.read_excel(
                archivo,
                sheet_name='Base_Maestra',
                usecols=lambda c: str(c).strip() in cols_viv
            )
            df_temp = filtrar_base_comun(df_temp)
            for col in ['Saldo Total', 'Número de Créditos', 'Etapa de Deterioro']:
                if col in df_temp.columns:
                    df_temp[col] = limpiar_columna_numerica(df_temp[col])
            df_temp['Género'] = df_temp['Género'].fillna('Desconocido').astype(str).str.strip()

            df_temp = (
                df_temp.groupby(
                    ['Periodo', 'Estado', 'Institución', 'Tipo de Cartera', 'Género', 'Etapa de Deterioro'],
                    as_index=False
                )[['Saldo Total', 'Número de Créditos']].sum()
            )
            dfs_viv.append(df_temp)
            del df_temp
            gc.collect()
        except Exception as e:
            st.warning(f"No se pudo cargar {archivo}: {e}")

    df_viv = pd.concat(dfs_viv, ignore_index=True) if dfs_viv else pd.DataFrame()
    del dfs_viv
    gc.collect()

    # --- CONSUMO RC_ALL (Solo 15 columnas + pre-agrupación por Estado/Banco) ---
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
    dfs_rc = []
    for archivo_zip in archivos_rc:
        try:
            with zipfile.ZipFile(archivo_zip, 'r') as z:
                archivo_csv = [f for f in z.namelist() if f.endswith('.csv') and '__MACOSX' not in f][0]
                with z.open(archivo_csv) as f:
                    df_temp = pd.read_csv(
                        f,
                        low_memory=False,
                        usecols=lambda c: str(c).strip() in cols_rc
                    )
            df_temp = filtrar_base_comun(df_temp)
            cols_presentes = [c for c in num_cols_rc if c in df_temp.columns]
            for col in cols_presentes:
                df_temp[col] = limpiar_columna_numerica(df_temp[col])

            # Colapsamos rangos demográficos (edades, ingresos) para liberar ~95% de RAM
            df_temp = (
                df_temp.groupby(['Periodo', 'Estado', 'Institución', 'Tipo de Cartera'], as_index=False)[cols_presentes]
                .sum()
            )
            dfs_rc.append(df_temp)
            del df_temp
            gc.collect()
        except Exception as e:
            st.warning(f"No se pudo cargar {archivo_zip}: {e}")

    if dfs_rc:
        df_rc = pd.concat(dfs_rc, ignore_index=True)
        del dfs_rc
        gc.collect()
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
