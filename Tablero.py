import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import zipfile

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


# ==============================================================================
# 3. CARGA DE DATOS COMPACTOS (2025 + 2026 EN < 20 MB DE RAM)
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


df_master = cargar_datos()

# ==============================================================================
# 4. CONSTRUCCIÓN DE LA BARRA LATERAL
# ==============================================================================
st.sidebar.header("🎛️ Filtros del Tablero")

nivel = st.sidebar.radio("Nivel Geográfico", ["Nacional", "Estatal"])

estado_seleccionado = None
if nivel == "Estatal":
    estados_disponibles = [est for est in df_master['Estado'].unique() if est not in ESTADOS_NO_CLASIFICADOS]
    estado_seleccionado = st.sidebar.selectbox("Selecciona un Estado", sorted(estados_disponibles))

periodo_seleccionado = st.sidebar.selectbox("Periodo", sorted(df_master['Periodo'].unique(), reverse=True))
cartera_seleccionada = st.sidebar.selectbox("Tipo de Cartera (Producto)", sorted(df_master['Tipo de Cartera'].unique()))

metrica_seleccionada = st.sidebar.radio("Métrica a Evaluar", ["Saldo Total", "Número de Créditos", "IMOR"])
genero_seleccionado = st.sidebar.selectbox("Género", ["Total", "Hombres", "Mujeres"])

# ==============================================================================
# 5. MOTOR INTELIGENTE ON-THE-FLY (EXCLUYE DESCONOCIDO / SIN CLASIFICAR)
# ==============================================================================
df_corte = df_master[
    (df_master['Periodo'] == periodo_seleccionado) &
    (df_master['Tipo de Cartera'] == cartera_seleccionada)
].copy()

# Separamos los registros no clasificados por entidad federativa
mask_no_clasif = df_corte['Estado'].isin(ESTADOS_NO_CLASIFICADOS)
df_no_clasif = df_corte[mask_no_clasif].copy()
df_plot = df_corte[~mask_no_clasif].copy()

if nivel == "Estatal":
    df_plot = df_plot[df_plot['Estado'] == estado_seleccionado]

df_agrupado = pd.DataFrame()

if not df_plot.empty:
    if metrica_seleccionada == "IMOR":
        if genero_seleccionado == "Hombres":
            df_plot['Saldo_Eval'] = df_plot['Saldo Total H']
            df_plot['CV_Eval'] = df_plot['Saldo Etapa 3 H']
        elif genero_seleccionado == "Mujeres":
            df_plot['Saldo_Eval'] = df_plot['Saldo Total M']
            df_plot['CV_Eval'] = df_plot['Saldo Etapa 3 M']
        else:
            df_plot['Saldo_Eval'] = df_plot['Total de Saldo']
            df_plot['CV_Eval'] = df_plot['Saldo Etapa 3']

        df_agrupado = df_plot.groupby(['Institución'], as_index=False)[['Saldo_Eval', 'CV_Eval']].sum()
        df_agrupado = df_agrupado[df_agrupado['Saldo_Eval'] > 0]
        df_agrupado['Valor_Grafica'] = (df_agrupado['CV_Eval'] / df_agrupado['Saldo_Eval']) * 100
        df_agrupado = df_agrupado[df_agrupado['Valor_Grafica'] > 0]
        df_agrupado = df_agrupado.sort_values(by=['Valor_Grafica', 'Institución'], ascending=[False, True]).reset_index(drop=True)
        df_agrupado['Rank_Final'] = np.arange(1, len(df_agrupado) + 1)

    else:
        if metrica_seleccionada == "Saldo Total":
            if genero_seleccionado == "Hombres":
                df_plot['Valor_Grafica'] = df_plot['Saldo Total H']
            elif genero_seleccionado == "Mujeres":
                df_plot['Valor_Grafica'] = df_plot['Saldo Total M']
            else:
                df_plot['Valor_Grafica'] = df_plot['Total de Saldo']
        else:
            if genero_seleccionado == "Hombres":
                df_plot['Valor_Grafica'] = df_plot['Total Creditos H']
            elif genero_seleccionado == "Mujeres":
                df_plot['Valor_Grafica'] = df_plot['Total Creditos M']
            else:
                df_plot['Valor_Grafica'] = df_plot['Número de Créditos']

        df_agrupado = df_plot.groupby(['Institución'], as_index=False)['Valor_Grafica'].sum()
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

        # ======================================================================
        # 8. TABLA DESPLEGABLE CON EL RANKING COMPLETO DE TODOS LOS BANCOS
        # ======================================================================
        with st.expander(f"📋 Ver ranking completo de todos los bancos ({len(df_agrupado)} instituciones)", expanded=False):
            df_tabla = df_agrupado.sort_values(by=['Rank_Final', 'Institución'], ascending=[True, True]).copy()
            df_tabla['Rank_Final'] = df_tabla['Rank_Final'].astype(int)

            if metrica_seleccionada == "IMOR":
                df_mostrar = df_tabla[[
                    'Rank_Final', 'Institución', 'Grupo Bancario', 'Grupo_Origen',
                    'Saldo_Eval', 'CV_Eval', 'Valor_Grafica'
                ]].rename(columns={
                    'Rank_Final': 'Posición',
                    'Grupo_Origen': 'Clasificación Base',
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
                    'Rank_Final', 'Institución', 'Grupo Bancario', 'Grupo_Origen',
                    'Saldo_MDP', 'Valor_Grafica', 'Participacion'
                ]].rename(columns={
                    'Rank_Final': 'Posición',
                    'Grupo_Origen': 'Clasificación Base',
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
                    'Rank_Final', 'Institución', 'Grupo Bancario', 'Grupo_Origen',
                    'Valor_Grafica', 'Participacion'
                ]].rename(columns={
                    'Rank_Final': 'Posición',
                    'Grupo_Origen': 'Clasificación Base',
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
        st.warning("No hay datos de instituciones con saldo mayor a cero para este filtro.")
else:
    st.warning("No hay datos de instituciones con saldo mayor a cero para este filtro.")

# ==============================================================================
# 9. NOTA AL PIE SOBRE REGISTROS "DESCONOCIDO" / "SIN CLASIFICAR"
# ==============================================================================
if nivel == "Nacional":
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
