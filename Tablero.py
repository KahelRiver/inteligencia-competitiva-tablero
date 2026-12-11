import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import zipfile

# 1. CONFIGURACIÓN DE LA PÁGINA WEB
st.set_page_config(page_title="Tablero Competitivo", layout="wide", initial_sidebar_state="expanded")
st.title("Inteligencia Competitiva: Top 5 + Proximidad BanCoppel")

# ==============================================================================
# 2. CONFIGURACIÓN EDITABLE DE SEGMENTOS Y SIMILARES (ACTUALIZAR CADA CORTE)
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
        'Banco Azteca': ['AZTECA'],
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

ESTADOS_NO_CLASIFICADOS = {
    'DESCONOCIDO', 'SIN CLASIFICAR', 'NO CLASIFICADO', 'NO IDENTIFICADO', 'NAN', 'NONE', ''
}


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


def calcular_ranking_periodo(df_base, df_imora_base, periodo, cartera, nivel, estado, metrica, genero):
    """Calcula el ranking de instituciones para un periodo específico bajo los filtros activos."""
    if metrica == "IMORA":
        if df_imora_base.empty:
            return pd.DataFrame(), pd.DataFrame()

        df_corte = df_imora_base[
            (df_imora_base['Periodo'] == periodo) &
            (df_imora_base['Tipo de Cartera'] == cartera)
        ].copy()

        if df_corte.empty:
            return pd.DataFrame(), pd.DataFrame()

        cols_base = ['Institución', 'Sector_Regulatorio', 'IMORA_Pct']
        cols_extra = [c for c in ['Cartera_Total', 'Cartera_Etapa3', 'Castigos_12M'] if c in df_corte.columns]

        df_rank = df_corte[cols_base + cols_extra].rename(columns={'IMORA_Pct': 'Valor_Grafica'})
        df_rank = df_rank.sort_values(by=['Valor_Grafica', 'Institución'], ascending=[False, True]).reset_index(drop=True)
        df_rank['Rank_Final'] = np.arange(1, len(df_rank) + 1)
        return df_rank, pd.DataFrame()

    df_corte = df_base[
        (df_base['Periodo'] == periodo) &
        (df_base['Tipo de Cartera'] == cartera)
    ].copy()

    mask_nc = df_corte['Estado'].isin(ESTADOS_NO_CLASIFICADOS)
    df_nc = df_corte[mask_nc].copy()
    df_valido = df_corte[~mask_nc].copy()

    if nivel == "Estatal":
        df_valido = df_valido[df_valido['Estado'] == estado]

    if df_valido.empty:
        return pd.DataFrame(), df_nc

    if metrica == "IMOR":
        if genero == "Hombres":
            df_valido['Saldo_Eval'] = df_valido['Saldo Total H']
            df_valido['CV_Eval'] = df_valido['Saldo Etapa 3 H']
        elif genero == "Mujeres":
            df_valido['Saldo_Eval'] = df_valido['Saldo Total M']
            df_valido['CV_Eval'] = df_valido['Saldo Etapa 3 M']
        else:
            df_valido['Saldo_Eval'] = df_valido['Total de Saldo']
            df_valido['CV_Eval'] = df_valido['Saldo Etapa 3']

        df_rank = df_valido.groupby(['Institución'], as_index=False)[['Saldo_Eval', 'CV_Eval']].sum()
        df_rank = df_rank[df_rank['Saldo_Eval'] > 0]
        df_rank['Valor_Grafica'] = (df_rank['CV_Eval'] / df_rank['Saldo_Eval']) * 100
        df_rank = df_rank[df_rank['Valor_Grafica'] > 0]
        df_rank = df_rank.sort_values(by=['Valor_Grafica', 'Institución'], ascending=[False, True]).reset_index(drop=True)
        df_rank['Rank_Final'] = np.arange(1, len(df_rank) + 1)

    else:
        if metrica == "Saldo Total":
            if genero == "Hombres":
                df_valido['Valor_Grafica'] = df_valido['Saldo Total H']
            elif genero == "Mujeres":
                df_valido['Valor_Grafica'] = df_valido['Saldo Total M']
            else:
                df_valido['Valor_Grafica'] = df_valido['Total de Saldo']
        else:
            if genero == "Hombres":
                df_valido['Valor_Grafica'] = df_valido['Total Creditos H']
            elif genero == "Mujeres":
                df_valido['Valor_Grafica'] = df_valido['Total Creditos M']
            else:
                df_valido['Valor_Grafica'] = df_valido['Número de Créditos']

        df_rank = df_valido.groupby(['Institución'], as_index=False)['Valor_Grafica'].sum()
        df_rank = df_rank[df_rank['Valor_Grafica'] > 0]
        df_rank['Rank_Final'] = df_rank['Valor_Grafica'].rank(ascending=False, method='min')

    return df_rank, df_nc


# ==============================================================================
# 3. CARGA DE DATOS COMPACTOS (2025 + 2026 EN < 25 MB DE RAM)
# ==============================================================================
@st.cache_data
def cargar_datos():
    with zipfile.ZipFile('Base_Tablero_Compacta.csv.zip', 'r') as z:
        archivo_csv = [f for f in z.namelist() if f.endswith('.csv') and '__MACOSX' not in f][0]
        with z.open(archivo_csv) as f:
            df = pd.read_csv(f)

    df['Periodo'] = df['Periodo'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
    df['Estado'] = df['Estado'].fillna('DESCONOCIDO').astype(str).str.upper().str.strip()
    df['Institución'] = df['Institución'].astype(str).str.strip()
    df['Tipo de Cartera'] = df['Tipo de Cartera'].astype(str).str.upper().str.strip()
    return df


@st.cache_data
def cargar_datos_imora():
    try:
        with zipfile.ZipFile('IMORA_Nacional_2025_2026.csv.zip', 'r') as z:
            archivo_csv = [f for f in z.namelist() if f.endswith('.csv') and '__MACOSX' not in f][0]
            with z.open(archivo_csv) as f:
                df = pd.read_csv(f)
        df['Periodo'] = df['Periodo'].astype(str).str.replace(r'\.0$', '', regex=True).str.strip()
        df['Institución'] = df['Institución'].astype(str).str.strip()
        df['Tipo de Cartera'] = df['Tipo de Cartera'].astype(str).str.upper().str.strip()
        df['Sector_Regulatorio'] = df['Sector_Regulatorio'].astype(str).str.strip()
        return df
    except FileNotFoundError:
        return pd.DataFrame()


df_master = cargar_datos()
df_imora = cargar_datos_imora()

# ==============================================================================
# 4. CONSTRUCCIÓN DE LA BARRA LATERAL
# ==============================================================================
st.sidebar.header("🎛️ Filtros del Tablero")

metrica_seleccionada = st.sidebar.radio(
    "Métrica a Evaluar",
    ["Saldo Total", "Número de Créditos", "IMOR", "IMORA"]
)

nivel = st.sidebar.radio("Nivel Geográfico", ["Nacional", "Estatal"])

estado_seleccionado = None
if nivel == "Estatal":
    estados_disponibles = [est for est in df_master['Estado'].unique() if est not in ESTADOS_NO_CLASIFICADOS]
    estado_seleccionado = st.sidebar.selectbox("Selecciona un Estado", sorted(estados_disponibles))

if metrica_seleccionada == "IMORA" and not df_imora.empty:
    periodos_disp = sorted(df_imora['Periodo'].unique(), reverse=True)
    carteras_disp = sorted(df_imora['Tipo de Cartera'].unique())
else:
    periodos_disp = sorted(df_master['Periodo'].unique(), reverse=True)
    carteras_disp = sorted(df_master['Tipo de Cartera'].unique())

periodo_seleccionado = st.sidebar.selectbox("Periodo", periodos_disp)
cartera_seleccionada = st.sidebar.selectbox("Tipo de Cartera (Producto)", carteras_disp)
genero_seleccionado = st.sidebar.selectbox("Género", ["Total", "Hombres", "Mujeres"])

if metrica_seleccionada == "IMORA" and (nivel == "Estatal" or genero_seleccionado != "Total"):
    st.warning(
        "📌 La CNBV publica el **IMORA** (Serie Histórica) únicamente consolidado a nivel **Nacional Total** "
        "(sin desglose por entidad federativa ni género). Se muestran las cifras nacionales totales."
    )

# ==============================================================================
# 5. MOTOR INTELIGENTE ON-THE-FLY + COMPARATIVO INTERANUAL (YoY)
# ==============================================================================
df_agrupado, df_no_clasif = calcular_ranking_periodo(
    df_master, df_imora, periodo_seleccionado, cartera_seleccionada,
    nivel, estado_seleccionado, metrica_seleccionada, genero_seleccionado
)

try:
    periodo_anterior = str(int(periodo_seleccionado) - 100)
except ValueError:
    periodo_anterior = ""

df_agrupado_ant, _ = calcular_ranking_periodo(
    df_master, df_imora, periodo_anterior, cartera_seleccionada,
    nivel, estado_seleccionado, metrica_seleccionada, genero_seleccionado
)
hay_comparativo_anual = not df_agrupado_ant.empty

if not df_agrupado.empty:
    if hay_comparativo_anual:
        mapa_rank_ant = df_agrupado_ant.set_index('Institución')['Rank_Final'].to_dict()
        df_agrupado['Rank_Anterior'] = df_agrupado['Institución'].map(mapa_rank_ant)
    else:
        df_agrupado['Rank_Anterior'] = np.nan

    def evaluar_movimiento_anual(row):
        if not hay_comparativo_anual:
            return "", "Sin dato previo", f"Sin base histórica ({periodo_anterior})"
        if pd.isna(row['Rank_Anterior']):
            return "⭐ Nuevo", "⭐ Nuevo", f"No reportaba en {periodo_anterior}"

        rank_act = int(row['Rank_Final'])
        rank_ant = int(row['Rank_Anterior'])
        delta = rank_ant - rank_act

        if delta > 0:
            flecha = f"🟢 +{delta}"
        elif delta < 0:
            flecha = f"🔴 {delta}"
        else:
            flecha = "= 0"

        return flecha, flecha, f"#{rank_ant} en {periodo_anterior} ({flecha})"

    movimientos = df_agrupado.apply(evaluar_movimiento_anual, axis=1)
    df_agrupado['Delta_Corto'] = [m[0] for m in movimientos]
    df_agrupado['Delta_Tabla'] = [m[1] for m in movimientos]
    df_agrupado['Hover_Comparativo'] = [m[2] for m in movimientos]

    clasificaciones = df_agrupado['Institución'].apply(lambda x: clasificar_institucion(x, cartera_seleccionada))
    df_agrupado['Criterio_Cartera'] = [c[0] for c in clasificaciones]
    df_agrupado['Grupo_Bancario_Base'] = [c[1] for c in clasificaciones]

# ==============================================================================
# 6. LÓGICA DE TOP 5 + PROXIMIDAD BANCOPPEL
# ==============================================================================
if not df_agrupado.empty:
    bancoppel_data = df_agrupado[df_agrupado['Criterio_Cartera'] == 'BanCoppel']

    if metrica_seleccionada in ["IMOR", "IMORA"]:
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
        base = f"# {int(row['Rank_Final'])}"
        if row['Criterio_Cartera'] == 'Similares Seleccionados' and row['Grupo_Bancario_Base'] in ['G7', 'Neobanco']:
            base = f"{base} ({row['Grupo_Bancario_Base']})"
        if row['Delta_Corto']:
            return f"{base} | {row['Delta_Corto']}"
        return base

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

        es_tasa = metrica_seleccionada in ["IMOR", "IMORA"]
        formato_hover = '%{x:.2f}%' if es_tasa else '%{x:,.0f}'
        nivel_titulo = "Nacional" if metrica_seleccionada == "IMORA" else nivel
        genero_titulo = "Total" if metrica_seleccionada == "IMORA" else genero_seleccionado

        df_plot_visual = df_final.iloc[::-1].copy()
        max_valor = df_plot_visual['Valor_Grafica'].max()

        subtitulo_yoy = f" vs {periodo_anterior}" if hay_comparativo_anual else ""
        fig = px.bar(
            df_plot_visual,
            x='Valor_Grafica',
            y='Institución',
            orientation='h',
            text='Etiqueta_Barra',
            color='Criterio_Cartera',
            labels={'Criterio_Cartera': 'Criterio para esta Cartera'},
            custom_data=['Criterio_Cartera', 'Grupo_Bancario_Base', 'Hover_Comparativo'],
            color_discrete_map=colores_grupos,
            title=f"Ranking {nivel_titulo} - {metrica_seleccionada} ({cartera_seleccionada} - {genero_titulo} | {periodo_seleccionado}{subtitulo_yoy})"
        )

        fig.update_layout(
            yaxis={'categoryorder': 'array', 'categoryarray': df_plot_visual['Institución']},
            xaxis={'range': [0, max_valor * 1.24]},
            height=600,
            showlegend=True,
            xaxis_title=metrica_seleccionada + (" (%)" if es_tasa else ""),
            yaxis_title=""
        )

        fig.update_traces(
            textposition='outside',
            texttemplate='%{text}',
            hovertemplate=(
                '<b>%{y}</b><br>'
                'Ranking Actual: %{text}<br>'
                'Comparativo Anual: %{customdata[2]}<br>'
                'Criterio para esta Cartera: %{customdata[0]}<br>'
                'Grupo Bancario: %{customdata[1]}<br>'
                'Valor: ' + formato_hover + '<extra></extra>'
            )
        )

        st.plotly_chart(fig, width='stretch')

        # ======================================================================
        # 8. TABLA DESPLEGABLE CON EL RANKING COMPLETO Y VARIACIÓN INTERANUAL
        # ======================================================================
        etiqueta_expander = (
            f"📋 Ver ranking completo de todas las instituciones ({len(df_agrupado)} entidades"
            + (f" — comparativo vs {periodo_anterior})" if hay_comparativo_anual else ")")
        )
        with st.expander(etiqueta_expander, expanded=False):
            df_tabla = df_agrupado.sort_values(by=['Rank_Final', 'Institución'], ascending=[True, True]).copy()
            df_tabla['Posición'] = df_tabla['Rank_Final'].astype(int)
            df_tabla['Pos. Año Ant.'] = df_tabla['Rank_Anterior'].apply(
                lambda x: f"#{int(x)}" if pd.notna(x) else "-"
            )

            col_label_ant = f"Pos. {periodo_anterior}" if hay_comparativo_anual else "Pos. Año Ant."
            df_tabla = df_tabla.rename(columns={
                'Pos. Año Ant.': col_label_ant,
                'Delta_Tabla': 'Var. Ranking',
                'Criterio_Cartera': 'Criterio para esta Cartera',
                'Grupo_Bancario_Base': 'Grupo Bancario',
                'Sector_Regulatorio': 'Sector'
            })

            if metrica_seleccionada == "IMORA":
                tiene_componentes = all(
                    c in df_tabla.columns for c in ['Cartera_Total', 'Cartera_Etapa3', 'Castigos_12M']
                )
                if tiene_componentes:
                    df_tabla['Tot_MDP'] = df_tabla['Cartera_Total'] / 1_000_000
                    df_tabla['E3_MDP'] = df_tabla['Cartera_Etapa3'] / 1_000_000
                    df_tabla['Cast_MDP'] = df_tabla['Castigos_12M'] / 1_000_000

                    df_mostrar = df_tabla[[
                        'Posición', col_label_ant, 'Var. Ranking',
                        'Institución', 'Sector', 'Criterio para esta Cartera', 'Grupo Bancario',
                        'Tot_MDP', 'E3_MDP', 'Cast_MDP', 'Valor_Grafica'
                    ]].rename(columns={
                        'Tot_MDP': 'Cartera Total (MDP)',
                        'E3_MDP': 'Etapa 3 (MDP)',
                        'Cast_MDP': 'Castigos 12M (MDP)',
                        'Valor_Grafica': 'IMORA (%)'
                    })

                    st.dataframe(
                        df_mostrar,
                        hide_index=True,
                        width='stretch',
                        column_config={
                            'Posición': st.column_config.NumberColumn('Posición', format='#%d'),
                            'Cartera Total (MDP)': st.column_config.NumberColumn('Cartera Total (MDP)', format='dollar'),
                            'Etapa 3 (MDP)': st.column_config.NumberColumn('Etapa 3 (MDP)', format='dollar'),
                            'Castigos 12M (MDP)': st.column_config.NumberColumn('Castigos 12M (MDP)', format='dollar'),
                            'IMORA (%)': st.column_config.NumberColumn('IMORA (%)', format='%.2f%%'),
                        }
                    )
                else:
                    df_mostrar = df_tabla[[
                        'Posición', col_label_ant, 'Var. Ranking',
                        'Institución', 'Sector', 'Criterio para esta Cartera', 'Grupo Bancario',
                        'Valor_Grafica'
                    ]].rename(columns={'Valor_Grafica': 'IMORA (%)'})

                    st.dataframe(
                        df_mostrar,
                        hide_index=True,
                        width='stretch',
                        column_config={
                            'Posición': st.column_config.NumberColumn('Posición', format='#%d'),
                            'IMORA (%)': st.column_config.NumberColumn('IMORA (%)', format='%.2f%%'),
                        }
                    )

            elif metrica_seleccionada == "IMOR":
                df_mostrar = df_tabla[[
                    'Posición', col_label_ant, 'Var. Ranking',
                    'Institución', 'Criterio para esta Cartera', 'Grupo Bancario',
                    'Saldo_Eval', 'CV_Eval', 'Valor_Grafica'
                ]].rename(columns={
                    'Saldo_Eval': 'Saldo Total ($)',
                    'CV_Eval': 'Cartera Etapa 3 ($)',
                    'Valor_Grafica': 'IMOR (%)'
                })

                st.dataframe(
                    df_mostrar,
                    hide_index=True,
                    width='stretch',
                    column_config={
                        'Posición': st.column_config.NumberColumn('Posición', format='#%d'),
                        'Saldo Total ($)': st.column_config.NumberColumn('Saldo Total ($)', format='dollar'),
                        'Cartera Etapa 3 ($)': st.column_config.NumberColumn('Cartera Etapa 3 ($)', format='dollar'),
                        'IMOR (%)': st.column_config.NumberColumn('IMOR (%)', format='%.2f%%'),
                    }
                )

            elif metrica_seleccionada == "Saldo Total":
                total_sistema = df_tabla['Valor_Grafica'].sum()
                df_tabla['Saldo_MDP'] = df_tabla['Valor_Grafica'] / 1_000_000
                df_tabla['Participacion'] = (df_tabla['Valor_Grafica'] / total_sistema) * 100

                df_mostrar = df_tabla[[
                    'Posición', col_label_ant, 'Var. Ranking',
                    'Institución', 'Criterio para esta Cartera', 'Grupo Bancario',
                    'Saldo_MDP', 'Valor_Grafica', 'Participacion'
                ]].rename(columns={
                    'Saldo_MDP': 'Saldo (MDP)',
                    'Valor_Grafica': 'Saldo Total ($)',
                    'Participacion': 'Participación (%)'
                })

                st.dataframe(
                    df_mostrar,
                    hide_index=True,
                    width='stretch',
                    column_config={
                        'Posición': st.column_config.NumberColumn('Posición', format='#%d'),
                        'Saldo (MDP)': st.column_config.NumberColumn('Saldo (MDP)', format='dollar'),
                        'Saldo Total ($)': st.column_config.NumberColumn('Saldo Total ($)', format='dollar'),
                        'Participación (%)': st.column_config.NumberColumn('Participación (%)', format='%.2f%%'),
                    }
                )

            else:  # Número de Créditos
                total_sistema = df_tabla['Valor_Grafica'].sum()
                df_tabla['Participacion'] = (df_tabla['Valor_Grafica'] / total_sistema) * 100

                df_mostrar = df_tabla[[
                    'Posición', col_label_ant, 'Var. Ranking',
                    'Institución', 'Criterio para esta Cartera', 'Grupo Bancario',
                    'Valor_Grafica', 'Participacion'
                ]].rename(columns={
                    'Valor_Grafica': 'Número de Créditos',
                    'Participacion': 'Participación (%)'
                })

                st.dataframe(
                    df_mostrar,
                    hide_index=True,
                    width='stretch',
                    column_config={
                        'Posición': st.column_config.NumberColumn('Posición', format='#%d'),
                        'Número de Créditos': st.column_config.NumberColumn('Número de Créditos', format='localized'),
                        'Participación (%)': st.column_config.NumberColumn('Participación (%)', format='%.2f%%'),
                    }
                )
    else:
        st.warning("No hay datos de instituciones con información disponible para este filtro.")
else:
    st.warning("No hay datos de instituciones con información disponible para este filtro.")

# ==============================================================================
# 9. NOTA AL PIE SOBRE REGISTROS "DESCONOCIDO" / "SIN CLASIFICAR"
# ==============================================================================
if nivel == "Nacional" and metrica_seleccionada != "IMORA":
    st.divider()
    if metrica_seleccionada == "Saldo Total":
        col_saldo = (
            'Saldo Total H' if genero_seleccionado == "Hombres"
            else ('Saldo Total M' if genero_seleccionado == "Mujeres" else 'Total de Saldo')
        )
        saldo_nc = df_no_clasif[col_saldo].sum() if not df_no_clasif.empty else 0.0
        st.caption(
            f"📌 La base de datos reporta registros en **\"DESCONOCIDO\" / \"SIN CLASIFICAR\"** "
            f"(excluidos de las gráficas y del ranking) con un saldo de **${saldo_nc:,.2f}** "
            f"(**${saldo_nc / 1_000_000:,.2f} MDP**)."
        )
    elif metrica_seleccionada == "Número de Créditos":
        col_cred = (
            'Total Creditos H' if genero_seleccionado == "Hombres"
            else ('Total Creditos M' if genero_seleccionado == "Mujeres" else 'Número de Créditos')
        )
        cred_nc = df_no_clasif[col_cred].sum() if not df_no_clasif.empty else 0.0
        st.caption(
            f"📌 La base de datos reporta registros en **\"DESCONOCIDO\" / \"SIN CLASIFICAR\"** "
            f"(excluidos de las gráficas y del ranking) con **{cred_nc:,.0f} créditos**."
        )
    else:  # IMOR
        col_saldo = (
            'Saldo Total H' if genero_seleccionado == "Hombres"
            else ('Saldo Total M' if genero_seleccionado == "Mujeres" else 'Total de Saldo')
        )
        col_cv = (
            'Saldo Etapa 3 H' if genero_seleccionado == "Hombres"
            else ('Saldo Etapa 3 M' if genero_seleccionado == "Mujeres" else 'Saldo Etapa 3')
        )
        saldo_nc = df_no_clasif[col_saldo].sum() if not df_no_clasif.empty else 0.0
        cv_nc = df_no_clasif[col_cv].sum() if not df_no_clasif.empty else 0.0
        imor_nc = (cv_nc / saldo_nc * 100) if saldo_nc > 0 else 0.0
        st.caption(
            f"📌 La base de datos reporta registros en **\"DESCONOCIDO\" / \"SIN CLASIFICAR\"** "
            f"(excluidos de las gráficas y del ranking) con un saldo de **${saldo_nc:,.2f}** "
            f"(**${saldo_nc / 1_000_000:,.2f} MDP**), cartera en Etapa 3 de **${cv_nc:,.2f}** y un IMOR de **{imor_nc:.2f}%**."
        )
