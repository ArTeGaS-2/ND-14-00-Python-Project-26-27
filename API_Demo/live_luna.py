API_KEY = ""  # Встав сюди ключ у лапках. Перед публікацією коду прибери його.
LIVE = "gpt-live-1.2"
LUNA = "gpt-6-luna"

# Встановлення → python -m pip install sounddevice "websockets>=15"
# Запуск → python live_luna.py
# Потрібні мікрофон і навушники, щоб Live не чула власний голос.

import base64
import json
from collections import deque
from time import monotonic

URL = "wss://api.openai.com/v1/live/sessions"
RATE = 24000             # Кількість вимірювань звуку за секунду
LIMIT_SECONDS = 180      # Автоматичне завершення демонстрації через 3 хвилини

# 1. Live веде розмову. Вона вирішує, коли потрібна допомога Luna.
# У режимі responses сам сервіс OpenAI передає контекст до Luna
# і повертає результат у розмову. Другий запит з Python не потрібен.
SESSION = {
    "model": LIVE,
    "store": False,
    "instructions": (
        "Говори українською, коротко. На привітання відповідай самостійно. "
        "Кожну задачу на обчислення, логіку чи Python передавай моделі Luna "
        "через делегування. Якщо учень уточнює умову, передай виправлення. "
        "Дочекайся результату і поясни його вголос. Не вгадуй відповідь."
    ),
    "audio": {
        "format": {"type": "audio/pcm", "rate": RATE},
        "output": {"voice": "marin"},
    },
    "delegation": {
        "type": "responses",
        "responses": {
            "model": LUNA,
            "instructions": (
                "Розв'яжи задачу учня. Поверни українською відповідь і короткий "
                "приклад для усного пояснення. Враховуй останнє уточнення."
            ),
        },
    },
}


def conversation(ws, sd):
    microphone = deque(maxlen=50)
    speaker = bytearray()

    # 2. Звукова бібліотека викликає цю функцію кожні 40 мілісекунд.
    # Навіть коли в навушниках звучить відповідь, ми читаємо мікрофон.
    # Це і є повний дуплекс. Мережеві запити виконуємо поза цією функцією.
    def audio_callback(indata, outdata, frames, time_info, status):
        microphone.append(bytes(indata))
        count = min(len(speaker), len(outdata))
        outdata[:] = bytes(speaker[:count]).ljust(len(outdata), b"\x00")
        del speaker[:count]  # Уже відтворені байти більше не потрібні.

    labels = {
        "session.input_transcript.delta": "Ви",
        "session.output_transcript.delta": "Live",
    }
    previous = ""
    deadline = monotonic() + LIMIT_SECONDS
    with sd.RawStream(samplerate=RATE, channels=1, dtype="int16",
                      blocksize=RATE // 25, callback=audio_callback):
        print("Мікрофон увімкнено. Говори. Ctrl+C завершує розмову.")
        while monotonic() < deadline:
            # 3. Кожен блок звуку кодуємо як текст Base64 для передачі в JSON.
            if microphone:
                ws.send(json.dumps({
                    "type": "session.input_audio.append",
                    "audio": base64.b64encode(microphone.popleft()).decode("ascii"),
                }))

            # Не чекаємо на відповідь довго, бо треба надсилати наступні блоки.
            try:
                event = json.loads(ws.recv(timeout=0.02))
            except TimeoutError:
                continue
            kind = event["type"]

            # 4. Голос Live і текст реплік надходять окремими частинками (delta).
            if kind == "session.output_audio.delta":
                speaker.extend(base64.b64decode(event["delta"]))
            elif kind in labels:
                if previous != kind:
                    print(f"\n{labels[kind]}> ", end="")
                print(event["delta"], end="", flush=True)
                previous = kind

            # 5. Показуємо реальні події API. Звичайне привітання може
            # обійтися без Luna. Кожна передана задача має власний номер.
            elif kind == "session.delegation.created":
                task = event["delegation"]["id"][-6:]
                print(f"\n[Live → Luna · {task}] Задачу передано.")
                previous = ""
            elif kind == "response.event":
                # Події Luna вкладені в подію Live. Результат повертається
                # автоматично. Live може озвучити його власними словами.
                task = (event.get("delegation_id") or "Luna")[-6:]
                reply = event["event"]
                if reply["type"] == "response.output_text.delta":
                    if previous != task:
                        print(f"\n[Luna · {task}] ", end="")
                    print(reply["delta"], end="", flush=True)
                    previous = task
                elif reply["type"] == "response.completed":
                    print(f"\n[Luna → Live · {task}] Відповідь готова.")
                    previous = ""
                elif reply["type"] in ("response.failed", "response.incomplete", "error"):
                    print(f"\n[Luna · {task}] Немає повної відповіді.", reply["type"])
                    previous = ""
            elif kind == "error":
                print("\nПомилка Live", event["error"].get("code"))
                break
            elif kind == "session.closed":
                return event
        else:
            print("\nЧас демонстрації вичерпано.")


def close_session(ws):
    # 6. Після вимкнення мікрофона чекаємо на підтвердження від сервера.
    ws.send(json.dumps({"type": "session.close"}))
    deadline = monotonic() + 15
    while monotonic() < deadline:
        event = json.loads(ws.recv(timeout=max(0, deadline - monotonic())))
        if event["type"] == "session.closed":
            return event
    raise TimeoutError


def main():
    if not API_KEY.strip():
        print("Встав ключ у змінну API_KEY у першому рядку та збережи файл.")
        return

    try:
        import sounddevice as sd
        from websockets.sync.client import connect
        from websockets.exceptions import InvalidStatus, WebSocketException
    except (ImportError, OSError):
        print('Перевір PortAudio та встанови пакети через python -m pip install sounddevice "websockets>=15"')
        return

    print("Live 1.2 + GPT-6-Luna · Голосова сесія та запити Luna оплачуються окремо.")
    print("1. Скажи «Привіт!» і подивись, хто відповідає.")
    print("2. Запитай «Яка сума парних чисел від 1 до 100? Поясни на Python».")
    print("3. Під час відповіді уточни «Стривай, тільки до 20 включно».")
    if input("Enter підключає мікрофон до OpenAI, q скасовує > ").strip():
        return

    try:
        sd.check_input_settings(channels=1, dtype="int16", samplerate=RATE)
        sd.check_output_settings(channels=1, dtype="int16", samplerate=RATE)
        headers = {"Authorization": "Bearer " + API_KEY.strip()}
        with connect(URL, additional_headers=headers, open_timeout=15) as ws:
            ws.send(json.dumps({"type": "session.start", "session": SESSION}))
            event = json.loads(ws.recv(timeout=15))
            if event["type"] != "session.started":
                print("Сесію не відкрито.", event.get("error", {}).get("code", event["type"]))
                return
            closed = None
            try:
                closed = conversation(ws, sd)
            except KeyboardInterrupt:
                print("\nМікрофон вимкнено.")
            except sd.PortAudioError as error:
                print("Не вдалося запустити звук.", error)
            if closed is None:
                closed = close_session(ws)
            print("\nСесію завершено.", closed["reason"], "Секунд", closed["usage"]["seconds"])
    except sd.PortAudioError as error:
        print("Перевір мікрофон, навушники та доступ до них.", error)
    except InvalidStatus as error:
        print("Сервер відхилив підключення.", error.response.status_code, "Перевір ключ і доступ.")
    except (WebSocketException, OSError):
        print("\nЗв'язок перервано або час очікування минув. Завершення сесії не підтверджено.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nЗупинено.")
