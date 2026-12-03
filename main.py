
import os
import json
import requests
from pathlib import Path
from bs4 import BeautifulSoup

WEBHOOK = os.environ["DISCORD_DEATHS_WEBHOOK"]

URL = "https://tibtr.com/worlds/Yonabra?lang=en"

MIN_LEVEL = 1000
HISTORY_FILE = Path("seen_deaths.json")


def download_deaths():
    response = requests.get(
        URL,
        headers={"User-Agent": "Mozilla/5.0 YonabraDeathsBot/1.0"},
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    for table in soup.find_all("table"):
        headers = [
            cell.get_text(" ", strip=True).lower()
            for cell in table.find_all("th")
        ]

        if all(name in headers for name in
               ["when", "character", "level", "killed by", "world"]):

            indexes = {
                name: headers.index(name)
                for name in ["when", "character", "level",
                             "killed by", "world"]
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

                if world.lower() != "yonabra":
                    continue

                level_text = values[indexes["level"]].replace(",", "")

                try:
                    level = int(level_text)
                except ValueError:
                    continue

                if level < MIN_LEVEL:
                    continue

                death = {
                    "when": values[indexes["when"]],
                    "name": values[indexes["character"]],
                    "level": level,
                    "killer": values[indexes["killed by"]]
                }

                death["id"] = (
                    death["when"] + "|" +
                    death["name"] + "|" +
                    str(death["level"]) + "|" +
                    death["killer"]
                )

                deaths.append(death)

            return deaths

    raise RuntimeError("Tabela de mortes não encontrada!")


def load_history():
    if not HISTORY_FILE.exists():
        return None

    with open(HISTORY_FILE, "r", encoding="utf-8") as file:
        return set(json.load(file))


def save_history(seen):
    with open(HISTORY_FILE, "w", encoding="utf-8") as file:
        json.dump(sorted(seen), file, ensure_ascii=False, indent=2)


def send_discord(message):
    response = requests.post(
        WEBHOOK,
        json={"content": message},
        timeout=30
    )
    response.raise_for_status()


def main():
    deaths = download_deaths()
    seen = load_history()

    # Primeira execução: registra o histórico sem enviar
    # notificações antigas.
    if seen is None:
        save_history({death["id"] for death in deaths})
        send_discord(
            "☠️ **YONABRA DEATHS BOT ATIVO!**\n"
            "Monitoramento iniciado. Filtro: level 1000+."
        )
        print("Histórico inicial registrado.")
        return

    new_deaths = [
        death for death in deaths
        if death["id"] not in seen
    ]

    for death in reversed(new_deaths):
        message = (
            "☠️ **NOVA MORTE EM YONABRA!**\n\n"
            f"👤 **Personagem:** {death['name']}\n"
            f"📊 **Level:** {death['level']}\n"
            f"💀 **Morto por:** {death['killer']}\n"
            f"🕒 **Horário:** {death['when']}\n"
            f"🌎 **Mundo:** Yonabra"
        )

        send_discord(message)
        seen.add(death["id"])
        save_history(seen)

        print(f"Morte enviada: {death['name']}")

    if not new_deaths:
        print("Nenhuma morte nova de level 1000+.")


if __name__ == "__main__":
    main()
