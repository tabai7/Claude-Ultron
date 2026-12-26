"""Consulta a previsão do tempo no Open-Meteo, que é gratuito e não pede chave."""

from datetime import date

import httpx2

CIDADES = "https://geocoding-api.open-meteo.com/v1/search"
PREVISAO = "https://api.open-meteo.com/v1/forecast"

# Os números que o serviço usa para descrever o tempo.
CEU = (
    ((0,), "céu limpo"),
    ((1, 2), "poucas nuvens"),
    ((3,), "nublado"),
    ((45, 48), "neblina"),
    ((51, 53, 55, 56, 57), "garoa"),
    ((61, 63, 65, 66, 67, 80, 81, 82), "chuva"),
    ((71, 73, 75, 77, 85, 86), "neve"),
    ((95, 96, 99), "tempestade"),
)


def descrever(codigo):
    return next((nome for codigos, nome in CEU if codigo in codigos), "tempo variável")


def so_nome(texto):
    """Deixa só letras e espaços: um nome vindo da internet não deve trazer mais nada."""
    return "".join(letra for letra in texto if letra.isalpha() or letra in " -'")[:40]


def previsao(cidade):
    """Devolve o tempo agora e nos próximos dias, em texto."""
    try:
        filtros = {"name": cidade, "count": 1, "language": "pt"}
        achadas = httpx2.get(CIDADES, params=filtros, timeout=20).json().get("results")
        if not achadas:
            return f"Não encontrei a cidade {cidade}."
        lugar = achadas[0]
        dados = httpx2.get(
            PREVISAO,
            params={
                "latitude": lugar["latitude"],
                "longitude": lugar["longitude"],
                "current": "temperature_2m,weather_code",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max",
                "timezone": "auto",
                "forecast_days": 7,
            },
            timeout=20,
        ).json()
        estado = lugar.get("admin1") or ""
        agora, dias = dados["current"], dados["daily"]
        onde = ", ".join(filter(None, [so_nome(lugar["name"]), so_nome(estado)]))
        graus, ceu = agora["temperature_2m"], descrever(agora["weather_code"])
        linhas = [f"{onde}, agora: {graus:.0f} graus, {ceu}."]
        for dia, codigo, maior, menor, chuva in zip(
            dias["time"],
            dias["weather_code"],
            dias["temperature_2m_max"],
            dias["temperature_2m_min"],
            dias["precipitation_probability_max"],
            strict=True,
        ):
            linhas.append(
                f"{date.fromisoformat(dia):%d/%m}: {menor:.0f} a {maior:.0f} graus, "
                f"{descrever(codigo)}, {chuva or 0}% de chance de chuva"
            )
        return "\n".join(linhas)
    except (httpx2.HTTPError, ValueError, KeyError, TypeError):
        return "Não consegui consultar a previsão do tempo agora."
