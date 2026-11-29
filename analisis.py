import pandas as pd

try:
    from conexion_sheets import obtener_datos
except ImportError as e:
    print(f"[Error Crítico]: No se pudo importar 'conexion_sheets': {e}")
    def obtener_datos():
        raise RuntimeError("Módulo 'conexion_sheets' no disponible.")


def validar_dataframe(df):
    """Verifica que el DataFrame sea válido y no esté vacío."""
    if df is None or not isinstance(df, pd.DataFrame):
        raise TypeError("Se esperaba un DataFrame de pandas válido.")
    if df.empty:
        raise ValueError("El DataFrame recibido está vacío (0 registros).")


def limpiar_valor_celda(valor):
    """Convierte a texto limpio y detecta errores de fórmula de Google Sheets."""
    if isinstance(valor, (list, dict, tuple, set)):
        raise TypeError(f"Tipo de dato incompatible en celda: {type(valor).__name__}")
    if pd.isna(valor):
        return ""
    texto = str(valor).strip()
    if texto.startswith("#") and (texto.endswith("!") or texto.endswith("?") or texto == "#N/A"):
        raise ValueError(f"Error de fórmula en Google Sheets: '{texto}'")
    return texto


def desduplicar_encabezados(encabezados):
    """Renombra columnas repetidas (ej. 'Seleccione el Distrito de donde proviene') para evitar colisiones."""
    vistos = {}
    resultado = []
    for col in encabezados:
        nombre = str(col).strip()
        if nombre == "":
            resultado.append("")
            continue
        if nombre in vistos:
            vistos[nombre] += 1
            resultado.append(f"{nombre}_{vistos[nombre]}")
        else:
            vistos[nombre] = 1
            resultado.append(nombre)
    return resultado


def buscar_columna(df, palabras_clave, excluir=None, exacta=False):
    """Busca una columna de forma flexible ignorando mayúsculas, tildes parciales y truncamientos."""
    excluir = [e.lower() for e in (excluir or [])]
    for col in df.columns:
        col_norm = str(col).strip().lower()
        if any(ex in col_norm for ex in excluir):
            continue
        for clave in palabras_clave:
            clave_norm = clave.strip().lower()
            if exacta and col_norm == clave_norm:
                return col
            if not exacta and clave_norm in col_norm:
                return col
    return None


def obtener_serie_segura(df, nombre_columna):
    """Garantiza devolver una Series aunque existan columnas duplicadas."""
    dato = df[nombre_columna]
    return dato.iloc[:, 0] if isinstance(dato, pd.DataFrame) else dato


def normalizar_tipo_cliente(valor_raw):
    """Controla valores corruptos en 'Tipo de Cliente' como 'presa' en la celda B8."""
    texto = limpiar_valor_celda(valor_raw).lower()
    if texto == "persona":
        return "Persona", None
    if texto == "empresa":
        return "Empresa", None
    if texto == "":
        return "No especificado", "Tipo de Cliente vacío."
    if texto in ("presa", "emp", "empre"):
        return "Empresa", f"Valor corrupto en Tipo de Cliente ('{valor_raw}'), inferido como 'Empresa'."
    raise ValueError(f"Tipo de Cliente desconocido: '{valor_raw}'")


def consolidar_distrito(fila, cols_distrito):
    """Unifica las 5 columnas condicionales de Distrito en un único valor limpio."""
    encontrados = []
    for col in cols_distrito:
        val = limpiar_valor_celda(fila[col])
        if val != "":
            encontrados.append(val)
    if not encontrados:
        return "No especificado", None
    if len(encontrados) > 1:
        return encontrados[0], f"Múltiples distritos llenados en la misma fila: {encontrados}"
    return encontrados[0], None


def validar_celular_peru(valor_raw):
    """Valida celulares peruanos: 9 dígitos, inicia en 9 y detecta números falsos (ej. 900000000)."""
    cel = limpiar_valor_celda(valor_raw)
    if cel == "":
        return None
    if cel.endswith(".0"):
        cel = cel[:-2]
    cel = cel.replace(" ", "").replace("-", "")
    if not cel.isdigit():
        raise ValueError(f"Celular contiene caracteres no numéricos: '{cel}'")
    if len(cel) != 9 or not cel.startswith("9"):
        raise ValueError(f"Celular peruano inválido (debe tener 9 dígitos e iniciar en 9): '{cel}'")
    if len(set(cel[1:])) == 1:
        raise ValueError(f"Número de celular ficticio o de prueba detectado: '{cel}'")
    return cel


def validar_documento(valor_raw, longitud, tipo):
    """Valida DNI (8 dígitos) o RUC peruano (11 dígitos con prefijo válido)."""
    doc = limpiar_valor_celda(valor_raw)
    if doc == "":
        return None
    if doc.endswith(".0"):
        doc = doc[:-2]
    tiene_punto_final = doc.endswith(".")
    doc_limpio = doc.rstrip(".")

    if not doc_limpio.isdigit():
        raise ValueError(f"{tipo} contiene letras o símbolos: '{doc}'")
    if len(doc_limpio) != longitud:
        raise ValueError(f"{tipo} debe tener {longitud} dígitos (tiene {len(doc_limpio)}): '{doc}'")
    if tipo == "RUC" and not doc_limpio.startswith(("10", "15", "17", "20")):
        raise ValueError(f"Prefijo de RUC peruano inválido: '{doc}'")
    if len(set(doc_limpio)) == 1 or doc_limpio == "12345678":
        raise ValueError(f"{tipo} ficticio o de prueba detectado: '{doc}'")
    if tiene_punto_final:
        raise ValueError(f"{tipo} tenía un punto al final ('{doc}'), formato sucio.")
    return doc_limpio


def auditar_y_normalizar_filas(df, errores_log):
    """
    Revisa fila por fila las reglas de negocio del formulario (Persona vs Empresa),
    unifica distritos, valida DNI/RUC, celulares, correos, muestras y estados,
    y conserva los nombres de columna esperados por app.py y graficos.py.
    """
    col_fecha = buscar_columna(df, ["marca temporal", "marca de tiempo", "timestamp", "fecha"])
    col_tipo = buscar_columna(df, ["tipo de cliente"])
    col_dni = buscar_columna(df, ["dni"])
    col_ruc = buscar_columna(df, ["ruc"])
    col_nombre_per = buscar_columna(df, ["nombres completos"])
    col_ape_per = buscar_columna(df, ["apellidos completos"])
    col_razon = buscar_columna(df, ["razón social", "razon social"])
    col_empresa = buscar_columna(df, ["nombre de la empresa"])
    col_contacto_emp = buscar_columna(df, ["nombre de la persona"])
    col_ape_contacto = buscar_columna(df, ["apellido de la persona"])
    col_cel_per = buscar_columna(df, ["número de celular"], excluir=["persona"])
    col_cel_emp = buscar_columna(df, ["celular de la persona"])
    col_correo_per = buscar_columna(df, ["correo electrónico"], excluir=["empresa"])
    col_correo_emp = buscar_columna(df, ["correo electrónico de la empresa", "correo"])
    col_provincia = buscar_columna(df, ["provincia"])
    cols_distrito = [c for c in df.columns if "distrito" in str(c).lower()]
    col_fundo = buscar_columna(df, ["fundo", "origen"])
    col_muestra = buscar_columna(df, ["tipo de muestra"])
    col_estado = buscar_columna(df, ["estado de la muestra"])
    col_obs = buscar_columna(df, ["observaciones", "motivo"])
    col_notif = buscar_columna(df, ["notificación", "notificacion", "actualizado"])

    registros_limpios = []

    for idx, fila in df.iterrows():
        num_fila = idx + 2

        # 0. Marca temporal
        marca_temporal = limpiar_valor_celda(fila[col_fecha]) if col_fecha else f"Registro-{num_fila}"
        if not marca_temporal:
            marca_temporal = f"Registro-{num_fila}"

        # 1. Tipo de Cliente
        tipo_cliente = "No especificado"
        if col_tipo:
            try:
                tipo_cliente, aviso = normalizar_tipo_cliente(fila[col_tipo])
                if aviso:
                    errores_log.append(f"Fila {num_fila} (Tipo de Cliente): {aviso}")
            except Exception as e:
                errores_log.append(f"Fila {num_fila} (Tipo de Cliente): {e}")
                tipo_cliente = "Dato Inválido"

        # 2. Validación cruzada Persona vs Empresa
        doc_valido = None
        tipo_doc = "Sin Documento"
        correo_activo = ""
        celular_activo = ""
        nombre_cliente = ""
        nombres_raw = ""
        apellidos_raw = ""
        empresa_raw = ""

        if tipo_cliente == "Persona":
            nom = limpiar_valor_celda(fila[col_nombre_per]) if col_nombre_per else ""
            ape = limpiar_valor_celda(fila[col_ape_per]) if col_ape_per else ""
            nombres_raw = nom
            apellidos_raw = ape
            nombre_cliente = f"{nom} {ape}".strip()
            if not nom or not ape:
                errores_log.append(f"Fila {num_fila} (Persona): Falta nombre o apellido completo.")

            if col_dni:
                try:
                    doc_valido = validar_documento(fila[col_dni], 8, "DNI")
                    tipo_doc = "Con DNI" if doc_valido else "Sin Documento"
                    if not doc_valido:
                        errores_log.append(f"Fila {num_fila} (Persona): No ingresó DNI.")
                except ValueError as e:
                    errores_log.append(f"Fila {num_fila} (DNI): {e}")
                    tipo_doc = "Documento Inválido"

            if col_cel_per:
                try:
                    celular_activo = validar_celular_peru(fila[col_cel_per]) or ""
                except ValueError as e:
                    errores_log.append(f"Fila {num_fila} (Celular Persona): {e}")

            correo_activo = limpiar_valor_celda(fila[col_correo_per]).lower() if col_correo_per else ""

        elif tipo_cliente == "Empresa":
            razon = limpiar_valor_celda(fila[col_razon]) if col_razon else ""
            emp = limpiar_valor_celda(fila[col_empresa]) if col_empresa else ""
            contacto = limpiar_valor_celda(fila[col_contacto_emp]) if col_contacto_emp else ""
            ape_cont = limpiar_valor_celda(fila[col_ape_contacto]) if col_ape_contacto else ""
            nombres_raw = contacto
            apellidos_raw = ape_cont
            empresa_raw = emp or razon
            nombre_cliente = empresa_raw or f"{contacto} {ape_cont}".strip()

            if not emp and not razon:
                errores_log.append(f"Fila {num_fila} (Empresa): Falta Razón Social y Nombre de la Empresa.")

            if col_ruc:
                try:
                    doc_valido = validar_documento(fila[col_ruc], 11, "RUC")
                    tipo_doc = "Con RUC" if doc_valido else "Sin Documento"
                    if not doc_valido:
                        errores_log.append(f"Fila {num_fila} (Empresa): No ingresó RUC.")
                except ValueError as e:
                    errores_log.append(f"Fila {num_fila} (RUC): {e}")
                    tipo_doc = "Documento Inválido"

            if col_cel_emp:
                try:
                    celular_activo = validar_celular_peru(fila[col_cel_emp]) or ""
                except ValueError as e:
                    errores_log.append(f"Fila {num_fila} (Celular Empresa): {e}")

            correo_activo = limpiar_valor_celda(fila[col_correo_emp]).lower() if col_correo_emp else ""

        # 3. Validación de Correo
        dominio_correo = "Sin Correo"
        if correo_activo:
            partes = correo_activo.split("@")
            if len(partes) != 2 or not partes[0] or "." not in partes[1]:
                errores_log.append(f"Fila {num_fila} (Correo): Formato inválido '{correo_activo}'.")
                dominio_correo = "Correo Inválido"
            else:
                dominio_correo = partes[1]

        # 4. Provincia y Consolidación de las 5 columnas de Distrito
        provincia = limpiar_valor_celda(fila[col_provincia]) if col_provincia else "No especificado"
        if provincia == "":
            provincia = "No especificado"

        distrito, aviso_dist = consolidar_distrito(fila, cols_distrito)
        if aviso_dist:
            errores_log.append(f"Fila {num_fila} (Distrito): {aviso_dist}")

        # 5. Fundo / Lugar de origen
        fundo = limpiar_valor_celda(fila[col_fundo]) if col_fundo else ""
        if fundo == "":
            errores_log.append(f"Fila {num_fila} (Fundo/Origen): Campo vacío.")
            fundo = "No especificado"

        # 6. Tipo de Muestra y conteo de ensayos
        muestra_raw = limpiar_valor_celda(fila[col_muestra]) if col_muestra else ""
        matrices = [m.strip() for m in muestra_raw.split(",") if m.strip()]
        if not matrices:
            errores_log.append(f"Fila {num_fila} (Tipo de Muestra): Solicitud sin muestra especificada.")

        # 7. Estado, Observaciones y Notificación
        estado = limpiar_valor_celda(fila[col_estado]) if col_estado else ""
        if estado == "":
            errores_log.append(f"Fila {num_fila} (Estado de la Muestra): Sin estado asignado.")
            estado = "En Proceso"

        obs = limpiar_valor_celda(fila[col_obs]) if col_obs else "Sin observaciones"
        notif = limpiar_valor_celda(fila[col_notif]) if col_notif else "Pendiente"

        registros_limpios.append({
            # Columnas internas de auditoría
            "fila_sheets": num_fila,
            "tipo_cliente": tipo_cliente,
            "cliente": nombre_cliente or "Sin Identificar",
            "tipo_documento": tipo_doc,
            "documento": doc_valido or "",
            "celular": celular_activo,
            "dominio_correo": dominio_correo,
            "provincia": provincia,
            "distrito": distrito,
            "fundo": fundo,
            "muestra_raw": muestra_raw or "No especificado",
            "cantidad_ensayos": len(matrices),
            "estado": estado,
            # Columnas compatibles con app.py y graficos.py
            "Marca temporal": marca_temporal,
            "Tipo de Cliente": tipo_cliente,
            "Nombres Completos": nombres_raw or nombre_cliente,
            "Apellidos Completos": apellidos_raw,
            "Nombre de la Empresa": empresa_raw,
            "DNI": doc_valido if tipo_cliente != "Empresa" else "",
            "RUC": doc_valido if tipo_cliente == "Empresa" else "",
            "Celular": celular_activo,
            "Correo Electrónico": correo_activo,
            "Provincia": provincia,
            "Distrito": distrito,
            "Fundo o lugar de origen": fundo,
            "Tipo de Muestra": muestra_raw or "-",
            "Estado de la Muestra": estado,
            "Observaciones / Motivo": obs or "Sin observaciones",
            "Última Notificación Enviada": notif or "Pendiente"
        })

    return pd.DataFrame(registros_limpios)


def procesar_datos():
    errores_detectados = []
    resumen_vacio = {
        "total_registros": 0,
        "total_ensayos": 0,
        "total_personas": 0,
        "total_empresas": 0,
        "porcentaje_empresas": 0,
        "por_tipo": {},
        "por_estado": {},
        "por_provincia": {},
        "por_distrito": {},
        "por_muestra": {},
        "dominios_correo": {},
        "documentos": {"Con DNI": 0, "Con RUC": 0, "Documento Inválido": 0, "Sin Documento": 0},
        "errores_detectados": errores_detectados,
        "columnas": []
    }

    try:
        try:
            datos = obtener_datos()
        except Exception as e:
            raise ConnectionError(f"Error de conexión con Google Sheets: {type(e).__name__} - {e}")

        if not datos or not isinstance(datos, list) or len(datos) < 2:
            raise ValueError("La hoja no contiene encabezados y registros suficientes.")

        encabezados = desduplicar_encabezados(datos[0])
        num_cols = len(encabezados)

        filas = []
        for idx, f in enumerate(datos[1:], start=2):
            if not isinstance(f, (list, tuple)):
                errores_detectados.append(f"Fila {idx}: formato inválido ({type(f).__name__}).")
                continue
            if len(f) <= 2 or not any(str(celda).strip() != "" for celda in f[:10]):
                continue
            fila_ajustada = list(f[:num_cols]) + [""] * max(0, num_cols - len(f))
            filas.append(fila_ajustada)

        if not filas:
            raise ValueError("No hay filas con datos válidos en la hoja.")

        df_raw = pd.DataFrame(filas, columns=encabezados)
        df_raw = df_raw.loc[:, df_raw.columns != ""]

        df_limpio = auditar_y_normalizar_filas(df_raw, errores_detectados)

        total = int(len(df_limpio))
        total_ensayos = int(df_limpio["cantidad_ensayos"].sum())
        total_personas = int((df_limpio["tipo_cliente"] == "Persona").sum())
        total_empresas = int((df_limpio["tipo_cliente"] == "Empresa").sum())
        porcentaje_empresas = round((total_empresas / total) * 100, 1) if total > 0 else 0

        docs_counts = df_limpio["tipo_documento"].value_counts().to_dict()
        documentos = {
            "Con DNI": docs_counts.get("Con DNI", 0),
            "Con RUC": docs_counts.get("Con RUC", 0),
            "Documento Inválido": docs_counts.get("Documento Inválido", 0),
            "Sin Documento": docs_counts.get("Sin Documento", 0),
        }

        resumen = {
            "total_registros": total,
            "total_ensayos": total_ensayos,
            "total_personas": total_personas,
            "total_empresas": total_empresas,
            "porcentaje_empresas": porcentaje_empresas,
            "por_tipo": df_limpio["tipo_cliente"].value_counts().to_dict(),
            "por_estado": df_limpio["estado"].value_counts().to_dict(),
            "por_provincia": df_limpio["provincia"].value_counts().to_dict(),
            "por_distrito": df_limpio["distrito"].value_counts().to_dict(),
            "por_muestra": df_limpio["muestra_raw"].value_counts().to_dict(),
            "dominios_correo": df_limpio["dominio_correo"].value_counts().head(5).to_dict(),
            "documentos": documentos,
            "errores_detectados": errores_detectados,
            "columnas": list(df_raw.columns)
        }

        return df_limpio, resumen

    except Exception as e:
        print(f"[Error en procesar_datos]: {type(e).__name__} - {e}")
        errores_detectados.append(f"Error crítico: {e}")
        return None, resumen_vacio


if __name__ == "__main__":
    try:
        df, resumen = procesar_datos()

        print("==================================================")
        print("         REPORTE DE ANÁLISIS Y AUDITORÍA          ")
        print("==================================================")
        print(f"📌 Total de Registros: {resumen['total_registros']}")
        print(f"🧪 Total de Ensayos:   {resumen['total_ensayos']}")
        print(f"👤 Total de Personas:  {resumen['total_personas']}")
        print(f"🏢 Total de Empresas:  {resumen['total_empresas']}")
        print(f"📈 % Corporativo:     {resumen['porcentaje_empresas']}%")
        print("--------------------------------------------------")
        print("📊 Distribución por Tipo de Cliente:")
        for k, v in resumen["por_tipo"].items():
            print(f"   - {k}: {v}")
        print("--------------------------------------------------")
        print("📋 Estado de las Muestras:")
        for k, v in resumen["por_estado"].items():
            print(f"   - {k}: {v}")
        print("--------------------------------------------------")
        print("🗺️  Registros por Provincia:")
        for k, v in resumen["por_provincia"].items():
            print(f"   - {k}: {v}")
        print("--------------------------------------------------")
        print("📍 Registros por Distrito (Unificado):")
        for k, v in resumen["por_distrito"].items():
            print(f"   - {k}: {v}")
        print("--------------------------------------------------")
        print("🆔 Auditoría de Documentos:")
        for k, v in resumen["documentos"].items():
            print(f"   - {k}: {v}")
        print("--------------------------------------------------")
        errores = resumen["errores_detectados"]
        print(f"⚠️  Alertas / Excepciones controladas ({len(errores)}):")
        for err in errores:
            print(f"   * {err}")
        print("==================================================")
    except Exception as e:
        print(f"[Error Fatal al ejecutar reporte]: {type(e).__name__} - {e}")