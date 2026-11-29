import asyncio
import sys

import discord

import config
import weather

intents = discord.Intents.default()

ICONS = {
    "01": "☀️",
    "02": "🌤️",
    "03": "⛅",
    "04": "☁️",
    "09": "🌧️",
    "10": "🌦️",
    "11": "⛈️",
    "13": "❄️",
    "50": "🌫️",
}


class WeatherClient(discord.Client):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.failed = False  # lets main() exit non-zero so Actions shows a failure

    async def on_ready(self):
        print(f"Logged in as {self.user}")
        try:
            await self.post_report()
        except Exception as e:
            print(f"ERROR: Unexpected failure: {e}")
            self.failed = True
        finally:
            await self.close()

    async def post_report(self):
        try:
            channel = await self.fetch_channel(config.CHANNEL_ID)
        except discord.DiscordException as e:
            print(f"ERROR: Could not access the Discord channel: {e}")
            self.failed = True
            return

        # Fetch all cities concurrently, sharing one HTTP session.
        async with weather.make_session() as session:
            results = await asyncio.gather(
                *(weather.get_weather(session, city) for city in config.CITIES),
                return_exceptions=True,
            )

        successes = 0
        entries = []

        # Two lines per city:
        #   ☀️ **Buffalo, NY**  45°/32°
        #   Clear Sky · 🌧️ 10% · 💨 8 mph
        for city, result in zip(config.CITIES, results):
            if isinstance(result, Exception):
                print(f"Failed to get weather for {city['name']}: {result}")
                entries.append(
                    f"❌ **{city['name']}**\n"
                    f"Unable to retrieve weather."
                )
                continue

            successes += 1
            w = result
            emoji = ICONS.get(w["icon"][:2], "🌤️")
            entries.append(
                f"{emoji} **{w['city']}**  {w['high']}°/{w['low']}°\n"
                f"{w['description']} · 🌧️ {w['rain']}% · 💨 {w['wind']} mph"
            )

        embed = discord.Embed(
            title="🌤 Daily Weather Report",
            description="\n\n".join(entries),
            color=discord.Color.blue()
        )
        embed.set_footer(text="Powered by OpenWeather")

        await channel.send(embed=embed)
        print("Weather report posted successfully.")

        if successes == 0:
            print("ERROR: Weather lookup failed for every city.")
            self.failed = True


def main():
    client = WeatherClient(intents=intents)
    client.run(config.TOKEN)
    if client.failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
