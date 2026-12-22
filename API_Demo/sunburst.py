API_KEY = ""  # Встав сюди ключ у лапках. Перед публікацією коду прибери його.
MODEL = "gpt-image-2.6-sunburst"

# Встановлення бібліотеки → python -m pip install openai
# Запуск → python sunburst.py
# Sunburst зручна для детальних ілюстрацій. Спробуй той самий опис в обох програмах.

import base64
from datetime import datetime
from pathlib import Path


def main():
    if not API_KEY.strip():
        print("Встав ключ у змінну API_KEY у першому рядку та збережи файл.")
        return

    try:
        from openai import OpenAI, APIError
    except ImportError:
        print("Встанови бібліотеку командою python -m pip install openai")
        return

    # 1. Текст, який описує бажане зображення, називають промптом.
    print("Sunburst · Один запуск створює одне зображення. Запит платний.")
    prompt = input("Що намалювати? Порожній рядок для виходу > ").strip()
    if not prompt:
        return

    folder = Path(__file__).resolve().parent / "data"
    try:
        folder.mkdir(exist_ok=True)
        # 2. Ключ підтверджує право на запит. Вимикаємо автоматичні повтори.
        with OpenAI(api_key=API_KEY.strip(), base_url="https://api.openai.com/v1",
                    max_retries=0, timeout=180) as client:
            print("Надсилаю опис до", MODEL)
            result = client.images.generate(
                model=MODEL,
                prompt=prompt,
                n=1,               # Кількість зображень
                size="1024x1024",  # Ширина і висота в пікселях
                quality="medium",
                output_format="png",
            )

        # 3. API повертає список. Перше зображення має індекс 0.
        # Base64 дозволяє передати байти PNG як текст у відповіді JSON.
        if not result.data or not result.data[0].b64_json:
            print("У відповіді немає зображення.")
            return
        picture = base64.b64decode(result.data[0].b64_json, validate=True)

        # 4. Час у назві дозволяє зберегти попередні спроби для порівняння.
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        path = folder / f"sunburst_{stamp}.png"
        path.write_bytes(picture)
        print("Зображення збережено у файлі", path)
    except APIError as error:
        code = getattr(error, "status_code", None)
        hints = {
            400: "Перевір опис і параметри запиту.",
            401: "Перевір API_KEY.",
            403: "Перевір доступ проєкту до моделі.",
            429: "Перевір баланс і ліміти запитів.",
        }
        print("Помилка API", code or "", hints.get(code, "Перевір мережу та доступність API."))
    except ValueError:
        print("Не вдалося розкодувати зображення. Перевір формат відповіді.")
    except OSError as error:
        print("Не вдалося зберегти файл.", error)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nЗупинено.")
