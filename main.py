
import os
import json
import requests
from pathlib import Path
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

# =========================
# CONFIGURAÇÕES
# =========================

WEBHOOK = os.environ["DISCORD_DEATHS_WEBHOOK"]

URL = "https://tibtr.com/worlds/Yonabra?lang=en"

WORLD = "yonabra"
MIN_LEVEL = 1000
MAX_AGE_MINUTES = 5

# Ajuste caso o horário exibido pelo Tibia Tracker
# não seja UTC.
DEATHS_TIMEZONE = os.getenv("DEATHS_TIMEZONE", "UTC")

HISTORY_FILE = Path("seen_deaths.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 YonabraDeathsBot/2.0"
}

# =========================
# HISTÓRICO
# =========================

def load_history():
    if not HISTORY_FILE.exists():
        return None

    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_history(seen):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f, ensure_ascii=False, indent=2)


# =========================
# DATA DA MORTE
# =========================

def parse_death_date(value):
    try:
        dt = datetime.strptime(value.strip(), "%Y-%m-%d %H:%M")
        return dt.replace(tzinfo=ZoneInfo(DEATHS_TIMEZONE))
    except ValueError:
        return None


# =========================
# BUSCAR MORTES
# =========================

def download_deaths():
    response = requests.get(
        URL,
        headers=HEADERS,
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    for table in soup.find_all("table"):

        headers = [
            cell.get_text(" ", strip=True).lower()
            for cell in table.find_all("th")
        ]

        required = [
            "when",
            "character",
            "level",
            "killed by",
            "world"
        ]

        if not all(name in headers for name in required):
            continue

        indexes = {
            name: headers.index(name)
            for name in required
        }

        deaths = []

        for row in table.find_all("tr"):
            cells = row.find_all("td")

            if len(cells) < len(headers):
                continue

            values = [
                cell.get_text(" ", strip=True)
                for cell in cells
            ]

            world = values[indexes["world"]]

            if world.lower() != WORLD:
                continue

            try:
                level = int(
                    values[indexes["level"]].replace(",", "")
                )
            except ValueError:
                continue

            if level < MIN_LEVEL:
                continue

            when = values[indexes["when"]]

            death = {
                "when": when,
                "name": values[indexes["character"]],
                "level": level,
                "killer": values[indexes["killed by"]],
                "world": world
            }

            death["id"] = (
                when + "|" +
                death["name"] + "|" +
                str(level) + "|" +
                death["killer"]
            )

            deaths.append(death)

        return deaths

    raise RuntimeError("Tabela de mortes não encontrada!")


# =========================
# DISCORD EMBED
# =========================

def send_discord(death, death_date):

    embed = {
        "title": "☠️ MORTE RECENTE — YONABRA",
        "description": (
            f"**{death['name']}**\n\n"
            f"**Level:** {death['level']}\n"
            f"**Morto por:** {death['killer']}\n"
            f"**Mundo:** Yonabra"
        ),
        "color": 15158332,
        "timestamp": death_date.astimezone(
            timezone.utc
        ).isoformat(),
        "footer": {
            "text": "Yonabra Deaths | Level 1000+"
        }
    }

    response = requests.post(
        WEBHOOK,
        json={"embeds": [embed]},
        timeout=30
    )

    response.raise_for_status()


# =========================
# EXECUÇÃO PRINCIPAL
# =========================

def main():

    deaths = download_deaths()
    seen = load_history()

    # Primeira execução:
    # registra o histórico sem enviar mortes antigas.

    if seen is None:
        save_history({
            death["id"] for death in deaths
        })

        print("Histórico inicial registrado.")
        print("Monitoramento Yonabra ativo.")
        return

    now = datetime.now(
        ZoneInfo(DEATHS_TIMEZONE)
    )

    new_deaths = []

    for death in deaths:

        if death["id"] in seen:
            continue

        # Registrar mesmo as mortes antigas,
        # para que nunca sejam enviadas atrasadas.

        seen.add(death["id"])

        death_date = parse_death_date(death["when"])

        if death_date is None:
            print("Data inválida:", death["when"])
            continue

        age = now - death_date

        # Ignorar mortes futuras ou com mais de 5 minutos.

        if age < timedelta(0):
            print("Data futura:", death["name"])
            continue

        if age > timedelta(minutes=MAX_AGE_MINUTES):
            print("Morte antiga ignorada:", death["name"])
            continue

        new_deaths.append((death, death_date))

    # Enviar da mais antiga para a mais recente.

    new_deaths.sort(key=lambda item: item[1])

    for death, death_date in new_deaths:

        send_discord(death, death_date)

        print(
            f"Morte enviada: {death['name']} "
            f"Level {death['level']}"
        )

    # Salvar histórico inclusive das mortes ignoradas.

    save_history(seen)

    if not new_deaths:
        print("Nenhuma morte recente de level 1000+.")


if __name__ == "__main__":
    main()
