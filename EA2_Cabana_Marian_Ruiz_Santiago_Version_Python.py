from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup
from datetime import datetime, timezone
import pandas as pd
import random
import time
import json
import os
import re


def limpiar_precio(texto):
    """Convierte un precio en texto (ej. '$ 2.618.000') a entero. Devuelve None si no es válido."""
    if not texto or not isinstance(texto, str):
        return None
    digitos = re.sub(r"[^\d]", "", texto)
    return int(digitos) if digitos else None


def crear_driver(headless=True):
    chrome_options = Options()
    if headless:
        chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--log-level=3")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option("useAutomationExtension", False)

    driver = webdriver.Chrome(options=chrome_options)

    ua_real = driver.execute_script("return navigator.userAgent;")
    if "HeadlessChrome" in ua_real:
        driver.execute_cdp_cmd(
            "Network.setUserAgentOverride",
            {"userAgent": ua_real.replace("HeadlessChrome", "Chrome")},
        )

    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"},
    )
    return driver


def es_cloudflare(driver):
    titulo = (driver.title or "").lower()
    return "un momento" in titulo or "just a moment" in titulo


def extraer_tarjetas(html, pagina):
    soup_pag = BeautifulSoup(html, "html.parser")
    contenedores = soup_pag.find_all(
        "div", class_=lambda x: x and "productCard_productInfo" in x
    )

    resultados = []
    for caja in contenedores:
        nombre_tag = caja.find("a", {"data-testid": "product-link"})
        nombre = nombre_tag.text.strip() if nombre_tag else "No disponible"

        marca_tag = caja.find("h3", class_=lambda x: x and "styles_brand" in x)
        marca = marca_tag.text.strip() if marca_tag else "Genérica"

        precio_otros_tag = caja.find("p", {"data-fs-container-price-otros": "true"})
        precio_otros = precio_otros_tag.text.strip() if precio_otros_tag else "Consultar"

        precio_aliado_tag = caja.find(
            "p", class_=lambda x: x and "allieds-display_bestDiscount" in x
        )
        precio_aliado = (
            precio_aliado_tag.text.replace("price", "").strip()
            if precio_aliado_tag
            else "No aplica"
        )

        descuento_tag = caja.find(
            "div",
            class_=lambda x: x and "priceSection_container-promotion_discount" in x,
        )
        descuento = descuento_tag.text.strip() if descuento_tag else "0%"

        resultados.append(
            {
                "Marca": marca,
                "Computador": nombre,
                "Precio (Otros medios)": precio_otros,
                "Precio (Tarjeta Aliada)": precio_aliado,
                "Descuento": descuento,
                "Ubicación": f"Pág {pagina}",
            }
        )
    return resultados


def exportar_datos(df_exito, nombre_csv="portatiles_exito_doble_precio.csv"):
    df_exito = df_exito.drop_duplicates(subset=["Computador"], keep="first")
    df_exito.to_csv(nombre_csv, index=False, encoding="utf-8-sig", sep=";")
    print(f"Archivo '{nombre_csv}' actualizado ({len(df_exito)} productos únicos).")

    os.makedirs("public", exist_ok=True)
    registros_web = []
    for _, fila in df_exito.iterrows():
        p_regular = limpiar_precio(str(fila["Precio (Otros medios)"]))
        p_aliada = limpiar_precio(str(fila["Precio (Tarjeta Aliada)"]))
        ahorro = (p_regular - p_aliada) if (p_regular and p_aliada) else None

        registros_web.append(
            {
                "marca": str(fila["Marca"]),
                "computador": str(fila["Computador"]),
                "precio_regular_texto": str(fila["Precio (Otros medios)"]),
                "precio_aliada_texto": str(fila["Precio (Tarjeta Aliada)"]),
                "precio_regular": p_regular,
                "precio_aliada": p_aliada,
                "ahorro": ahorro,
                "descuento": str(fila["Descuento"]),
                "ubicacion": str(fila["Ubicación"]),
            }
        )

    payload = {
        "ultima_actualizacion": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "total_productos": len(registros_web),
        "productos": registros_web,
    }

    ruta_json = os.path.join("public", "data.json")
    with open(ruta_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Archivo '{ruta_json}' generado para GitHub Pages.")


def ejecutar_scraper():
    headless = os.getenv("HEADLESS", "true").lower() == "true"
    paginas_a_descargar = int(os.getenv("PAGINAS_A_DESCARGAR", "4"))
    nombre_csv = "portatiles_exito_doble_precio.csv"

    print(f"Levantando el navegador (headless={headless})...")
    driver = crear_driver(headless=headless)
    todos_los_portatiles = []
    nombres_vistos = set()

    url_base = (
        "https://www.exito.com/tecnologia/computadores/portatiles"
        "?category-1=tecnologia&category-2=computadores&category-3=portatiles"
        "&facets=category-1%2Ccategory-2%2Ccategory-3&sort=score_desc&page={pagina}"
    )

    print(f"\nIniciando la extracción de las primeras {paginas_a_descargar} páginas...")

    for pagina in range(1, paginas_a_descargar + 1):
        print(f"Procesando página {pagina} de {paginas_a_descargar}... ", end="")

        try:
            if pagina > 1:
                time.sleep(random.uniform(3, 6))

            driver.get(url_base.format(pagina=pagina))
            time.sleep(3)

            # Manejo de Cloudflare
            if es_cloudflare(driver):
                if not headless:
                    print("\n  [!] Cloudflare detectado. Completa la verificación en Chrome y presiona Enter aquí...")
                    input()
                    time.sleep(2)
                else:
                    time.sleep(6)
                    if es_cloudflare(driver):
                        print("Bloqueado por Cloudflare en modo headless. Deteniendo paginación.")
                        break

            try:
                WebDriverWait(driver, 15).until(
                    EC.presence_of_element_located(
                        (By.CSS_SELECTOR, 'div[class*="productCard_productInfo"]')
                    )
                )
            except Exception:
                pass

            driver.execute_script("window.scrollTo(0, document.body.scrollHeight / 2);")
            time.sleep(2)

            tarjetas = extraer_tarjetas(driver.page_source, pagina)
            nuevas = [t for t in tarjetas if t["Computador"] not in nombres_vistos]

            if not nuevas:
                print(f"0 productos nuevos. (Título: '{driver.title}')")
                continue

            for item in nuevas:
                nombres_vistos.add(item["Computador"])
            todos_los_portatiles.extend(nuevas)
            print(f"¡Completada! {len(nuevas)} productos nuevos.")

        except Exception as e:
            print(f"Error al procesar la página {pagina}: {str(e)}")

    driver.quit()

    # Actualización incremental: combina lo recién extraído con el CSV base si existe
    df_nuevo = pd.DataFrame(todos_los_portatiles)
    df_existente = pd.DataFrame()
    if os.path.exists(nombre_csv):
        try:
            df_existente = pd.read_csv(nombre_csv, sep=";")
        except Exception:
            df_existente = pd.DataFrame()

    if not df_nuevo.empty and not df_existente.empty:
        df_final = pd.concat([df_nuevo, df_existente], ignore_index=True)
    elif not df_nuevo.empty:
        df_final = df_nuevo
    else:
        df_final = df_existente
        if not df_final.empty:
            print("\nUsando respaldo histórico del CSV por bloqueo temporal de Cloudflare.")

    if not df_final.empty:
        exportar_datos(df_final, nombre_csv)
    else:
        print("\nNo se extrajeron datos ni existe un archivo CSV de respaldo.")


if __name__ == "__main__":
    ejecutar_scraper()