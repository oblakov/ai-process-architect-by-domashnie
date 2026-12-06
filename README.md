# AI Process Architect

Проект команды **Домашние** для кейса Альфа-Банка на Hack iN Home 2026. Приложение загружает бизнес-процесс из JSON, показывает схемы As-Is и To-Be и пересчитывает эффект при изменении сценария.

## Запуск

Понадобятся JDK 17+, Python 3.14, `uv` и ключ Groq. Создайте `.env` рядом с `pom.xml` и подставьте свой ключ.

```dotenv
GROQ_API_KEY=your_groq_api_key
```

Запустите сервер из корня репозитория.

```powershell
.\mvnw.cmd spring-boot:run
```

На Linux и macOS используйте `./mvnw spring-boot:run`. Сервер имеет порт `8080`.

Во втором терминале из корня репозитория запустите интерфейс.

```powershell
cd client
uv run --locked streamlit run app.py --server.port 8501
```


## Архитектура

```mermaid
flowchart LR
    JSON["JSON процесса"] --> UI["Streamlit"]
    UI -->|"Валидация, анализ и KPI"| API["Spring Boot"]
    API <-->|"Рекомендации To-Be"| Groq["Groq · GPT-OSS 20B"]
```

Spring проверяет входные данные и считает KPI. Интерфейс хранит исходный As-Is и отправляет обе модели на расчёт с общими условиями. Ожидание входит в цикл, а стоимость труда считается по активному времени.

