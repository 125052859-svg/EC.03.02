import streamlit as st
import pandas as pd
import requests
import plotly.express as px

st.set_page_config(page_title="Monitoreo de Asteroides Cercanos (NeoWs)", layout="wide")

COLOR_CONTEXTO = "#B9C3D1"
COLOR_DESTACADO = "#1C4C9A"
PALETA_CATEGORIAS = ["#1C4C9A", "#E69F00", "#56B4E9", "#009E73", "#0072B2"]

st.title("Análisis de Asteroides Cercanos a la Tierra (NASA NeoWs)")
st.markdown("Tablero interactivo sobre dimensiones, velocidades y aproximaciones orbitales.")


try:
    API_KEY = st.secrets["mi_token"]
    if not API_KEY or API_KEY == "AQUI_VA_TU_TOKEN":
        st.error("Token inválido o no configurado. Revisa tu archivo secrets.toml o la configuración en Streamlit Cloud.")
        st.stop()
except Exception:
    st.error("No se encontró 'mi_token' en st.secrets. Configura el secreto antes de continuar.")
    st.stop()

@st.cache_data(ttl=3600)
def obtener_datos_neows(api_key):
    registros = []
    for page in range(12):
        url = f"https://api.nasa.gov/neo/rest/v1/neo/browse?page={page}&size=20&api_key={api_key}"
        try:
            resp = requests.get(url, timeout=15)
            if resp.status_code != 200:
                return None, f"Error de la API de NASA (Código HTTP {resp.status_code}). Verifica tu API Key."
            data = resp.json()
            
            for neo in data.get("near_earth_objects", []):

                diam_min = neo["estimated_diameter"]["meters"]["estimated_diameter_min"]
                diam_max = neo["estimated_diameter"]["meters"]["estimated_diameter_max"]
                diam_prom_m = (diam_min + diam_max) / 2
                magnitud = neo.get("absolute_magnitude_h")
                
                approaches = neo.get("close_approach_data", [])
                if approaches:
                    app_info = approaches[0]
                    fecha_str = app_info.get("close_approach_date")
                    vel_kmh = float(app_info["relative_velocity"]["kilometers_per_hour"])
                    dist_km = float(app_info["miss_distance"]["kilometers"])
                    cuerpo = app_info.get("orbiting_body", "Desconocido")
                else:
                    continue

                if diam_prom_m < 100:
                    cat_tamano = "Pequeño (< 100 m)"
                elif diam_prom_m < 300:
                    cat_tamano = "Mediano (100 - 300 m)"
                elif diam_prom_m < 700:
                    cat_tamano = "Grande (300 - 700 m)"
                else:
                    cat_tamano = "Colosal (> 700 m)"

                peligroso = "Potencialmente Peligroso" if neo.get("is_potentially_hazardous_asteroid") else "No Peligroso"

                registros.append({
                    "id": neo["id"],
                    "nombre": neo["name"],
                    "fecha": pd.to_datetime(fecha_str, errors="coerce"),
                    "anio": pd.to_datetime(fecha_str, errors="coerce").year,
                    "diametro_m": round(diam_prom_m, 2),
                    "velocidad_kmh": round(vel_kmh, 2),
                    "distancia_km": round(dist_km, 2),
                    "magnitud_h": magnitud,
                    "categoria_tamano": cat_tamano,
                    "peligrosidad": peligroso,
                    "cuerpo_orbitado": cuerpo
                })
        except requests.exceptions.RequestException as e:
            return None, f"Error de conexión con la API: {e}"
            
    df = pd.DataFrame(registros).dropna(subset=["fecha", "diametro_m", "velocidad_kmh"])
    return df, None

with st.spinner("Consultando base de datos orbital de la NASA..."):
    df_raw, error_msg = obtener_datos_neows(API_KEY)

if error_msg:
    st.error(error_msg)
    st.stop()

if df_raw is None or df_raw.empty:
    st.warning("La API no devolvió registros válidos.")
    st.stop()

st.sidebar.header("Filtros de Exploración")

categorias_disponibles = sorted(df_raw["categoria_tamano"].unique())
seleccion_tamano = st.sidebar.multiselect(
    "Categoría por diámetro estimado:",
    options=categorias_disponibles,
    default=categorias_disponibles
)

estado_peligro = st.sidebar.radio(
    "Clasificación de riesgo:",
    options=["Todos", "Potencialmente Peligroso", "No Peligroso"],
    index=0
)

vel_min, vel_max = float(df_raw["velocidad_kmh"].min()), float(df_raw["velocidad_kmh"].max())
rango_velocidad = st.sidebar.slider(
    "Rango de velocidad relativa (km/h):",
    min_value=vel_min,
    max_value=vel_max,
    value=(vel_min, vel_max)
)


df = df_raw[
    (df_raw["categoria_tamano"].isin(seleccion_tamano)) &
    (df_raw["velocidad_kmh"].between(rango_velocidad[0], rango_velocidad[1]))
]

if estado_peligro != "Todos":
    df = df[df["peligrosidad"] == estado_peligro]

if df.empty:
    st.warning("No hay asteroides que coincidan con los filtros seleccionados. Ajusta los controles en la barra lateral.")
    st.stop()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Asteroides analizados", f"{len(df):,}")
col2.metric("Diámetro promedio", f"{df['diametro_m'].mean():,.1f} m")
col3.metric("Velocidad mediana", f"{df['velocidad_kmh'].median():,.0f} km/h")
pct_peligrosos = (df["peligrosidad"] == "Potencialmente Peligroso").mean() * 100
col4.metric("Potencialmente peligrosos", f"{pct_peligrosos:.1f}%")

st.markdown("---")

fila1_col1, fila1_col2 = st.columns(2)

with fila1_col1:
    mediana_vel = df["velocidad_kmh"].median()
    fig_dist = px.histogram(
        df,
        x="velocidad_kmh",
        nbins=25,
        color_discrete_sequence=[COLOR_CONTEXTO],
        title=f"La mitad de los asteroides viaja debajo de {mediana_vel:,.0f} km/h, con casos extremos rápidos",
        labels={"velocidad_kmh": "Velocidad relativa (km/h)", "count": "Cantidad de asteroides (unidades)"}
    )
    fig_dist.add_vline(x=mediana_vel, line_dash="dash", line_color=COLOR_DESTACADO,
                       annotation_text=f"Mediana: {mediana_vel:,.0f} km/h")
    fig_dist.update_layout(showlegend=False, yaxis_title="Cantidad de asteroides (unidades)")
    st.plotly_chart(fig_dist, use_container_width=True)

with fila1_col2:
    df_comp = df.groupby("categoria_tamano", as_index=False)["velocidad_kmh"].mean().sort_values("velocidad_kmh", ascending=True)
    grupo_top = df_comp.iloc[-1]["categoria_tamano"]

    colores_barras = [COLOR_DESTACADO if cat == grupo_top else COLOR_CONTEXTO for cat in df_comp["categoria_tamano"]]
    
    fig_comp = px.bar(
        df_comp,
        x="velocidad_kmh",
        y="categoria_tamano",
        orientation="h",
        title=f"El grupo '{grupo_top}' registra la mayor velocidad promedio de aproximación",
        labels={"velocidad_kmh": "Velocidad promedio (km/h)", "categoria_tamano": "Categoría de tamaño (m)"}
    )
    fig_comp.update_traces(marker_color=colores_barras)
    fig_comp.update_layout(showlegend=False)
    st.plotly_chart(fig_comp, use_container_width=True)

fila2_col1, fila2_col2 = st.columns(2)

with fila2_col1:
    corr = df["diametro_m"].corr(df["velocidad_kmh"])
    fig_rel = px.scatter(
        df,
        x="diametro_m",
        y="velocidad_kmh",
        color="peligrosidad",
        color_discrete_map={
            "No Peligroso": COLOR_CONTEXTO,
            "Potencialmente Peligroso": COLOR_DESTACADO
        },
        title=f"El tamaño no determina la velocidad (r = {corr:.2f}), pero los peligrosos superan 140 m",
        labels={
            "diametro_m": "Diámetro estimado promedio (metros)",
            "velocidad_kmh": "Velocidad relativa (km/h)",
            "peligrosidad": "Clasificación"
        }
    )
    fig_rel.update_layout(legend_title_text="Riesgo orbital")
    st.plotly_chart(fig_rel, use_container_width=True)

with fila2_col2:
    df["decada"] = (df["anio"] // 10) * 10
    df_evol = df.groupby("decada", as_index=False).agg(conteo=("id", "count"))
    decada_pico = df_evol.loc[df_evol["conteo"].idxmax(), "decada"]
    
    fig_evol = px.line(
        df_evol,
        x="decada",
        y="conteo",
        markers=True,
        color_discrete_sequence=[COLOR_DESTACADO],
        title=f"Los registros de aproximación alcanzaron su pico en la década de {int(decada_pico)}",
        labels={"decada": "Década de aproximación (años)", "conteo": "Número de aproximaciones (registros)"}
    )
    fig_evol.update_layout(showlegend=False)
    st.plotly_chart(fig_evol, use_container_width=True)