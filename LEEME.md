# AlexTrade Señales

Alertas de entrada y salida para cripto, acciones, oro y petróleo. La estrategia sigue la tendencia en velas diarias (swing). Corre gratis las 24 horas en GitHub Actions, avisa por Telegram y muestra un panel en la web y en una APK.

## Cómo decide

- **Entrada (compra):** precio sobre la EMA200, EMA20 sobre la EMA50 y ADX ≥ 20. Además se necesita un gatillo: cruce del MACD, cruce de EMA20/EMA50 o rebote en la EMA20. Solo alerta si la confianza es de 55/100 o más.
- **Stop:** entrada − 2 ATR.
- **Objetivo 1 (+2 ATR):** cierra el 50 % y sube el stop a la entrada.
- **Objetivo 2 (+4 ATR):** cierra el resto.
- **Tendencia rota:** si una vela diaria cierra bajo la EMA50, cierra lo que quede.
- Las ventas en corto vienen activadas solo para oro y petróleo. Se cambia en `motor/config.py`.
- El tamaño sugerido arriesga el 1 % de un capital de referencia de $1.000. Cámbialo en `config.py`.

## Puesta en marcha (unos 15 minutos)

1. **Crea el bot de Telegram.** En Telegram, abre **@BotFather** → `/newbot` → ponle un nombre y copia el **token**. Luego escríbele cualquier mensaje a tu bot y abre
   `https://api.telegram.org/bot<TOKEN>/getUpdates`. El número que aparece en `"chat":{"id": ...}` es tu **chat id**.
2. **Crea el repositorio** en GitHub como **público**, con el nombre `alextrade` (la página gratis de GitHub Pages exige que sea público). Sube todo el contenido de esta carpeta, incluida la carpeta oculta `.github`.
3. **Agrega los secretos** en Settings → Secrets and variables → Actions → New repository secret:
   - `TELEGRAM_TOKEN`
   - `TELEGRAM_CHAT_ID`
   - `NTFY_TOPIC` (opcional, si también quieres el aviso en ntfy)
4. **Activa Pages:** Settings → Pages → Source: **GitHub Actions**.
5. **Primera ejecución:** pestaña Actions → "Señales AlexTrade" → **Run workflow**. Al terminar, el panel queda en
   `https://tomashbasurto.github.io/alextrade/`. Si tu usuario o el nombre del repo son otros, cambia también `web/config.js`.
6. **APK:** Actions → "Compilar APK" → Run workflow. El archivo `app-debug.apk` aparece en **Releases**; descárgalo e instálalo en el celular.

## Horarios

- **Cada hora (minuto 23):** vigila stops y objetivos, y busca entradas nuevas. GitHub salta o atrasa muchas ejecuciones programadas, por eso corre seguido.
- **Resumen del día:** lo manda la primera ejecución después de las 19:00 (hora de Ecuador), una vez por día.
- **Aviso de la mañana:** en días de bolsa, la primera ejecución desde 1 hora antes de la apertura. La bolsa de EE. UU. abre 9:30–16:00 en Ecuador en invierno de EE. UU. y 8:30–15:00 con su horario de verano; el motor lo calcula solo.
- Si Telegram rechaza un mensaje, el motor lo reenvía como texto simple y, si aun así falla, la ejecución queda en rojo y GitHub te avisa por correo.

## Costos

El backtest de cada activo, el escáner y las alertas usan el costo real por lado de `COSTO_LADO` en `motor/config.py` (acciones 1,4 %, cripto 0,1 %).

## Antes de usar dinero real

Mira primero la pestaña **Backtest**. Ahí se ve cómo le fue a la regla con cada activo en los últimos 5 años, con datos reales. Después opera en papel unas semanas, comparando las alertas con lo que habría pasado. Quita de `config.py` los activos cuyo factor de beneficio sea menor que 1.

Estas alertas son automáticas y no son asesoría financiera. Los resultados pasados no garantizan los futuros.
